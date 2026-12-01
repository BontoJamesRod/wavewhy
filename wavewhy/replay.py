"""Golden-state replay: re-rank suspects using the waveforms.

This is the check an engineer does by hand in GTKWave. At the first failing cycle,
take the REFERENCE's (correct) values and ask of the DUT's code:

  1. Which branch would run, and what value would it compute?
  2. Is there a branch that would compute the EXPECTED value instead?

- The branch that runs computes a wrong value, and no other branch computes the right
  one -> that line's right-hand side is wrong (wrong operator, constant, bit, signal).
- The branch that runs is wrong, but another branch WOULD give the expected value ->
  the if/case conditions picked the wrong branch.
- No branch runs, but one would give the expected value -> its condition is wrong.

Clocked logic is evaluated on the values one sample earlier (the state the flops saw at
the clock edge); combinational logic on the values of the failing sample itself.
Anything the evaluator does not understand evaluates to None and simply adds no evidence.
"""

from __future__ import annotations

import re
from collections import defaultdict
from pathlib import Path

from pyslang.parsing import Token
from pyslang.syntax import SyntaxKind

from wavewhy.models import CycleTable, Mismatch, Suspect
from wavewhy.source import read_source
from wavewhy.tracer import Driver, Guard, _ident, build_driver_map

Val = tuple[int, int] | None  # (value, width); None = unknown (x/z or unsupported)

BUDGET = 10.0  # total score one replayed signal can hand out
WEIGHT_RHS = 2.0  # "this right-hand side is wrong": one precise line
WEIGHT_GUARD = 1.0  # "flipping this condition would fix it": one of possibly many
WEIGHT_SPREAD = 3.0  # wrong values from several branches share only this decision
BOOST_BLOCKING_RACE = 10.0  # `=` in a clocked block AND read later in that block
BOOST_BLOCKING_IN_CLOCKED = 2.0  # `=` in a clocked block, nobody reads it later


def _guard_key(g: Guard) -> tuple:
    """Same decision on the same line (same if-polarity / same case item)."""
    return (g.line, g.kind, g.polarity, g.is_default, tuple(str(lab) for lab in g.labels))


def _fmt(v: int) -> str:
    return f"{v:#x}" if v > 9 else str(v)


_SIZED = re.compile(r"^\s*(\d*)\s*'\s*[sS]?([dDhHbBoO])\s*([0-9a-fA-F_xXzZ?]+)\s*$")
_BASES = {"d": 10, "h": 16, "b": 2, "o": 8}


def rerank(
    dut_file: Path,
    suspects: list[Suspect],
    mismatch: Mismatch,
    dut_cycles: CycleTable,
    ref_cycles: CycleTable,
) -> list[Suspect]:
    """Return suspects re-sorted with replay evidence added to score and reason."""
    if not suspects:
        return suspects
    drivers = build_driver_map(dut_file)
    text = read_source(dut_file)
    widths = signal_widths(text)
    params = local_params(text)

    boosts: dict[int, float] = defaultdict(float)
    reasons: dict[int, list[str]] = defaultdict(list)
    targets = [(mismatch.signals[0].name, mismatch.cycle)]
    if mismatch.first_internal_divergence is not None:
        targets.append(
            (mismatch.first_internal_divergence, mismatch.first_internal_divergence_cycle)
        )
    for sig, cyc in targets:
        _replay(sig, cyc, drivers, widths, params, ref_cycles, boosts, reasons, dut_cycles)
    for line in list(reasons):
        reasons[line] = ["replay: " + r for r in reasons[line]]

    # Lint: a blocking `=` in a clocked block makes LATER statements in the same block
    # see the NEW value instead of the old flop output: a race the replay cannot see,
    # since it evaluates each line alone. A blocking temp nobody reads later is harmless.
    # A temp that is ONLY ever assigned with `=` (`prod = a * b; acc <= acc + prod;`) is
    # normal style, so the strong signal is MIXING `=` and `<=` on one signal (Verilator's
    # BLKANDNBLK): it is a flop somewhere, yet updated immediately here.
    all_drivers = [d for drvs in drivers.values() for d in drvs]
    for d in all_drivers:
        if not (d.clocked and d.blocking):
            continue
        mixed = any(not o.blocking for o in drivers[d.target] if o.clocked)
        readers = [
            o for o in all_drivers
            if o.block == d.block and o.line > d.line and d.target in (o.reads | o.conds)
        ]  # fmt: skip
        if mixed:
            later = f"; line {readers[0].line} then reads the NEW value" if readers else ""
            boosts[d.line] += BOOST_BLOCKING_RACE
            reasons[d.line].append(
                f"lint: {d.target} is assigned with both '=' and '<=' in clocked logic{later}"
            )
        elif not readers:
            boosts[d.line] += BOOST_BLOCKING_IN_CLOCKED
            reasons[d.line].append("lint: blocking '=' in a clocked block")

    for s in suspects:
        if s.line in boosts:
            s.score += boosts[s.line]
            s.reason += "; " + "; ".join(dict.fromkeys(reasons[s.line]))
    ranked = sorted(suspects, key=lambda s: (-s.score, s.depth, s.line))
    # One entry per line: a condition guarding several signals is still one place to look.
    seen: set[int] = set()
    return [s for s in ranked if not (s.line in seen or seen.add(s.line))]


def _registers(drivers) -> set[str]:
    """Signals that are flip-flops (assigned in a clocked block)."""
    return {t for t, ds in drivers.items() if any(d.clocked for d in ds)}


def _env(clocked: bool, cyc: int, ref_cycles: CycleTable, registers: set[str]) -> dict:
    """The golden-state values a statement sees when producing sample `cyc`."""
    if clocked:
        pre = ref_cycles.pre_edge[cyc] if cyc < len(ref_cycles.pre_edge) else None
        if pre is not None:
            # What the flops actually saw at the edge: catches inputs the testbench
            # changes between the previous sample and the edge (e.g. reset released at #12).
            return pre
        if cyc >= 1:
            return ref_cycles.values[cyc - 1]
        # Failure at the very first sample: no earlier state exists. Use this sample's
        # inputs, but treat every register as unknown (its pre-edge value is lost).
        return {k: v for k, v in ref_cycles.values[0].items() if k not in registers}
    return ref_cycles.values[cyc]


def _evaluate(d: Driver, sig, cyc, w, ref_cycles, widths, params, registers):
    """(guard results, value) of one statement re-evaluated on the golden state."""
    env = _env(d.clocked, cyc, ref_cycles, registers)
    ev = Evaluator(env, widths, params)
    results = [(g, ev.guard(g)) for g in d.guards]
    if d.hold:
        # Nothing assigned on this path: the signal keeps its previous value. For a
        # flop that is the pre-edge value (already in env); a latch keeps last cycle's.
        prev = env if d.clocked else (ref_cycles.values[cyc - 1] if cyc > 0 else {})
        bits = parse_bits(prev.get(sig, "x"))
        return results, (None if bits is None else bits & _mask(w))
    return results, ev.value(d.rhs, w)


def _shared_decision(sig, drvs, w, ref_cycles, widths, params, registers):
    """Single-fault check across the whole trace.

    Replay does not need the DUT's own state, so the DUT's statements for `sig` can be
    re-evaluated on the golden state at EVERY cycle. If the wrong values come from two or
    more different lines, no single right-hand-side fix explains them all; a wrong
    decision both paths go through does. Returns a hypothesis for the innermost
    condition line shared by every wrong path, or None.
    """
    wrong: dict[int, Driver] = {}
    for c in range(1, ref_cycles.num_cycles):
        expected = parse_bits(ref_cycles.values[c].get(sig, "x"))
        if expected is None:
            continue
        for d in drvs:
            results, val = _evaluate(d, sig, c, w, ref_cycles, widths, params, registers)
            if all(r is True for _, r in results) and val is not None and val != expected:
                wrong.setdefault(d.line, d)
    # (Tried the mirror rule: if exactly one line is ever wrong, and holding is never
    #  wrong, support that line's RHS. Tuning top-1 94 -> 96%, held-out 91 -> 89%: no net
    #  gain over both suites, so it is not used.)
    if len(wrong) < 2:
        return None
    paths = [[g.line for g in d.guards] for d in wrong.values()]
    shared = set(paths[0]).intersection(*paths[1:])
    if not shared:
        return None
    line = max(shared, key=paths[0].index)  # innermost: deepest on the path
    lines = ", ".join(str(n) for n in sorted(wrong))
    why = (
        f"lines {lines} all give wrong {sig} on the reference state; "
        "this decision is on every one of those paths"
    )
    return (line, WEIGHT_SPREAD, why)


def _replay(
    sig, cyc, drivers, widths, params, ref_cycles, boosts, reasons, dut_cycles=None, seen=None
) -> None:
    seen = set() if seen is None else seen
    if sig not in drivers or cyc is None or cyc >= ref_cycles.num_cycles or (sig, cyc) in seen:
        return
    if len(seen) > 16:  # bound the upstream walk
        return
    seen.add((sig, cyc))

    def again(s: str, c: int) -> None:
        _replay(s, c, drivers, widths, params, ref_cycles, boosts, reasons, dut_cycles, seen)

    drvs = drivers[sig]
    if all(d.rhs is None and not d.hold and len(d.reads) == 1 for d in drvs):
        # Driven only through a submodule output port (`.y(n)`): a plain wire, so the
        # explanation is whatever drives the child's port. Replay that instead.
        again(next(iter(drvs[0].reads)), cyc)
        return
    expected = parse_bits(ref_cycles.values[cyc].get(sig, "x"))
    if expected is None:
        return
    w = widths.get(sig, 32)

    registers = _registers(drivers)
    taken: list[tuple[Driver, int | None]] = []
    right: list[tuple[Driver, list[tuple[Guard, bool | None]]]] = []
    not_taken = 0
    for d in drvs:
        results, val = _evaluate(d, sig, cyc, w, ref_cycles, widths, params, registers)
        if all(r is True for _, r in results):
            taken.append((d, val))
        elif any(r is False for _, r in results):
            not_taken += 1
        if val == expected:
            right.append((d, results))

    if not taken and not_taken == len(drvs) and all(d.block for d in drvs):
        # No assignment runs on the golden state, so this signal HOLDS its value on the
        # path actually taken. Without this, a branch that would assign the right value
        # looks "blocked" even when holding is exactly what the design does.
        conds = set().union(*(d.conds for d in drvs))
        first = drvs[0]
        hold = Driver(sig, 0, "", set(), conds, clocked=first.clocked, block=first.block,
                      hold=True, implicit=True)  # fmt: skip
        _, val = _evaluate(hold, sig, cyc, w, ref_cycles, widths, params, registers)
        taken.append((hold, val))

    # Competing single-line explanations ("hypotheses"), each (line, weight, why).
    # They share a fixed budget, so evidence spread over many lines counts less
    # than evidence pointing at one line.
    hyps: list[tuple[int, float, str]] = []
    exp = _fmt(expected)
    taken_ids = {id(d) for d, _ in taken}
    alternatives = [d for d, _ in right if id(d) not in taken_ids]
    for d, val in taken:
        if val is None or val == expected or not d.line:
            # Right on the golden state (bug is elsewhere/upstream), or the pseudo-hold
            # path, which has no line to blame: the "blocks the branch" step below
            # credits the conditions that should have let an assignment through.
            continue
        got = _fmt(val)
        why_rhs = f"runs on the reference state and gives {sig}={got}, expected {exp}"
        why_guard = f"chooses the branch that gives {sig}={got}"
        if alternatives:
            # Another branch would be right, so the CHOICE of branch is the likelier bug.
            # Only conditions that differ between the two paths can make that choice;
            # conditions both paths share (e.g. `if (rst)` ... else) cannot.
            # (Tried: one shared "wrong choice" hypothesis weighted like the RHS one.
            #  M3 rose 58->68% but M2/M9 fell; overall top-1 75% -> 72%. Kept this.)
            hyps.append((d.line, WEIGHT_RHS, why_rhs))
            for alt in alternatives:
                alt_keys = {_guard_key(g) for g in alt.guards}
                for g in d.guards:
                    if _guard_key(g) not in alt_keys:
                        hyps.append((g.line, WEIGHT_GUARD, why_guard))
        else:
            hyps.append((d.line, WEIGHT_RHS, why_rhs))
            for g in d.guards:  # flipping a condition on the path avoids this branch
                hyps.append((g.line, WEIGHT_GUARD, why_guard))
    known = [v for _, v in taken if v is not None]
    if known and all(v == expected for v in known):
        right = []  # the code that runs is right on the golden state: nothing to explain
    for d, results in right:
        if id(d) in taken_ids:
            continue
        for g, r in results:  # a false condition blocks the branch that would be right
            if r is False:
                hyps.append((g.line, WEIGHT_GUARD, f"blocks the branch that gives {sig}={exp}"))

    # (Tried: one vote per (line, explanation), so a condition differing from three
    #  alternative branches counts once. Tuning top-1 85 -> 87% but held-out 94 -> 89%,
    #  so it was not a general improvement; reverted.)
    if hyps:
        spread = _shared_decision(sig, drvs, w, ref_cycles, widths, params, registers)
        if spread:
            hyps.append(spread)
    total = sum(w for _, w, _ in hyps)
    if not total:
        if known and all(v == expected for v in known) and dut_cycles is not None:
            # The code that runs here is right on the golden state, so the bug is in what
            # it reads: follow the inputs whose DUT value differs from the reference and
            # replay them (the bug is where correct inputs first give a wrong output).
            for d, _ in taken:
                rc = cyc - 1 if d.clocked else cyc
                if rc < 0 or rc >= dut_cycles.num_cycles:
                    continue
                for r in sorted(d.reads | d.conds):
                    if dut_cycles.values[rc].get(r) != ref_cycles.values[rc].get(r):
                        again(r, rc)
        return
    for line, w, why in hyps:
        boosts[line] += BUDGET * w / total
        reasons[line].append(why)


# ------------------------------------------------------------------ evaluator


class Evaluator:
    """Evaluates Verilog expression syntax nodes on one sample of signal values."""

    def __init__(self, env: dict[str, str], widths: dict[str, int], params: dict[str, Val]):
        self.env, self.widths, self.params = env, widths, params

    def value(self, node, width: int) -> int | None:
        v = self.eval(node)
        return None if v is None else v[0] & _mask(width)

    def guard(self, g: Guard) -> bool | None:
        sel = self.eval(g.expr)
        if g.kind == "if":
            return None if sel is None else (sel[0] != 0) == g.polarity
        if sel is None:
            return None
        labels = g.others if g.is_default else g.labels
        hits = []
        for lab in labels:
            v = self.eval(lab)
            if v is None:
                return None
            hits.append(v[0] == sel[0])
        return (not any(hits)) if g.is_default else any(hits)

    def eval(self, n) -> Val:  # noqa: C901 - a flat dispatch reads best here
        if n is None or isinstance(n, Token):
            return None
        k = n.kind
        kids = [n[i] for i in range(len(n)) if n[i] is not None and not isinstance(n[i], Token)]

        if k in (SyntaxKind.ParenthesizedExpression, SyntaxKind.ConditionalPredicate,
                 SyntaxKind.ConditionalPattern):  # fmt: skip
            return self.eval(kids[0]) if kids else None
        if k == SyntaxKind.IntegerVectorExpression:
            return parse_literal(str(n))
        if k == SyntaxKind.IntegerLiteralExpression:
            s = str(n).strip().replace("_", "")
            return (int(s), 32) if s.isdigit() else None
        if k == SyntaxKind.IdentifierName:
            return self._lookup(_ident(n))
        if k == SyntaxKind.IdentifierSelectName:
            base = self._lookup(_ident(n))
            return self._select(base, kids[0] if kids else None)
        if k == SyntaxKind.ConcatenationExpression:
            acc, total = 0, 0
            for part in kids:
                v = self.eval(part)
                if v is None:
                    return None
                acc = (acc << v[1]) | (v[0] & _mask(v[1]))
                total += v[1]
            return (acc, total)
        if k == SyntaxKind.ConditionalExpression:
            pred = self.eval(kids[0])
            if pred is None or len(kids) < 3:
                return None
            a, b = self.eval(kids[1]), self.eval(kids[2])
            pick = a if pred[0] != 0 else b
            if pick is None:
                return None
            return (pick[0], max(x[1] for x in (a, b) if x is not None))
        if k in _UNARY:
            v = self.eval(kids[0]) if kids else None
            return None if v is None else _UNARY[k](v)
        if k in _BINARY and len(kids) == 2:
            a, b = self.eval(kids[0]), self.eval(kids[1])
            if k == SyntaxKind.LogicalAndExpression and (_is_zero(a) or _is_zero(b)):
                return (0, 1)
            if k == SyntaxKind.LogicalOrExpression and (_is_nonzero(a) or _is_nonzero(b)):
                return (1, 1)
            if a is None or b is None:
                return None
            return _BINARY[k](a, b)
        return None

    def _lookup(self, name: str) -> Val:
        if name in self.params:
            return self.params[name]
        if name not in self.env:
            return None
        v = parse_bits(self.env[name])
        return None if v is None else (v, self.widths.get(name, 32))

    def _select(self, base: Val, sel) -> Val:
        if base is None or sel is None:
            return None
        inner = [
            sel[i] for i in range(len(sel)) if sel[i] is not None and not isinstance(sel[i], Token)
        ]
        if not inner:
            return None
        s = inner[0]
        if s.kind == SyntaxKind.BitSelect:
            idx = self.eval([s[i] for i in range(len(s)) if not isinstance(s[i], Token)][0])
            return None if idx is None else ((base[0] >> idx[0]) & 1, 1)
        if s.kind == SyntaxKind.SimpleRangeSelect:
            parts = [s[i] for i in range(len(s)) if not isinstance(s[i], Token)]
            hi, lo = self.eval(parts[0]), self.eval(parts[1])
            if hi is None or lo is None:
                return None
            w = abs(hi[0] - lo[0]) + 1
            return ((base[0] >> min(hi[0], lo[0])) & _mask(w), w)
        return None


def _mask(w: int) -> int:
    return (1 << w) - 1


def _is_zero(v: Val) -> bool:
    return v is not None and v[0] == 0


def _is_nonzero(v: Val) -> bool:
    return v is not None and v[0] != 0


def _arith(f):
    def op(a, b):
        w = max(a[1], b[1])
        return (f(a[0], b[0]) & _mask(w), w)

    return op


def _cmp(f):
    return lambda a, b: (int(f(a[0], b[0])), 1)


_BINARY = {
    SyntaxKind.AddExpression: _arith(lambda x, y: x + y),
    SyntaxKind.SubtractExpression: _arith(lambda x, y: x - y),
    SyntaxKind.MultiplyExpression: _arith(lambda x, y: x * y),
    SyntaxKind.BinaryAndExpression: _arith(lambda x, y: x & y),
    SyntaxKind.BinaryOrExpression: _arith(lambda x, y: x | y),
    SyntaxKind.BinaryXorExpression: _arith(lambda x, y: x ^ y),
    SyntaxKind.LogicalShiftLeftExpression: lambda a, b: ((a[0] << b[0]) & _mask(a[1]), a[1]),
    SyntaxKind.LogicalShiftRightExpression: lambda a, b: (a[0] >> b[0], a[1]),
    SyntaxKind.EqualityExpression: _cmp(lambda x, y: x == y),
    SyntaxKind.InequalityExpression: _cmp(lambda x, y: x != y),
    SyntaxKind.LessThanExpression: _cmp(lambda x, y: x < y),
    SyntaxKind.LessThanEqualExpression: _cmp(lambda x, y: x <= y),
    SyntaxKind.GreaterThanExpression: _cmp(lambda x, y: x > y),
    SyntaxKind.GreaterThanEqualExpression: _cmp(lambda x, y: x >= y),
    SyntaxKind.LogicalAndExpression: _cmp(lambda x, y: x != 0 and y != 0),
    SyntaxKind.LogicalOrExpression: _cmp(lambda x, y: x != 0 or y != 0),
}

_UNARY = {
    SyntaxKind.UnaryLogicalNotExpression: lambda v: (int(v[0] == 0), 1),
    SyntaxKind.UnaryBitwiseNotExpression: lambda v: (~v[0] & _mask(v[1]), v[1]),
    SyntaxKind.UnaryMinusExpression: lambda v: (-v[0] & _mask(v[1]), v[1]),
    SyntaxKind.UnaryPlusExpression: lambda v: v,
}


def parse_bits(s: str | None) -> int | None:
    """VCD value string ('0101', 'x', '1x0') -> int, or None if any bit is x/z."""
    if not s or any(c in "xXzZ" for c in s):
        return None
    try:
        return int(s, 2)
    except ValueError:
        return None


def parse_literal(text: str) -> Val:
    """4'd9 / 8'hFF / 'b1 -> (value, width). x/z digits -> None."""
    m = _SIZED.match(text)
    if not m:
        return None
    width = int(m.group(1)) if m.group(1) else 32
    digits = m.group(3).replace("_", "")
    if any(c in "xXzZ?" for c in digits):
        return None
    return (int(digits, _BASES[m.group(2).lower()]) & _mask(width), width)


def signal_widths(text: str) -> dict[str, int]:
    """name -> declared width in bits. Widths using parameters are skipped."""
    out: dict[str, int] = {}
    decl = re.compile(
        r"\b(?:input|output|inout|wire|reg|logic)\b(?:\s+(?:reg|wire|logic|signed))*"
        r"\s*(\[\s*(\d+)\s*:\s*(\d+)\s*\])?\s*([A-Za-z_]\w*(?:\s*,\s*[A-Za-z_]\w*)*)"
    )
    for m in decl.finditer(text):
        if m.group(1) and m.group(2) is None:
            continue
        w = abs(int(m.group(2)) - int(m.group(3))) + 1 if m.group(1) else 1
        for name in re.split(r"\s*,\s*", m.group(4)):
            if name not in ("input", "output", "inout", "wire", "reg", "logic", "signed"):
                out.setdefault(name, w)
    return out


def local_params(text: str) -> dict[str, Val]:
    """localparam/parameter NAME = <literal> -> value. Expressions are skipped."""
    out: dict[str, Val] = {}
    for m in re.finditer(
        r"\b(?:localparam|parameter)\b[^;=]*?\b([A-Za-z_]\w*)\s*=\s*([^;,)]+)", text
    ):
        lit = m.group(2).strip()
        val = parse_literal(lit) if "'" in lit else ((int(lit), 32) if lit.isdigit() else None)
        if val is not None:
            out[m.group(1)] = val
    return out
