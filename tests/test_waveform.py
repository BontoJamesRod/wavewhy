"""Tests for wavewhy.waveform (stage 2: cycle sampling)."""

from pathlib import Path

import pytest

from wavewhy.waveform import load_cycles

FIXTURES = Path(__file__).resolve().parent / "fixtures"


def test_samples_on_negedge_for_posedge_design():
    # Clock: 0 @0, 1 @5, 0 @10, 1 @15, 0 @20, 1 @25, 0 @30 -> negedges at 10, 20, 30.
    t = load_cycles(FIXTURES / "tiny_counter.vcd", clock="clk", edge="pos")
    assert t.times == [10, 20, 30]
    assert [row["count"] for row in t.values] == ["0", "1", "10"]
    assert [row["reset"] for row in t.values] == ["1", "0", "0"]


def test_samples_on_posedge_for_negedge_design():
    t = load_cycles(FIXTURES / "tiny_counter.vcd", clock="clk", edge="neg")
    assert t.times == [5, 15, 25]
    # Value at a sample time includes changes made AT that time.
    assert [row["count"] for row in t.values] == ["0", "1", "10"]


def test_missing_clock_is_a_clear_error():
    with pytest.raises(ValueError, match="Clock 'clock' not found"):
        load_cycles(FIXTURES / "tiny_counter.vcd", clock="clock")


def test_pre_edge_sees_inputs_that_change_between_sample_and_edge():
    # Samples at negedges 10/20/30; active posedges at 5/15/25. rst falls at #12 (after
    # the t=10 sample, before the t=15 edge) and rises exactly AT the t=25 edge.
    t = load_cycles(FIXTURES / "pre_edge.vcd", clock="clk", edge="pos")
    assert [row["rst"] for row in t.values] == ["1", "0", "1"]
    pre = [row["rst"] for row in t.pre_edge]
    assert pre[1] == "0"  # what the flop saw at t=15: the #12 release, not the t=10 sample
    assert pre[2] == "0"  # a change AT the edge time comes after the edge
    assert t.pre_edge[0]["rst"] == "1"


def test_tick_size_comes_from_the_vcd_timescale():
    # `$timescale 1ns` -> one VCD time unit is 1e-9 s; the report uses it to print "90 ns"
    # instead of raw ticks (with `timescale 1ns/1ps` the ticks are ps, so 90 ns is 90000).
    t = load_cycles(FIXTURES / "tiny_counter.vcd", clock="clk", edge="pos")
    assert t.seconds_per_tick == pytest.approx(1e-9)
