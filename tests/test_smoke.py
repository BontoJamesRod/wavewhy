"""Basic tests that work before any stage is implemented."""

import shutil
from pathlib import Path

import pytest

from wavewhy import runner
from wavewhy.diff import values_differ
from wavewhy.waveform import normalize_name

ROOT = Path(__file__).resolve().parents[1]


def test_normalize_name():
    assert normalize_name("tb.dut.count") == "count"
    assert normalize_name("tb.dut.count[3:0]") == "count"


def test_values_differ_rules():
    assert values_differ("0101", "0100")
    assert not values_differ("0101", "0101")
    assert not values_differ("x", "0101")  # reference x = don't care
    assert values_differ("0101", "x")  # DUT x vs known value = mismatch


@pytest.mark.skipif(shutil.which("iverilog") is None, reason="iverilog not installed")
def test_runner_hello_counter():
    res = runner.simulate(ROOT / "hello" / "counter.v", ROOT / "hello" / "tb.v")
    assert res.ok, res.compile_errors or res.stderr
    assert res.vcd_path is not None and res.vcd_path.exists()
