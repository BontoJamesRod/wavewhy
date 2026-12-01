"""End-to-end CLI tests (need Icarus Verilog)."""

import json
import shutil
from pathlib import Path

import pytest
from typer.testing import CliRunner

from wavewhy.cli import app

ROOT = Path(__file__).resolve().parents[1]
DESIGN = ROOT / "eval" / "designs" / "counter_mod10"
pytestmark = pytest.mark.skipif(shutil.which("iverilog") is None, reason="iverilog not installed")


def run(*args):
    return CliRunner().invoke(app, ["diagnose", *map(str, args)])


@pytest.fixture
def buggy(tmp_path):
    dut = tmp_path / "dut.v"
    dut.write_text((DESIGN / "ref.v").read_text().replace("4'd9)\n", "4'd8)\n"))
    return dut


def test_markdown_report_to_file(buggy, tmp_path):
    out = tmp_path / "report.md"
    r = run("--dut", buggy, "--ref", DESIGN / "ref.v", "--tb", DESIGN / "tb.v",
            "--top", "counter_mod10", "--format", "md", "--out", out)  # fmt: skip
    assert r.exit_code == 0, r.output
    text = out.read_text(encoding="utf-8")
    assert "Mismatch at cycle" in text and "Suspect lines" in text


def test_json_report(buggy):
    r = run("--dut", buggy, "--ref", DESIGN / "ref.v", "--tb", DESIGN / "tb.v",
            "--top", "counter_mod10", "--format", "json")  # fmt: skip
    assert r.exit_code == 0, r.output
    data = json.loads(r.output)
    assert data["mismatch"]["signals"][0]["name"] in ("count", "wrap")
    assert data["evidence"]["suspects"][0]["file"] == "dut.v"  # names only, no paths


def test_bad_clock_is_a_clean_error(buggy):
    r = run("--dut", buggy, "--ref", DESIGN / "ref.v", "--tb", DESIGN / "tb.v",
            "--top", "counter_mod10", "--clock", "clock")  # fmt: skip
    assert r.exit_code == 1
    assert "Clock 'clock' not found" in r.output


def test_unreachable_llm_degrades_to_a_note(buggy, monkeypatch):
    monkeypatch.setenv("OLLAMA_HOST", "http://127.0.0.1:9")  # nothing listens here
    r = run("--dut", buggy, "--ref", DESIGN / "ref.v", "--tb", DESIGN / "tb.v",
            "--top", "counter_mod10", "--llm", "ollama:nosuch")  # fmt: skip
    assert r.exit_code == 0, r.output
    assert "LLM explanation skipped" in r.output


HIER = ROOT / "tests" / "fixtures" / "hier"


def test_bug_inside_a_submodule_is_ranked_first():
    # The bug is in `inc` (line 2), instantiated by `top`. The testbench also releases
    # reset mid-cycle (#12), which once made replay blame `if (rst)` instead.
    r = run("--dut", HIER / "dut.v", "--ref", HIER / "ref.v", "--tb", HIER / "tb.v",
            "--top", "top", "--format", "json")  # fmt: skip
    assert r.exit_code == 0, r.output
    data = json.loads(r.output)
    assert data["suspects"][0]["line"] == 2


def test_top_and_clock_are_optional_and_waves_can_be_kept(buggy, tmp_path):
    waves = tmp_path / "waves"
    r = run("--dut", buggy, "--ref", DESIGN / "ref.v", "--tb", DESIGN / "tb.v",
            "--waves", waves, "--format", "json")  # fmt: skip
    assert r.exit_code == 0, r.output
    data = json.loads(r.output)
    assert any("top module: 'counter_mod10' (auto-detected" in n for n in data["notes"])
    assert any("posedge clk (auto-detected" in n for n in data["notes"])
    assert {p.name for p in waves.iterdir()} == {"dut.vcd", "ref.vcd", "dut.gtkw", "ref.gtkw"}
    save = (waves / "dut.gtkw").read_text(encoding="utf-8")
    marker = next(ln for ln in save.splitlines() if ln.startswith("*")).split()[1]
    assert int(marker) == data["mismatch"]["time"]
    assert len(data["gtkwave"]) == 2 and "dut.gtkw" in data["gtkwave"][0]


def test_demo_runs_out_of_the_box_and_finds_its_bug():
    r = CliRunner().invoke(app, ["demo"])
    assert r.exit_code == 0, r.output
    assert "Mismatch at cycle" in r.output
    first = r.output.split("Suspect lines")[1].splitlines()[1]
    assert "dut.v:18" in first  # the bug the demo plants (see wavewhy/demo/dut.v)


def test_wrong_top_is_a_clean_error():
    r = run("--dut", HIER / "dut.v", "--ref", HIER / "ref.v", "--tb", HIER / "tb.v",
            "--top", "nope")  # fmt: skip
    assert r.exit_code == 1
    assert "No module named 'nope'" in r.output


def test_values_are_shown_in_decimal():
    from wavewhy.report import show

    assert (show("10"), show("1111"), show("1"), show("x"), show("1x0")) == (
        "2",
        "15",
        "1",
        "x",
        "b1x0",
    )


def test_doctor_reports_required_and_optional_tools(monkeypatch):
    monkeypatch.setenv("OLLAMA_HOST", "http://127.0.0.1:9")  # nothing listens here
    r = CliRunner().invoke(app, ["doctor"])
    assert r.exit_code == 0, r.output  # optional tools missing is not a failure
    assert "iverilog" in r.output and "gtkwave" in r.output
    assert "ollama: not reachable" in r.output


MULTI = ROOT / "tests" / "fixtures" / "multi"


def test_shared_submodule_files_are_compiled_with_both_designs():
    # `inc` lives in its own file (inc.v), as in most real projects; the bug is in top
    # (reset value 2 instead of 0, line 5).
    r = run("--dut", MULTI / "dut.v", "--ref", MULTI / "ref.v", "--tb", MULTI / "tb.v",
            "--extra", MULTI / "inc.v", "--format", "json")  # fmt: skip
    assert r.exit_code == 0, r.output
    data = json.loads(r.output)
    assert data["suspects"][0]["line"] == 5


def test_redirected_output_on_a_legacy_codepage_does_not_crash():
    # `wavewhy diagnose ... > out.txt` on Windows gives Python a cp1252 stdout, which
    # cannot encode ✗/✓/… and used to crash the report. The CLI switches to UTF-8.
    import os
    import subprocess
    import sys

    env = {**os.environ, "PYTHONIOENCODING": "cp1252"}
    p = subprocess.run([sys.executable, "-m", "wavewhy.cli", "demo"], capture_output=True,
                       env=env, cwd=ROOT, timeout=120)  # fmt: skip
    assert p.returncode == 0, p.stderr.decode("utf-8", "replace")[-500:]
    assert "✗ Mismatch" in p.stdout.decode("utf-8")
