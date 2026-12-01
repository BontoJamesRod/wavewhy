"""Stage 7: print the diagnosis (pretty terminal / markdown / json).

Display only: everything here is derived from the Diagnosis (including the evidence
packet), and nothing here changes what the LLM sees. The JSON output keeps raw values.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict
from pathlib import Path

from rich.console import Console
from rich.padding import Padding
from rich.table import Table

from wavewhy.models import Diagnosis, Suspect
from wavewhy.replay import local_params

console = Console()

FULL_SUSPECTS = 3  # shown with every reason; the rest get one short line each
MAX_SUSPECTS = 6
WAVE_BEFORE = 4  # cycles of waveform shown before the failing one
WAVE_SIGNALS = 4

Names = dict[str, dict[int, str]]  # signal -> value -> localparam name


# ------------------------------------------------------------------ values


def show(value: str, names: dict[int, str] | None = None) -> str:
    """Display form of a VCD value string: decimal when every bit is known.

    VCD stores vectors as binary without leading zeros, so "10" means two, not ten.
    Values containing x/z stay as bits (prefixed with b) because they have no number.
    With `names` (a state encoding), a known value shows as its name: "YELLOW (1)".
    """
    v = value.lower()
    known = set(v) <= {"0", "1"}
    if names and known and v and int(v, 2) in names:
        return f"{names[int(v, 2)]} ({int(v, 2)})"
    if len(v) > 1 and known:
        return str(int(v, 2))
    if len(v) > 1:
        return "b" + v
    return v


_UNITS = [(1.0, "s"), (1e-3, "ms"), (1e-6, "us"), (1e-9, "ns"), (1e-12, "ps"), (1e-15, "fs")]


def show_time(ticks: int, seconds_per_tick: float | None) -> str:
    """VCD ticks in the largest unit that keeps the number >= 1: 90000 ps -> "90 ns"."""
    if not seconds_per_tick:
        return str(ticks)
    seconds = ticks * seconds_per_tick
    scale, unit = next(((s, u) for s, u in _UNITS if seconds >= s), _UNITS[-1])
    return f"{round(seconds / scale, 3):g} {unit}"


def state_names(source: str) -> Names:
    """Which signals hold named states, and the name of each value.

    A signal counts as a state when it is assigned or compared with at least two
    different localparams that have different values (`state <= S1`, `case (state)
    S0: ...`, `next = x ? S1 : S0`). One constant alone (e.g. `count == MAX`) is a limit,
    not an encoding, so it is left as a number.
    """
    params = {n: v for n, (v, _) in local_params(source).items()}
    if not params:
        return {}
    alt = "|".join(sorted(map(re.escape, params), key=len, reverse=True))
    used: dict[str, set[str]] = {}
    # sig <= ... P ... ;   sig = ... P ... ;   sig == P   sig != P
    for m in re.finditer(r"\b(\w+)\s*(?:<=|=)(?!=)\s*([^;]*)", source):
        sig, rhs = m.group(1), m.group(2)
        used.setdefault(sig, set()).update(re.findall(rf"\b({alt})\b", rhs))
    for m in re.finditer(rf"\b(\w+)\s*[!=]=\s*({alt})\b", source):
        used.setdefault(m.group(1), set()).add(m.group(2))
    # case (sig) ... P: ... endcase
    for m in re.finditer(r"\bcase[xz]?\s*\(\s*(\w+)\s*\)(.*?)\bendcase\b", source, re.S):
        labels = re.findall(rf"^\s*({alt})\s*(?:,|:)", m.group(2), re.M)
        used.setdefault(m.group(1), set()).update(labels)
    out: Names = {}
    for sig, ps in used.items():
        if sig in params:
            continue
        by_value = {params[p]: p for p in sorted(ps)}
        if len(by_value) >= 2:
            out[sig] = by_value
    return out


def _source_of(d: Diagnosis) -> str:
    """The DUT source from the evidence packet (stored with line numbers)."""
    numbered = (d.evidence or {}).get("dut_source", "")
    return "\n".join(re.sub(r"^\s*\d+: ?", "", ln) for ln in numbered.splitlines())


# ------------------------------------------------------------------ reasons


def _val(sig: str, text: str, names: Names) -> str:
    """'3' / '0xff' from a replay reason -> the state name when there is one."""
    n = int(text, 16) if text.lower().startswith("0x") else int(text)
    if sig in names and n in names[sig]:
        return names[sig][n]
    return str(n)


def explain(reason: str, names: Names, cycle: int | None = None) -> list[str]:
    """Turn the ranking's terse reason codes into short plain-English sentences."""
    # "for": clocked logic uses the values going into the cycle, combinational the values
    # at it; replay picked the right ones, the sentence should not claim either.
    at = f" for cycle {cycle}" if cycle is not None else ""
    out: list[str] = []
    for part in (p.strip() for p in reason.split(";")):
        part = part.removeprefix("replay: ")
        if m := re.fullmatch(
            r"runs on the reference state and gives (\w+)=(\w+), expected (\w+)", part
        ):
            s, got, exp = m.groups()
            got, exp = _val(s, got, names), _val(s, exp, names)
            out.append(f"Fed the correct design's values{at}, this line gives "
                       f"{s} = {got}, but {exp} was expected.")  # fmt: skip
        elif m := re.fullmatch(r"chooses the branch that gives (\w+)=(\w+)", part):
            s, got = m.groups()
            out.append(f"This decision picks the branch that sets {s} = {_val(s, got, names)}.")
        elif m := re.fullmatch(r"blocks the branch that gives (\w+)=(\w+)", part):
            s, exp = m.groups()
            out.append(f"It also blocks the branch that would set {s} = {_val(s, exp, names)}.")
        elif part == "this decision is on every one of those paths":
            continue  # tail of the "lines ... all give wrong" reason, split off at its ';'
        elif m := re.fullmatch(
            r"lines ([\d, ]+) all give wrong (\w+) on the reference state", part
        ):
            lines, s = m.groups()
            out.append(f"Across the whole run, lines {lines} all give wrong {s}; this "
                       "decision is the only thing those branches share.")  # fmt: skip
        elif m := re.fullmatch(
            r"lint: (\w+) is assigned with both '=' and '<=' in clocked logic", part
        ):
            out.append(f"{m.group(1)} uses both '=' (blocking) and '<=' (non-blocking) "
                       "in clocked logic: later lines may see its new value early.")  # fmt: skip
        elif m := re.fullmatch(r"line (\d+) then reads the NEW value", part):
            out.append(f"Line {m.group(1)} reads it after the update (a race).")
        elif part == "lint: blocking '=' in a clocked block":
            out.append("Blocking '=' inside clocked logic; flip-flops normally use '<='.")
        elif part.startswith("empty branch:"):
            # Keep the signal name's case (Verilog is case-sensitive).
            out.append("Empty branch: " + part.removeprefix("empty branch: ") + ".")
        elif part == "drives the earliest diverging internal signal":
            out.append("Drives the first internal signal that went wrong.")
        elif part:
            out.append(part[0].upper() + part[1:] + ".")
    return out


def _headline(s: Suspect) -> str:
    """The first plain fact about a suspect: where it sits in the cone."""
    first = s.reason.split(";")[0].strip()
    return first[0].upper() + first[1:] + "." if first else ""


# ------------------------------------------------------------------ waveform


def _wave_rows(d: Diagnosis) -> tuple[list[int], list[tuple[str, list[str], list[str]]]]:
    """Cycles and (signal, expected, actual) rows for the window before the failure."""
    win = (d.evidence or {}).get("waveform_window") or {}
    cycles: list[int] = win.get("cycles", [])
    sigs = win.get("signals", {})
    if not cycles or d.mismatch is None:
        return [], []
    end = cycles.index(d.mismatch.cycle) + 1 if d.mismatch.cycle in cycles else len(cycles)
    start = max(0, end - WAVE_BEFORE - 1)
    order = list(
        dict.fromkeys([m.name for m in d.mismatch.signals] + [s.signal for s in d.suspects])
    )
    rows = []
    for sig in order[:WAVE_SIGNALS]:
        exp, act = sigs.get(f"{sig}_expected"), sigs.get(f"{sig}_actual")
        if exp is not None and act is not None:
            rows.append((sig, exp[start:end], act[start:end]))
    return cycles[start:end], rows


# ------------------------------------------------------------------ outputs


def print_pretty(d: Diagnosis) -> None:
    for note in d.notes:
        console.print(f"[yellow]note:[/] {note}")

    if d.mismatch is None:
        console.print("[green]✓ Outputs match the reference for every cycle.[/]")
        console.print("  (If you expected a bug, your testbench may not exercise it.)")
        _print_gtkwave(d)
        return

    names = state_names(_source_of(d))
    m = d.mismatch
    console.print(
        f"[red bold]✗ Mismatch at cycle {m.cycle} (time {show_time(m.time, m.seconds_per_tick)})[/]"
    )
    t = Table("signal", "expected", "actual")
    for s in m.signals:
        n = names.get(s.name)
        t.add_row(s.name, show(s.expected, n), f"[red]{show(s.actual, n)}[/]")
    console.print(t)

    cycles, rows = _wave_rows(d)
    if rows:
        console.print("\n[bold]Leading up to it[/] [dim](expected / actual per cycle)[/]")
        w = Table("signal", *[str(c) for c in cycles], show_lines=False)
        for sig, exp, act in rows:
            n = names.get(sig)
            cells = []
            for e, a in zip(exp, act, strict=True):
                if e == a:
                    cells.append(show(e, n))
                else:
                    cells.append(f"{show(e, n)} / [red]{show(a, n)}[/]")
            w.add_row(sig, *cells)
        console.print(w)

    if d.suspects:
        console.print("\n[bold]Suspect lines (most likely first):[/]")
        for i, s in enumerate(d.suspects[:MAX_SUSPECTS], start=1):
            name = Path(s.file).name
            console.print(f"  {i}. [bold]{name}:{s.line}[/]  [cyan]{s.code}[/]")
            if i <= FULL_SUSPECTS:
                for sentence in [_headline(s), *explain(s.reason, names, m.cycle)[1:]]:
                    # Hanging indent: a long reason wraps under its text, not at column 0.
                    console.print(Padding(f"[dim]•[/] {sentence}", (0, 0, 0, 7)))
        if len(d.suspects) > MAX_SUSPECTS:
            more = len(d.suspects) - MAX_SUSPECTS
            console.print(f"  [dim]… {more} more lower-ranked lines (all in --format json)[/]")

    if d.explanation:
        e = d.explanation
        console.print(f"\n[bold]Explanation[/] [dim](LLM, confidence: {e.confidence})[/]")
        console.print(f"  Root cause: {e.root_cause_line}")
        console.print(f"  What went wrong: {e.what_went_wrong}")
        console.print(f"  Why: {e.why}")
        console.print(f"  Suggested fix: {e.suggested_fix}")
    _print_gtkwave(d)


def _print_gtkwave(d: Diagnosis) -> None:
    if d.gtkwave:
        console.print("\n[bold]Open in GTKWave[/] [dim](marker on the failing cycle)[/]")
        for cmd in d.gtkwave:  # soft_wrap keeps each command on one line for copy-paste
            console.print("  " + cmd, markup=False, highlight=False, soft_wrap=True)


def to_markdown(d: Diagnosis) -> str:
    """A report you can paste into an issue or lab notes."""
    out = ["# WaveWhy diagnosis", ""]
    out += [f"> note: {n}" for n in d.notes]
    if d.notes:
        out.append("")
    if d.mismatch is None:
        out.append("✓ Outputs match the reference for every cycle.")
        return "\n".join(out + _md_gtkwave(d)) + "\n"

    names = state_names(_source_of(d))
    m = d.mismatch
    out += [f"## ✗ Mismatch at cycle {m.cycle} (time {show_time(m.time, m.seconds_per_tick)})", ""]
    out += ["| signal | expected | actual |", "|---|---|---|"]
    for s in m.signals:
        n = names.get(s.name)
        out.append(f"| `{s.name}` | `{show(s.expected, n)}` | `{show(s.actual, n)}` |")
    if m.first_internal_divergence:
        out += [
            "",
            f"Earliest internal divergence: `{m.first_internal_divergence}` "
            f"at cycle {m.first_internal_divergence_cycle}.",
        ]

    cycles, rows = _wave_rows(d)
    if rows:
        out += ["", "## Leading up to it (expected / actual)", ""]
        out += ["| signal | " + " | ".join(map(str, cycles)) + " |"]
        out += ["|---" * (len(cycles) + 1) + "|"]
        for sig, exp, act in rows:
            n = names.get(sig)
            cells = [show(e, n) if e == a else f"{show(e, n)} / **{show(a, n)}**"
                     for e, a in zip(exp, act, strict=True)]  # fmt: skip
            out.append(f"| `{sig}` | " + " | ".join(cells) + " |")

    if d.suspects:
        out += ["", "## Suspect lines (most likely first)", ""]
        for i, s in enumerate(d.suspects[:5], start=1):
            out.append(f"{i}. `{Path(s.file).name}:{s.line}` `{s.code}`")
            for sentence in [_headline(s), *explain(s.reason, names, m.cycle)[1:]]:
                out.append(f"   - {sentence}")

    if d.explanation:
        e = d.explanation
        out += [
            "",
            f"## Explanation (LLM, confidence: {e.confidence})",
            "",
            f"- **Root cause:** {e.root_cause_line}",
            f"- **What went wrong:** {e.what_went_wrong}",
            f"- **Why:** {e.why}",
            f"- **Suggested fix:** {e.suggested_fix}",
        ]
    return "\n".join(out + _md_gtkwave(d)) + "\n"


def _md_gtkwave(d: Diagnosis) -> list[str]:
    if not d.gtkwave:
        return []
    return ["", "## Open in GTKWave", "", "```", *d.gtkwave, "```"]


def to_json(d: Diagnosis) -> str:
    return json.dumps(asdict(d), indent=2, default=str)
