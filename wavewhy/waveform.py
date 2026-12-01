"""Stage 2: load a VCD and sample signals once per clock cycle.

MVP Week 2. See docs/ARCHITECTURE.md section 3.3.

YOU write this one (learning goal). Hints:
- vcdvcd: `VCDVCD(path)` -> `.signals` (list of names), `vcd[name].tv` (list of (time, value))
- Find the clock signal (e.g. ends with ".clk").
- Sample time = each NEGEDGE of the clock (value goes 1 -> 0) for posedge designs.
  Mid-cycle values are stable, which avoids race/delta-cycle confusion.
- For each sample time, look up every signal's latest value at or before that time.
- Normalize names: "tb.dut.count" -> "count" so DUT and reference line up.
"""

from __future__ import annotations

from bisect import bisect_left, bisect_right
from pathlib import Path

from vcdvcd import VCDVCD

from wavewhy.models import CycleTable


def load_cycles(vcd_path: Path, clock: str = "clk", edge: str = "pos") -> CycleTable:
    """Return per-cycle sampled values for all signals in the VCD.

    One cycle = one sample, taken at the edge OPPOSITE to `edge`
    (negedge for a posedge design), when every flop output is stable.
    """
    vcd = VCDVCD(str(vcd_path))
    signals = _pick_signals(vcd.signals)  # short name -> full hierarchical name

    if clock not in signals:
        raise ValueError(
            f"Clock '{clock}' not found in {vcd_path.name}. Signals: {sorted(signals)}"
        )

    sample_times = _sample_times(vcd[signals[clock]].tv, edge)

    # Per signal: change times (sorted) and the value after each change.
    changes = {}
    for short, full in signals.items():
        tv = vcd[full].tv
        changes[short] = ([t for t, _ in tv], [v.lower() for _, v in tv])

    active = _sample_times(vcd[signals[clock]].tv, "neg" if edge == "pos" else "pos")

    def snapshot(t: int, strictly_before: bool) -> dict[str, str]:
        row = {}
        for short, (times, values) in changes.items():
            # Index of the last change at (or strictly before) t; -1 = never changed yet.
            i = (bisect_left(times, t) if strictly_before else bisect_right(times, t)) - 1
            row[short] = values[i] if i >= 0 else "x"
        return row

    table = CycleTable(seconds_per_tick=_tick_seconds(vcd))
    for c, t in enumerate(sample_times):
        table.values.append(snapshot(t, strictly_before=False))
        table.times.append(t)
        # The last active edge before this sample (and after the previous one). A change
        # AT the edge time happens after the edge (e.g. `@(posedge clk) x = 1;`), so the
        # flops saw the value from strictly before it.
        lo = sample_times[c - 1] if c else -1
        k = bisect_left(active, t) - 1
        has_edge = k >= 0 and active[k] > lo
        table.pre_edge.append(snapshot(active[k], strictly_before=True) if has_edge else None)
    return table


def _tick_seconds(vcd: VCDVCD) -> float | None:
    """Seconds per VCD time unit, from `$timescale` (None if the file has none)."""
    try:
        return float(vcd.get_timescale()["timescale"])
    except (KeyError, TypeError, ValueError):
        return None


def _sample_times(clock_tv: list[tuple[int, str]], edge: str) -> list[int]:
    """Times of the clock edge opposite to the active `edge`.

    Only clean 0<->1 transitions count; x->0 at time 0 is not treated as an edge.
    """
    if edge not in ("pos", "neg"):
        raise ValueError(f"edge must be 'pos' or 'neg', got {edge!r}")
    # Active posedge -> sample on 1->0. Active negedge -> sample on 0->1.
    before, after = ("1", "0") if edge == "pos" else ("0", "1")

    times = []
    prev = None
    for t, v in clock_tv:
        if prev == before and v == after:
            times.append(t)
        prev = v
    return times


def _pick_signals(full_names: list[str]) -> dict[str, str]:
    """Map short name -> full name.

    When two names shorten to the same thing (e.g. the testbench wire 'tb.count'
    and the DUT port 'tb.dut.count'), keep the DEEPER one: it lives inside the design.
    """
    picked: dict[str, str] = {}
    for full in full_names:
        short = normalize_name(full)
        current = picked.get(short)
        if current is None or _depth(full) > _depth(current):
            picked[short] = full
    return picked


def _depth(full_name: str) -> int:
    return full_name.split("[")[0].count(".")


def normalize_name(hier_name: str) -> str:
    """'tb.dut.count[3:0]' -> 'count'. Adjust as needed for your testbenches."""
    leaf = hier_name.split(".")[-1]
    return leaf.split("[")[0]
