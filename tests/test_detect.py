"""Tests for auto-detecting --top/--clock (wavewhy.detect) and GTKWave save files."""

from pathlib import Path

import pytest

from wavewhy.detect import find_clock, find_top
from wavewhy.gtkwave import save_file
from wavewhy.waveform import load_cycles

FIXTURES = Path(__file__).parent / "fixtures"


def test_top_is_the_module_nobody_instantiates():
    assert find_top(FIXTURES / "hier" / "ref.v") == "top"  # not the submodule `inc`


def test_two_unrelated_modules_need_an_explicit_top(tmp_path):
    f = tmp_path / "two.v"
    f.write_text("module a(input x); endmodule\nmodule b(input y); endmodule\n")
    with pytest.raises(ValueError, match=r"Several top-level modules.*a, b"):
        find_top(f)


def test_clock_beats_async_reset_and_keeps_its_edge(tmp_path):
    f = tmp_path / "neg.v"
    f.write_text(
        "module m(input clk_i, input rst, output reg q, output reg r);\n"
        "  // posedge rst in a comment does not count\n"
        "  always @(negedge clk_i or posedge rst) if (rst) q <= 0; else q <= ~q;\n"
        "  always @(negedge clk_i) r <= q;\n"
        "endmodule\n"
    )
    assert find_clock(f) == ("clk_i", "neg")


def test_purely_combinational_design_has_no_clock(tmp_path):
    f = tmp_path / "comb.v"
    f.write_text("module m(input a, output y); assign y = ~a; endmodule\n")
    assert find_clock(f) is None


def test_gtkwave_save_file_marks_the_failing_cycle():
    vcd = FIXTURES / "tiny_counter.vcd"
    cycles = load_cycles(vcd, clock="clk", edge="pos")  # samples at 10, 20, 30
    text = save_file(vcd, ["clk", "count", "nosuch"], cycle=2, cycles=cycles)
    lines = text.splitlines()
    assert f'[dumpfile] "{vcd}"' in lines
    assert next(ln for ln in lines if ln.startswith("*")).split()[1] == "30"  # marker
    # Full hierarchical names (the deeper DUT copy), 1-bit binary, vectors decimal;
    # unknown names are skipped instead of breaking the file.
    assert lines[-4:] == ["@28", "tb.dut.clk", "@24", "tb.dut.count[3:0]"]
