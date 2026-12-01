"""Tests for wavewhy.report: display only (names, plain-English reasons, wave window)."""

import shutil
from pathlib import Path

import pytest

from wavewhy.report import explain, show, state_names, to_markdown

ROOT = Path(__file__).resolve().parents[1]

FSM = """
module t(input clk, input rst, input go, output reg [1:0] light);
  localparam GREEN = 2'd0;
  localparam YELLOW = 2'd1;
  localparam RED = 2'd2;
  localparam MAX = 4'd9;
  reg [3:0] count;
  always @(posedge clk)
    if (rst) light <= RED;
    else case (light)
      RED: if (go) light <= GREEN;
      GREEN: light <= YELLOW;
      default: light <= RED;
    endcase
  always @(posedge clk) if (count == MAX) count <= 4'd0;
endmodule
"""


def test_state_names_need_two_distinct_constants():
    names = state_names(FSM)
    assert names["light"] == {0: "GREEN", 1: "YELLOW", 2: "RED"}
    assert "count" not in names  # one constant (a limit), not a state encoding


def test_show_uses_state_names_when_known():
    n = {0: "GREEN", 1: "YELLOW"}
    assert show("1", n) == "YELLOW (1)"
    assert show("11", n) == "3"  # unnamed value stays a number
    assert show("x", n) == "x"


def test_every_reason_code_becomes_a_sentence():
    reason = (
        "directly drives light; drives the earliest diverging internal signal; "
        "replay: runs on the reference state and gives light=1, expected 0; "
        "replay: chooses the branch that gives light=1; "
        "replay: blocks the branch that gives light=0; "
        "replay: lines 8, 10 all give wrong light on the reference state; "
        "this decision is on every one of those paths; "
        "lint: q is assigned with both '=' and '<=' in clocked logic; "
        "line 12 then reads the NEW value; "
        "empty branch: r is not assigned on this path, which infers a latch"
    )
    out = explain(reason, {"light": {0: "GREEN", 1: "YELLOW"}}, cycle=9)
    text = " ".join(out)
    assert "replay:" not in text and "lint:" not in text  # no raw codes leak through
    assert "light = YELLOW, but GREEN was expected" in text
    assert "values for cycle 9" in text
    assert "lines 8, 10 all give wrong light" in text
    assert "Line 12 reads it after the update" in text
    assert "infers a latch" in text


@pytest.mark.skipif(shutil.which("iverilog") is None, reason="iverilog not installed")
def test_real_reasons_are_all_translated_and_wave_rows_are_unique(tmp_path):
    from wavewhy.pipeline import diagnose

    # Guards against replay.py rewording a reason without report.py following.
    design = ROOT / "eval" / "designs" / "traffic"
    ref = design / "ref.v"
    dut = tmp_path / "dut.v"
    dut.write_text(ref.read_text().replace("light <= GREEN;", "light <= YELLOW;", 1))
    d = diagnose(dut, ref, design / "tb.v", "traffic")
    for s in d.suspects:
        for sentence in explain(s.reason, {}):
            assert not sentence.lower().startswith(("replay", "lint")), sentence
    md = to_markdown(d)
    assert "GREEN (0)" in md and "YELLOW (1)" in md  # state names in the report
    wave = md.split("## Leading up to it")[1].split("##")[0]
    rows = [ln.split("|")[1].strip() for ln in wave.splitlines() if ln.startswith("| `")]
    assert len(rows) == len(set(rows)) and rows[0] == "`light`"


def test_times_are_shown_in_real_units():
    from wavewhy.report import show_time

    assert show_time(90000, 1e-12) == "90 ns"
    assert show_time(125, 1e-9) == "125 ns"
    assert show_time(1500, 1e-9) == "1.5 us"
    assert show_time(7, None) == "7"  # unknown timescale: raw ticks, as before
