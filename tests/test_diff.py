"""Tests for wavewhy.diff.first_mismatch (stage 3)."""

import pytest

from wavewhy.diff import first_mismatch
from wavewhy.models import CycleTable


def table(**columns: list[str]) -> CycleTable:
    """Build a CycleTable from per-signal columns, sampled at t = 10, 20, 30, ..."""
    n = len(next(iter(columns.values())))
    return CycleTable(
        values=[{name: col[i] for name, col in columns.items()} for i in range(n)],
        times=[10 * (i + 1) for i in range(n)],
    )


def test_identical_tables_have_no_mismatch():
    t = table(count=["0", "1", "10"])
    assert first_mismatch(t, t, ["count"]) is None


def test_finds_first_differing_cycle():
    ref = table(count=["0", "1", "10", "11"])
    dut = table(count=["0", "1", "1", "10"])
    m = first_mismatch(dut, ref, ["count"])
    assert (m.cycle, m.time) == (2, 30)
    assert [(s.name, s.expected, s.actual) for s in m.signals] == [("count", "10", "1")]


def test_x_values():
    # Reference x = don't care; DUT x vs known reference = mismatch.
    ref = table(q=["x", "1", "1"])
    dut = table(q=["0", "1", "x"])
    m = first_mismatch(dut, ref, ["q"])
    assert m.cycle == 2


def test_reports_earliest_internal_divergence():
    ref = table(count=["0", "1", "10"], nxt=["1", "10", "11"])
    dut = table(count=["0", "1", "1"], nxt=["1", "1", "1"])
    m = first_mismatch(dut, ref, ["count"])
    assert m.cycle == 2
    assert m.first_internal_divergence == "nxt"
    assert m.first_internal_divergence_cycle == 1


def test_skip_cycles_ignores_early_differences():
    ref = table(q=["1", "0", "0"])
    dut = table(q=["0", "0", "1"])
    assert first_mismatch(dut, ref, ["q"], skip_cycles=1).cycle == 2


def test_no_outputs_compares_all_common_signals():
    ref = table(a=["0", "0"], b=["0", "1"])
    dut = table(a=["0", "0"], b=["0", "0"])
    assert first_mismatch(dut, ref, []).signals[0].name == "b"


def test_unknown_output_is_a_clear_error():
    t = table(count=["0"])
    with pytest.raises(ValueError, match="not in both waveforms"):
        first_mismatch(t, t, ["cnt"])


def test_mismatch_carries_the_tick_size_for_the_report():
    ref = table(count=["0", "1"])
    dut = table(count=["0", "0"])
    dut.seconds_per_tick = 1e-12
    assert first_mismatch(dut, ref, ["count"]).seconds_per_tick == 1e-12
