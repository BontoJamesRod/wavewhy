"""Stage 3: find the first cycle where DUT and reference disagree.

MVP Week 2. See docs/ARCHITECTURE.md section 3.4.

Rules:
- Reference 'x' = don't care (skip).
- DUT 'x'/'z' where the reference is a known value = mismatch.
- Compare only output signals (or the --outputs list).
- Bonus: also find the earliest diverging INTERNAL signal if names match.
"""

from __future__ import annotations

from wavewhy.models import CycleTable, Mismatch, SignalMismatch


def values_differ(expected: str, actual: str) -> bool:
    """True if `actual` is a real mismatch against `expected`."""
    if "x" in expected.lower():
        return False  # reference doesn't care
    return expected.lower().lstrip("0") != actual.lower().lstrip("0")


def first_mismatch(
    dut: CycleTable,
    ref: CycleTable,
    outputs: list[str],
    skip_cycles: int = 0,
) -> Mismatch | None:
    """Return the first divergence, or None if outputs match for every cycle.

    `outputs` empty -> compare every signal present in both tables
    (stopgap until output ports are auto-detected).
    Cycles beyond the shorter table are not compared.
    """
    common = _common_signals(dut, ref)
    if outputs:
        missing = [o for o in outputs if o not in common]
        if missing:
            raise ValueError(
                f"Output(s) {missing} not in both waveforms. Available: {sorted(common)}"
            )
        compared = list(outputs)
    else:
        compared = sorted(common)

    n = min(dut.num_cycles, ref.num_cycles)
    for cycle in range(skip_cycles, n):
        diffs = _diffs_at(dut, ref, cycle, compared)
        if diffs:
            break
    else:
        return None  # no output ever differed

    mismatch = Mismatch(
        cycle=cycle, time=dut.times[cycle], signals=diffs, seconds_per_tick=dut.seconds_per_tick
    )

    # Bonus: earliest internal (non-output) signal that diverges at or before the output.
    internal = sorted(common - set(compared))
    for c in range(skip_cycles, cycle + 1):
        early = _diffs_at(dut, ref, c, internal)
        if early:
            mismatch.first_internal_divergence = early[0].name
            mismatch.first_internal_divergence_cycle = c
            break
    return mismatch


def _common_signals(dut: CycleTable, ref: CycleTable) -> set[str]:
    if not dut.values or not ref.values:
        return set()
    return set(dut.values[0]) & set(ref.values[0])


def _diffs_at(
    dut: CycleTable, ref: CycleTable, cycle: int, signals: list[str]
) -> list[SignalMismatch]:
    d, r = dut.values[cycle], ref.values[cycle]
    return [
        SignalMismatch(name=s, expected=r[s], actual=d[s])
        for s in signals
        if values_differ(r[s], d[s])
    ]
