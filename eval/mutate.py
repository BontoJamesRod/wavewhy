"""Inject ONE known bug into a correct design (see docs/EVALUATION.md section 1).

Every mutation edits exactly one line and keeps the line count, so the mutated
line number is the ground truth. Mutations are enumerated deterministically;
run_eval.py samples them with a fixed seed.

    python eval/mutate.py eval/designs/alu/ref.v      # list the mutants
"""

from __future__ import annotations

import hashlib
import re
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from wavewhy.tracer import build_driver_map  # noqa: E402

KEYWORDS = {
    "input", "output", "inout", "wire", "reg", "logic", "signed", "integer",
    "begin", "end", "if", "else", "case", "endcase", "default", "assign", "always",
    "posedge", "negedge", "or", "and", "not", "module", "endmodule", "localparam", "parameter",
}  # fmt: skip
RESET_NAMES = re.compile(r"^!?\s*(rst|reset|rst_n|reset_n|arst|srst)\s*$")
SIZED = re.compile(r"(\d+)'([dhb])([0-9a-fA-F_]+)")
IDENT = re.compile(r"\b[A-Za-z_]\w*\b")


@dataclass
class Mutant:
    mtype: str  # M1..M9
    line: int  # 1-based ground truth
    original: str
    mutated: str
    text: str  # full mutated source

    @property
    def id(self) -> str:
        # hashlib, not hash(): str hashes are randomised per process, so ids would change
        # between runs and results files couldn't be matched back to their mutants.
        digest = hashlib.sha1(self.mutated.encode()).hexdigest()[:4]
        return f"{self.mtype}_L{self.line}_{digest}"


def mutants(src_path: Path) -> list[Mutant]:
    text = src_path.read_text()
    lines = text.splitlines()
    drivers = build_driver_map(src_path)
    driver_lines: dict[int, set[str]] = {}
    for target, drvs in drivers.items():
        for d in drvs:
            driver_lines.setdefault(d.line, set()).add(target)
    params = _localparams(text)
    widths = _signal_widths(text)

    out: list[Mutant] = []
    seen: set[str] = set()

    def emit(mtype: str, idx: int, new_line: str) -> None:
        if new_line == lines[idx]:
            return
        new_lines = lines.copy()
        new_lines[idx] = new_line
        new_text = "\n".join(new_lines) + "\n"
        if new_text in seen:
            return
        seen.add(new_text)
        out.append(Mutant(mtype, idx + 1, lines[idx].strip(), new_line.strip(), new_text))

    for idx, line in enumerate(lines):
        code, _, comment = line.partition("//")
        ln = idx + 1

        # M3 / M4: invert an if-condition.
        span = _if_condition(code)
        if span:
            a, b = span
            cond = code[a:b]
            mtype = "M4" if RESET_NAMES.match(cond.strip()) else "M3"
            inverted = cond.strip()[1:].strip() if cond.strip().startswith("!") else f"!({cond})"
            emit(mtype, idx, code[:a] + inverted + code[b:] + _c(comment))

            # Conditions hold many real bugs: boundaries, wrong bit, wrong signal.
            def with_cond(new: str, a=a, b=b, code=code, comment=comment) -> str:
                return code[:a] + new + code[b:] + _c(comment)

            for new in _off_by_one(cond):
                emit("M2", idx, with_cond(new))
            for new in _swap_operators(cond):
                emit("M1", idx, with_cond(new))
            for new in _swap_equality(cond):
                emit("M3", idx, with_cond(new))
            for new in _bit_index(cond):
                emit("M6", idx, with_cond(new))
            for new in _swap_signals(cond, widths, ""):
                emit("M9", idx, with_cond(new))

        if ln not in driver_lines:
            continue
        for target in sorted(driver_lines[ln]):
            asg = _assignment(code, target)
            if not asg:
                continue
            op_a, op_b, rhs_a, rhs_b = asg
            head, op, rhs, tail = code[:op_a], code[op_a:op_b], code[rhs_a:rhs_b], code[rhs_b:]

            def with_rhs(new_rhs: str, head=head, op=op, tail=tail, comment=comment) -> str:
                return head + op + " " + new_rhs.strip() + tail + _c(comment)

            for new in _swap_operators(rhs):  # M1
                emit("M1", idx, with_rhs(new))
            for new in _off_by_one(rhs):  # M2
                emit("M2", idx, with_rhs(new))
            for new in _swap_equality(rhs):  # M3: == <-> !=
                emit("M3", idx, with_rhs(new))
            # M5: blocking <-> non-blocking (procedural assignments only).
            if "assign" not in head and not code.lstrip().startswith("wire"):
                new_op = "=" if op.strip() == "<=" else "<="
                emit("M5", idx, head.rstrip() + f" {new_op} " + rhs.strip() + tail + _c(comment))
            for new in _bit_index(rhs):  # M6
                emit("M6", idx, with_rhs(new))
            for new in _swap_names(rhs, params):  # M7: wrong FSM state / constant
                emit("M7", idx, with_rhs(new))
            for new in _swap_signals(rhs, widths, target):  # M9
                emit("M9", idx, with_rhs(new))

        # M8: drop a one-line else/default branch (keep the line, blank the code).
        stripped = code.strip()
        if re.match(r"^(else\b(?!\s+if\b)|default\s*:)", stripped) and stripped.endswith(";"):
            indent = code[: len(code) - len(code.lstrip())]
            keep = "else ;" if stripped.startswith("else") else "default: ;"
            emit("M8", idx, indent + keep + "  // branch removed")
    return out


# ---------------------------------------------------------------- helpers


def _c(comment: str) -> str:
    return ("//" + comment) if comment else ""


def _if_condition(code: str) -> tuple[int, int] | None:
    """(start, end) of the text inside `if ( ... )`, balanced parentheses."""
    m = re.search(r"\bif\s*\(", code)
    if not m:
        return None
    depth, start = 1, m.end()
    for i in range(start, len(code)):
        if code[i] == "(":
            depth += 1
        elif code[i] == ")":
            depth -= 1
            if depth == 0:
                return start, i
    return None


def _assignment(code: str, target: str) -> tuple[int, int, int, int] | None:
    """Locate `target [sel] (<=|=) rhs ;` -> (op_start, op_end, rhs_start, rhs_end)."""
    search_from = 0
    span = _if_condition(code)
    if span:
        search_from = span[1] + 1  # skip the condition, it may contain <= comparisons
    pat = re.compile(r"\b" + re.escape(target) + r"\b(\s*\[[^\]]*\])?\s*(<=|=)(?!=)")
    m = pat.search(code, search_from)
    if not m:
        return None
    op_a, op_b = m.start(2), m.end(2)
    end = code.find(";", op_b)
    if end < 0:
        return None
    return op_a, op_b, op_b, end


def _outside_brackets(s: str) -> list[bool]:
    """mask[i] is True when s[i] is not inside [...] or a sized literal."""
    mask, depth = [], 0
    for ch in s:
        if ch == "[":
            depth += 1
        mask.append(depth == 0)
        if ch == "]":
            depth -= 1
    for m in SIZED.finditer(s):
        for i in range(m.start(), m.end()):
            mask[i] = False
    return mask


OP_SWAPS = {"+": "-", "-": "+", "&": "|", "|": "&", "^": "|"}


def _swap_operators(rhs: str) -> list[str]:
    out, mask = [], _outside_brackets(rhs)
    for i, ch in enumerate(rhs):
        if ch not in OP_SWAPS or not mask[i]:
            continue
        doubled = (i + 1 < len(rhs) and rhs[i + 1] == ch) or (i > 0 and rhs[i - 1] == ch)
        if doubled or (i + 1 < len(rhs) and rhs[i + 1] == "="):  # &&, ||, comparisons
            continue
        out.append(rhs[:i] + OP_SWAPS[ch] + rhs[i + 1 :])
    return out


def _swap_equality(expr: str) -> list[str]:
    out = []
    for m in re.finditer(r"==|!=", expr):
        new = "!=" if m.group(0) == "==" else "=="
        out.append(expr[: m.start()] + new + expr[m.end() :])
    return out


def _off_by_one(expr: str) -> list[str]:
    """4'd9 -> 4'd8 / 4'd10 (if it fits). Only decimal sized literals."""
    out = []
    for m in SIZED.finditer(expr):
        width, base, digits = int(m.group(1)), m.group(2), m.group(3)
        if base != "d":
            continue
        val = int(digits)
        for new in (val - 1, val + 1):
            if 0 <= new < (1 << width):
                out.append(expr[: m.start()] + f"{width}'d{new}" + expr[m.end() :])
    return out


def _bit_index(rhs: str) -> list[str]:
    """name[3] -> name[2] / name[4]."""
    out = []
    for m in re.finditer(r"\b([A-Za-z_]\w*)\[(\d+)\]", rhs):
        n = int(m.group(2))
        for new in (n - 1, n + 1):
            if new >= 0:
                out.append(rhs[: m.start(2)] + str(new) + rhs[m.end(2) :])
    return out


def _swap_names(rhs: str, names: list[str]) -> list[str]:
    """Replace one occurrence of a localparam with the next one in declaration order."""
    out = []
    for m in IDENT.finditer(rhs):
        if m.group(0) in names and len(names) > 1:
            nxt = names[(names.index(m.group(0)) + 1) % len(names)]
            out.append(rhs[: m.start()] + nxt + rhs[m.end() :])
    return out


def _swap_signals(rhs: str, widths: dict[str, str], target: str) -> list[str]:
    """Replace one signal with another declared signal of the same width."""
    out = []
    for m in IDENT.finditer(rhs):
        name = m.group(0)
        if name not in widths:
            continue
        same = sorted(
            n for n, w in widths.items() if w == widths[name] and n not in (name, target, "clk")
        )
        if same:
            out.append(rhs[: m.start()] + same[0] + rhs[m.end() :])
    return out


def _localparams(text: str) -> list[str]:
    return re.findall(r"\blocalparam\s+(?:\[[^\]]*\]\s*)?([A-Za-z_]\w*)", text)


def _signal_widths(text: str) -> dict[str, str]:
    """name -> declared width ('' for 1 bit). Rough regex parse; good enough for M9."""
    widths: dict[str, str] = {}
    decl = re.compile(
        r"\b(?:input|output|inout|wire|reg|logic)\b(?:\s+(?:reg|wire|logic|signed))*"
        r"\s*(\[[^\]]*\])?\s*([A-Za-z_]\w*(?:\s*,\s*[A-Za-z_]\w*)*)"
    )
    for m in decl.finditer(text):
        width = (m.group(1) or "").replace(" ", "")
        for name in re.split(r"\s*,\s*", m.group(2)):
            if name and name not in KEYWORDS:
                widths.setdefault(name, width)
    return widths


if __name__ == "__main__":
    for mut in mutants(Path(sys.argv[1])):
        print(f"{mut.mtype} L{mut.line:<3} {mut.original}\n          -> {mut.mutated}")
