"""Tests for wavewhy.runner (stage 1: compile + simulate). Need Icarus Verilog."""

import shutil
from pathlib import Path

import pytest

from wavewhy.runner import simulate

ROOT = Path(__file__).resolve().parents[1]
HIER = ROOT / "tests" / "fixtures" / "hier"
pytestmark = pytest.mark.skipif(shutil.which("iverilog") is None, reason="iverilog not installed")


def test_simulates_in_a_temp_dir_and_leaves_sources_alone():
    before = sorted(p.name for p in HIER.iterdir())
    r = simulate(HIER / "ref.v", HIER / "tb.v")
    try:
        assert r.ok and r.vcd_path is not None and r.vcd_path.exists()
        assert HIER not in r.vcd_path.parents  # never writes into the user's folder
    finally:
        shutil.rmtree(r.vcd_path.parent, ignore_errors=True)
    assert sorted(p.name for p in HIER.iterdir()) == before


def test_compile_error_is_reported(tmp_path):
    bad = tmp_path / "bad.v"
    bad.write_text(
        "module top(input clk, output reg q);\n  always @(posedge clk) q <= ;\nendmodule\n"
    )
    r = simulate(bad, HIER / "tb.v")
    assert not r.ok and r.vcd_path is None
    assert "bad.v" in r.compile_errors


def test_missing_finish_times_out(tmp_path):
    tb = tmp_path / "tb.v"
    tb.write_text(
        "module tb;\n  reg clk = 0;\n  always #5 clk = ~clk;\n"
        '  initial begin $dumpfile("wave.vcd"); $dumpvars(0, tb); end\nendmodule\n'
    )
    design = tmp_path / "d.v"
    design.write_text("module d; endmodule\n")
    r = simulate(design, tb, timeout_s=2)
    assert r.timed_out and not r.ok


def test_testbench_without_dump_is_dumped_anyway(tmp_path):
    # Class testbenches often have no $dumpfile/$dumpvars. The runner adds its own dump
    # module (a second simulation root) instead of failing; the user's file is untouched.
    tb = tmp_path / "tb.v"
    tb.write_text(
        (HIER / "tb.v").read_text().replace('$dumpfile("wave.vcd"); $dumpvars(0, tb);', "")
    )
    assert "$dump" not in tb.read_text()
    r = simulate(HIER / "ref.v", tb)
    try:
        assert r.ok, r.compile_errors
        from vcdvcd import VCDVCD

        assert "tb.dut.q[3:0]" in VCDVCD(str(r.vcd_path), only_sigs=True).signals
    finally:
        if r.vcd_path:
            shutil.rmtree(r.vcd_path.parent, ignore_errors=True)
    assert "$dump" not in tb.read_text()


def test_utf8_bom_from_windows_editors_still_compiles(tmp_path):
    # Notepad / PowerShell Set-Content save UTF-8 with a byte-order mark, which Icarus
    # rejects ("Unknown module type"). The runner compiles a BOM-free copy instead.
    bom = tmp_path / "ref_bom.v"
    bom.write_bytes(b"\xef\xbb\xbf" + (HIER / "ref.v").read_bytes())
    r = simulate(bom, HIER / "tb.v")
    try:
        assert r.ok, r.compile_errors
    finally:
        if r.vcd_path:
            shutil.rmtree(r.vcd_path.parent, ignore_errors=True)
