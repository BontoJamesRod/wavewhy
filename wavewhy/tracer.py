"""Stage 4: trace a mismatched signal back to suspect source lines.

MVP Week 3. See docs/ARCHITECTURE.md section 3.5.

Plan:
1. Parse the DUT with pyslang: `pyslang.syntax.SyntaxTree.fromFile(path)` (pyslang >= 12).
2. Walk the tree; for every assignment (continuous `assign`, blocking `=`,
   non-blocking `<=`) record: LHS signal, RHS signals, enclosing if/case
   condition signals, file, line.
3. driver_map[signal] -> list of those records.
4. Cone of influence: BFS backwards from the mismatched signal up to `max_depth`.
5. Rank (see ARCHITECTURE.md heuristics) and return Suspects.

Fallback when parsing a construct fails: every line that mentions the signal.
"""

from __future__ import annotations

import re
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path

from pyslang.parsing import Token
from pyslang.syntax import SyntaxKind, SyntaxTree

from wavewhy.models import Suspect
from wavewhy.source import read_source

ASSIGN_KINDS = {SyntaxKind.AssignmentExpression, SyntaxKind.NonblockingAssignmentExpression}
NAME_KINDS = {SyntaxKind.IdentifierName, SyntaxKind.IdentifierSelectName}
ALWAYS_KINDS = {
    SyntaxKind.AlwaysBlock,
    SyntaxKind.AlwaysFFBlock,
    SyntaxKind.AlwaysCombBlock,
    SyntaxKind.AlwaysLatchBlock,
}
_EMPTY_BLOCK = re.compile(r"begin\s*(:\s*[\w$]+)?\s*end\b(\s*:\s*[\w$]+)?")
CASE_ITEM_KINDS = {
    SyntaxKind.StandardCaseItem,
    SyntaxKind.DefaultCaseItem,
    SyntaxKind.PatternCaseItem,
}
_IDENT = re.compile(r"\s*\\?([A-Za-z_][\w$]*)")


@dataclass
class Driver:
    """One statement that assigns a signal."""

    target: str
    line: int
    code: str
    reads: set[str] = field(default_factory=set)  # signals on the right-hand side
    conds: set[str] = field(default_factory=set)  # signals in enclosing if/case conditions
    # (line, code) of each enclosing if/case, outermost first. A wrong condition is a
    # bug on THAT line, not on the assignment line, so these are suspects too.
    cond_lines: list[tuple[int, str]] = field(default_factory=list)
    # For waveform replay (wavewhy/replay.py): the syntax nodes needed to re-evaluate
    # this statement. `tree` keeps pyslang's syntax tree alive while nodes are in use.
    rhs: object = field(default=None, repr=False, compare=False)
    guards: list[Guard] = field(default_factory=list, repr=False, compare=False)
    clocked: bool = False  # inside always @(posedge/negedge ...) / always_ff
    blocking: bool = False  # `=` (blocking/continuous) rather than `<=`
    block: int = 0  # line of the enclosing always block; 0 = continuous assignment
    tree: object = field(default=None, repr=False, compare=False)
    # An empty branch (`else ;`, `default: ;`): the target keeps its previous value here.
    hold: bool = False
    # The hold path of an `if` with no else: used by replay as an alternative, never
    # listed as a suspect itself (its condition line already is).
    implicit: bool = False


@dataclass
class Guard:
    """One branch decision on the path to a statement.

    if:   `expr` must evaluate to `polarity` (True for the then-branch, False for else).
    case: `expr` (the selector) must equal one of `labels`; for `default`, none of `others`.
    """

    kind: str  # "if" | "case"
    line: int
    expr: object = field(repr=False)
    polarity: bool = True
    labels: list = field(default_factory=list, repr=False)
    others: list = field(default_factory=list, repr=False)
    is_default: bool = False


# Scores: closer to the mismatch = more suspicious.
SCORE_DEPTH0 = 10.0
SCORE_PER_DEPTH = 2.0
BONUS_INTERNAL_DIVERGENCE = 5.0
PENALTY_CONDITION = 0.5  # a controlling if/case ranks just below the assignment it guards


def find_suspects(
    dut_file: Path,
    signal: str,
    max_depth: int = 4,
    internal_divergence: str | None = None,
) -> list[Suspect]:
    """Rank the source lines in `signal`'s cone of influence, most suspicious first."""
    drivers = build_driver_map(dut_file)
    if signal not in drivers:
        # e.g. driven by a module defined in another file, whose ports are not followed.
        return fallback_suspects(dut_file, signal)

    # BFS backwards from the mismatched signal. depth[sig] = steps upstream.
    depth = {signal: 0}
    queue = deque([signal])
    suspects: dict[tuple[int, str], Suspect] = {}
    while queue:
        sig = queue.popleft()
        d = depth[sig]
        for drv in drivers.get(sig, []):
            if drv.implicit:
                continue
            key = (drv.line, drv.target)
            if key not in suspects:
                suspects[key] = _make_suspect(dut_file, drv, d, signal, internal_divergence)
            for ln, code in drv.cond_lines:
                if (ln, drv.target) not in suspects:
                    s = _make_suspect(dut_file, drv, d, signal, internal_divergence)
                    s.line, s.code = ln, code
                    s.score -= PENALTY_CONDITION
                    s.reason = s.reason.replace("drives", "controls when", 1).replace(
                        f"controls when {drv.target}", f"controls when {drv.target} is assigned", 1
                    )
                    suspects[(ln, drv.target)] = s
            if d < max_depth:
                for upstream in sorted(drv.reads | drv.conds):
                    if upstream not in depth:
                        depth[upstream] = d + 1
                        queue.append(upstream)

    return sorted(suspects.values(), key=lambda s: (-s.score, s.depth, s.line))


def _make_suspect(
    dut_file: Path, drv: Driver, depth: int, start: str, internal: str | None
) -> Suspect:
    score = SCORE_DEPTH0 - SCORE_PER_DEPTH * depth
    if drv.hold:
        latch = "" if drv.clocked else ", which infers a latch"
        reason = f"empty branch: {drv.target} is not assigned on this path{latch}"
        if depth:
            reason += f" ({depth} step(s) upstream of {start})"
    elif depth == 0:
        reason = f"directly drives {drv.target}"
    else:
        reason = f"drives {drv.target}, {depth} step(s) upstream of {start}"
    if internal and drv.target == internal:
        score += BONUS_INTERNAL_DIVERGENCE
        reason += "; drives the earliest diverging internal signal"
    return Suspect(str(dut_file), drv.line, drv.code, drv.target, depth, score, reason)


def build_driver_map(dut_file: Path) -> dict[str, list[Driver]]:
    """signal -> every statement that assigns it (all modules in the file)."""
    tree = SyntaxTree.fromFile(str(dut_file))
    lines = read_source(dut_file).splitlines()
    sm = tree.sourceManager
    drivers: dict[str, list[Driver]] = {}

    def line_of(node) -> int:
        return sm.getLineNumber(node.sourceRange.start)

    def code_at(ln: int, node) -> str:
        return lines[ln - 1].strip() if 0 < ln <= len(lines) else str(node).strip()

    def add(target, node, reads, conds, guards, clocked, rhs) -> None:
        ln = line_of(node)
        all_conds = set().union(*(names for names, _ in conds)) if conds else set()
        cond_lines = [(c_ln, code_at(c_ln, node)) for _, c_ln in conds if c_ln != ln]
        drv = Driver(
            target,
            ln,
            code_at(ln, node),
            reads,
            all_conds,
            cond_lines,
            rhs=rhs,
            guards=list(guards),
            clocked=clocked,
            blocking=node.kind == SyntaxKind.AssignmentExpression,
            block=current["block"],
            tree=tree,
        )  # fmt: skip
        drivers.setdefault(target, []).append(drv)
        added.append(drv)

    current = {"block": 0}  # line of the enclosing always block (0 = none)
    empties: list[tuple[int, list, list[Guard], bool, int]] = []
    implicit: list[tuple[int, list, list[Guard], bool, list[str]]] = []
    added: list[Driver] = []  # every driver in walk order (to find what an `if` assigns)
    ports = {
        name: _module_ports(mod)
        for mod in _children_of_kind(tree.root, SyntaxKind.ModuleDeclaration)
        if (name := _module_name(mod))
    }

    def walk(node, conds: list[tuple[set[str], int]], guards: list[Guard], clocked: bool):
        if node is None or isinstance(node, Token):
            return
        kind = node.kind

        if current["block"] and (
            kind == SyntaxKind.EmptyStatement
            or (
                kind == SyntaxKind.SequentialBlockStatement
                and _EMPTY_BLOCK.fullmatch(str(node).strip())
            )
        ):
            # A branch that assigns nothing: every signal of this block keeps its value
            # on this path. Turned into "hold" drivers once the block's targets are known.
            empties.append((line_of(node), list(conds), list(guards), clocked, current["block"]))
            return

        if kind in ASSIGN_KINDS:
            lhs, rhs = node[0], node[2]  # [lhs, operator token, rhs]
            for target in _targets(lhs):
                add(target, node, _names(rhs) | _index_reads(lhs), conds, guards, clocked, rhs)
            return

        if kind == SyntaxKind.Declarator and _has_initializer(node):
            # `wire t = a & b;` is a continuous assignment, but `reg r = 0;` is only
            # an initial value. Only nets count as drivers.
            if node.parent is not None and node.parent.kind == SyntaxKind.NetDeclaration:
                init = next(node[i] for i in range(len(node))
                            if _is_kind(node[i], SyntaxKind.EqualsValueClause))  # fmt: skip
                expr = next((init[i] for i in range(len(init)) if _is_node(init[i])), None)
                add(_ident(node), node, _names(node), conds, guards, False, expr)
            return

        if kind in ALWAYS_KINDS:
            # always_ff / always_comb / always_latch are separate node kinds, not AlwaysBlock.
            head = str(node).split("begin", 1)[0]
            is_clocked = kind == SyntaxKind.AlwaysFFBlock or bool(
                re.search(r"\b(posedge|negedge)\b", head)
            )
            current["block"] = line_of(node)
            for i in range(len(node)):
                walk(node[i], conds, guards, is_clocked)
            current["block"] = 0
            return

        if kind == SyntaxKind.HierarchyInstantiation:
            # A port connection is a wire between parent and child: `.a(q)` on an input
            # means a <- q, `.y(n)` on an output means n <- y. Recording both lets the
            # cone of influence continue into submodules defined in this file. Names are
            # still flat (see ROADMAP limitations), so this follows the wiring, not scopes.
            child_ports = ports.get(_ident(node))
            if child_ports is None:  # module defined elsewhere (or a primitive)
                return
            for inst in _children_of_kind(node, SyntaxKind.HierarchicalInstance):
                for pos, conn in enumerate(_port_connections(inst)):
                    if conn.kind == SyntaxKind.NamedPortConnection:
                        m = re.match(r"\s*\.\s*\\?([\w$]+)", str(conn))
                        port = m.group(1) if m else None
                    else:
                        port = child_ports[pos][0] if pos < len(child_ports) else None
                    direction = dict(child_ports).get(port)
                    expr = _port_expr(conn)
                    if port is None or expr is None or direction is None:
                        continue
                    if direction == "output":
                        for target in _targets(expr):
                            add(target, conn, {port}, conds, guards, False, None)
                    else:
                        add(port, conn, _names(expr), conds, guards, False, expr)
            return

        if kind == SyntaxKind.ConditionalStatement:
            # Both branches depend on the predicate; the else-clause is a child too.
            pred: set[str] = set()
            pred_line, pred_node, seen_pred = line_of(node), None, False
            start = len(added)
            for i in range(len(node)):
                if _is_kind(node[i], SyntaxKind.ConditionalPredicate):
                    pred |= _names(node[i])
                    pred_line, pred_node = line_of(node[i]), node[i]
            for i in range(len(node)):
                child = node[i]
                if _is_kind(child, SyntaxKind.ConditionalPredicate):
                    seen_pred = True
                    continue
                g = guards
                if seen_pred and _is_node(child):
                    polarity = child.kind != SyntaxKind.ElseClause
                    g = guards + [Guard("if", pred_line, pred_node, polarity)]
                walk(child, conds + [(pred, pred_line)], g, clocked)
            has_else = any(_is_kind(node[i], SyntaxKind.ElseClause) for i in range(len(node)))
            if current["block"] and not has_else:
                # `if (en) q <= q + 1;` with no else: when the condition is false the
                # targets HOLD. That path has no line of its own, but replay must know it
                # exists, or it blames other branches for not producing the held value.
                targets = sorted({d.target for d in added[start:]})
                off = guards + [Guard("if", pred_line, pred_node, False)]
                implicit.append((pred_line, conds + [(pred, pred_line)], off, clocked, targets))
            return

        if kind == SyntaxKind.CaseStatement:
            sel: set[str] = set()
            sel_node = None
            items = []
            for i in range(len(node)):
                child = node[i]
                if not _is_node(child):
                    continue
                if child.kind in CASE_ITEM_KINDS:
                    items.append(child)
                else:
                    sel |= _names(child)
                    sel_node = sel_node or child
            item_labels = {id(it): _case_labels(it) for it in items}
            all_labels = [lab for labs in item_labels.values() for lab in labs]
            case_line = line_of(node)
            for item in items:
                is_default = item.kind == SyntaxKind.DefaultCaseItem
                # The branch decision lives on the item's LABEL line (`S1: ...`), which is
                # often the assignment line itself; the `case (sel)` line is shared by all.
                item_line = line_of(item)
                guard = Guard(
                    "case", item_line, sel_node,
                    labels=item_labels[id(item)], others=all_labels, is_default=is_default,
                )  # fmt: skip
                item_conds = conds + [(sel, case_line), (sel, item_line)]
                walk(item, item_conds, guards + [guard], clocked)
            return

        for i in range(len(node)):
            walk(node[i], conds, guards, clocked)

    walk(tree.root, [], [], False)

    # Empty branches become "hold" drivers for every signal their block assigns: on that
    # path the signal keeps its old value (a flop holds; combinational logic infers a
    # latch). Replay can then test "would holding give the expected value?".
    for ln, conds, guards, clocked, block in empties:
        targets = sorted({d.target for ds in drivers.values() for d in ds if d.block == block})
        all_conds = set().union(*(names for names, _ in conds)) if conds else set()
        cond_lines = [(c_ln, code_at(c_ln, None)) for _, c_ln in conds if c_ln != ln]
        for t in targets:
            drivers[t].append(
                Driver(t, ln, code_at(ln, None), set(), all_conds, cond_lines, guards=guards,
                       clocked=clocked, block=block, tree=tree, hold=True)
            )  # fmt: skip
    for ln, conds, guards, clocked, targets in implicit:
        all_conds = set().union(*(names for names, _ in conds)) if conds else set()
        for t in targets:
            drivers[t].append(
                Driver(t, ln, code_at(ln, None), set(), all_conds, [], guards=guards,
                       clocked=clocked, tree=tree, hold=True, implicit=True)
            )  # fmt: skip
    return drivers


def _case_labels(item) -> list:
    """Label expressions of a case item (`2'd1, 2'd2:` -> two nodes). Default has none."""
    if item.kind == SyntaxKind.DefaultCaseItem:
        return []
    nodes = [item[i] for i in range(len(item)) if _is_node(item[i])]
    return nodes[:-1]  # the last node is the statement


DIRECTIONS = ("input", "output", "inout")


def output_ports(dut_file: Path, top: str) -> list[str]:
    """Output port names of module `top`, in declaration order."""
    tree = SyntaxTree.fromFile(str(dut_file))
    for module in _children_of_kind(tree.root, SyntaxKind.ModuleDeclaration):
        if _module_name(module) == top:
            return [name for name, d in _module_ports(module) if d == "output"]
    return []


def _module_name(module) -> str | None:
    # The name token, not a regex on str(module): that text starts with any comments
    # above the module (pyslang keeps them as leading trivia).
    name = module.header.name.valueText
    return name or None


def _module_ports(module) -> list[tuple[str, str]]:
    """(name, direction) of every port, in header order (the order positional
    connections use).

    Handles ANSI (`module m(output reg q)`) and non-ANSI (`module m(a, y); output y;`).
    An ANSI port with no direction inherits the previous one: `input a, b`.
    """
    out: list[tuple[str, str]] = []
    direction = None
    for port in _children_of_kind(module, SyntaxKind.ImplicitAnsiPort):
        word = str(port).split()[0] if str(port).split() else ""
        if word in DIRECTIONS:
            direction = word
        if direction:
            out += [(_ident(d), direction) for d in _children_of_kind(port, SyntaxKind.Declarator)]
    if out:
        return out
    dirs: dict[str, str] = {}
    for decl in _children_of_kind(module, SyntaxKind.PortDeclaration):
        word = str(decl).split()[0]
        if word in DIRECTIONS:
            for d in _children_of_kind(decl, SyntaxKind.Declarator):
                dirs[_ident(d)] = word
    header = _children_of_kind(module, SyntaxKind.NonAnsiPortList)
    header_ports = _children_of_kind(header[0], SyntaxKind.ImplicitNonAnsiPort) if header else []
    order = [_ident(p) for p in header_ports] or list(dirs)
    return [(n, dirs[n]) for n in order if n in dirs]


_WRAPPERS = {SyntaxKind.SimplePropertyExpr, SyntaxKind.SimpleSequenceExpr}


def _port_expr(conn):
    """The expression inside a port connection (`.a(q[1:0])` -> `q[1:0]`), or None."""
    node = next((conn[i] for i in range(len(conn)) if _is_node(conn[i])), None)
    while _is_node(node) and node.kind in _WRAPPERS:
        node = next((node[i] for i in range(len(node)) if _is_node(node[i])), None)
    return node if _is_node(node) else None


def _port_connections(inst) -> list:
    """Port connections of an instance, looking through pyslang's separated lists."""
    return _children_of_kind(inst, SyntaxKind.NamedPortConnection) or _children_of_kind(
        inst, SyntaxKind.OrderedPortConnection
    )


def _children_of_kind(node, kind) -> list:
    """All descendants of `node` with this kind (not descending into matches)."""
    out: list = []

    def visit(n) -> None:
        if not _is_node(n):
            return
        if n.kind == kind:
            out.append(n)
            return
        for i in range(len(n)):
            visit(n[i])

    visit(node)
    return out


def _is_node(node) -> bool:
    """True for syntax nodes; False for tokens and empty slots."""
    return node is not None and not isinstance(node, Token)


def _is_kind(node, kind) -> bool:
    return _is_node(node) and node.kind == kind


def _ident(node) -> str:
    m = _IDENT.match(str(node))
    return m.group(1) if m else str(node).strip()


def _names(node) -> set[str]:
    """Every signal name read anywhere inside `node`."""
    out: set[str] = set()

    def visit(n) -> None:
        if n is None or isinstance(n, Token):
            return
        if n.kind in NAME_KINDS:
            out.add(_ident(n))
        for i in range(len(n)):
            visit(n[i])

    visit(node)
    return out


def _targets(lhs) -> list[str]:
    """Signals written by an LHS: `q`, `q[3]`, `{a, b}` -> base names only."""
    if lhs.kind in NAME_KINDS:
        return [_ident(lhs)]
    if lhs.kind == SyntaxKind.ConcatenationExpression:
        out: list[str] = []
        for i in range(len(lhs)):
            child = lhs[i]
            if child is None or isinstance(child, Token):
                continue
            if child.kind in NAME_KINDS:
                out.append(_ident(child))
            else:  # separated list of expressions
                for j in range(len(child)):
                    if not isinstance(child[j], Token) and child[j] is not None:
                        out += _targets(child[j])
        return out
    names = _names(lhs)
    return [_ident(lhs)] if names else []


def _index_reads(lhs) -> set[str]:
    """`mem[addr] <= d` also READS addr: the index decides which element changes."""
    if lhs.kind == SyntaxKind.IdentifierSelectName:
        return _names(lhs) - {_ident(lhs)}
    return set()


def _has_initializer(declarator) -> bool:
    return any(
        _is_kind(declarator[i], SyntaxKind.EqualsValueClause) for i in range(len(declarator))
    )


def fallback_suspects(dut_file: Path, signal: str) -> list[Suspect]:
    """Dumb but safe: every line that assigns or mentions `signal`."""
    out: list[Suspect] = []
    for i, line in enumerate(read_source(dut_file).splitlines(), start=1):
        if signal in line and any(op in line for op in ("<=", "=", "assign")):
            out.append(
                Suspect(str(dut_file), i, line.strip(), signal, depth=0, reason="mentions signal")
            )
    return out
