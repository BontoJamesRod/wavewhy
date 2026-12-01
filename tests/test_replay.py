"""Tests for wavewhy.replay: the expression evaluator and golden-state re-ranking."""

import shutil
from pathlib import Path

import pytest
from pyslang.syntax import SyntaxTree

from wavewhy.replay import Evaluator, local_params, parse_bits, parse_literal, signal_widths
from wavewhy.tracer import build_driver_map

ROOT = Path(__file__).resolve().parents[1]


def rhs_of(expr: str):
    """Parse `assign y = <expr>;` and return the RHS node (and the tree, kept alive)."""
    tree = SyntaxTree.fromText(f"module m; assign y = {expr}; endmodule")
    found = []

    def walk(n):
        if n is None or not hasattr(n, "kind") or not hasattr(n, "__len__"):
            return
        if str(n.kind) == "SyntaxKind.AssignmentExpression":
            found.append(n[2])
        for i in range(len(n)):
            walk(n[i])

    walk(tree.root)
    return found[0], tree


ENV = {"a": "1010", "b": "11", "s": "1"}
WIDTHS = {"a": 4, "b": 4, "s": 1}


@pytest.mark.parametrize(
    "expr, expected",
    [
        ("a + b", 13),
        ("a - b - 4'd8", (10 - 3 - 8) & 0xF),  # wraps at the operand width
        ("{1'b1, a}", 0b11010),
        ("a[3]", 1),
        ("a[2:1]", 0b01),
        ("s ? 4'd9 : 8'hFF", 9),
        ("!(a == 4'd10)", 0),
        ("~b", 0b1100),
        ("(a != 0) && s", 1),
        ("x_unknown || 1'b1", 1),  # short-circuit despite an unknown operand
    ],
)
def test_evaluator(expr, expected):
    node, _tree = rhs_of(expr)
    v = Evaluator(ENV, WIDTHS, {}).eval(node)
    assert v is not None and v[0] == expected


def test_unknown_values_stay_unknown():
    node, _tree = rhs_of("a + q")  # q not in the waveform
    assert Evaluator(ENV, WIDTHS, {}).eval(node) is None
    assert parse_bits("1x0") is None


def test_literals_widths_params():
    assert parse_literal("8'hFF") == (255, 8)
    assert parse_literal("4'bx01") is None
    text = "module m(input [7:0] a, b, output reg q);\n localparam S2 = 3'd2;\nendmodule"
    assert signal_widths(text) == {"a": 8, "b": 8, "q": 1}
    assert local_params(text) == {"S2": (2, 3)}


def test_driver_guards_and_clocking():
    d = build_driver_map(ROOT / "tests" / "fixtures" / "tracer_mix.v")
    case_item = next(x for x in d["q"] if x.line == 12)
    assert case_item.clocked
    assert [g.kind for g in case_item.guards] == ["if", "if", "case"]
    assert [g.polarity for g in case_item.guards[:2]] == [False, True]  # else-if (en)
    assert case_item.guards[2].line == 12  # case decision sits on the item's label line
    assert not d["t"][0].clocked
    assert case_item.blocking is False and d["t"][0].blocking is True  # `<=` vs `assign =`


@pytest.mark.skipif(shutil.which("iverilog") is None, reason="iverilog not installed")
def test_blocking_assignment_in_clocked_block_is_flagged(tmp_path):
    from wavewhy.pipeline import diagnose

    design = ROOT / "eval" / "designs" / "pipe3"
    ref = design / "ref.v"
    dut = tmp_path / "dut.v"
    dut.write_text(ref.read_text().replace("s1 <= d;", "s1 = d;"))  # s2 now gets the NEW s1
    d = diagnose(dut, ref, design / "tb.v", "pipe3")
    assert d.mismatch is not None
    top = d.suspects[0]
    assert top.line == 10 and "both '=' and '<='" in top.reason


def test_blocking_temp_is_not_flagged_as_a_race(tmp_path):
    # `prod = a * b; acc <= acc + prod;` is normal style: prod is only ever assigned with `=`.
    from wavewhy.tracer import build_driver_map

    d = build_driver_map(ROOT / "eval" / "holdout" / "mac" / "ref.v")
    prod = d["prod"][0]
    assert prod.clocked and prod.blocking
    assert all(o.blocking for o in d["prod"])  # not mixed -> no race boost


@pytest.mark.skipif(shutil.which("iverilog") is None, reason="iverilog not installed")
def test_replay_ranks_off_by_one_wrap_first(tmp_path):
    from wavewhy.pipeline import diagnose

    design = ROOT / "eval" / "designs" / "counter_mod10"
    ref = design / "ref.v"
    bad = ref.read_text().replace("if (count == 4'd9)", "if (count == 4'd8)")
    dut = tmp_path / "dut.v"
    dut.write_text(bad)
    d = diagnose(dut, ref, design / "tb.v", "counter_mod10")
    assert d.mismatch is not None
    # At the failing cycle two explanations tie: line 8 runs and gives 0 (RHS hypothesis)
    # and line 7 picks that branch (condition hypothesis). Over the whole trace, lines 8
    # AND 10 give wrong values (wrap at 8, then 9+1 at 9); the only decision on both
    # paths is line 7, so the single-fault check puts it first.
    top = d.suspects[0]
    assert top.line == 7, [(s.line, s.reason) for s in d.suspects[:3]]
    assert "lines 8, 10 all give wrong count" in top.reason


@pytest.mark.skipif(shutil.which("iverilog") is None, reason="iverilog not installed")
def test_failure_at_first_sample_still_ranks_without_replay(tmp_path):
    from wavewhy.pipeline import diagnose

    bad = (ROOT / "hello" / "counter.v").read_text().replace("if (reset)", "if (!reset)")
    dut = tmp_path / "counter.v"
    dut.write_text(bad)
    d = diagnose(dut, ROOT / "hello" / "counter.v", ROOT / "hello" / "tb.v", "counter")
    assert d.mismatch.cycle == 0  # no earlier state: replay uses inputs, registers unknown
    assert d.suspects[0].line == 3
    assert "replay" in d.suspects[0].reason


@pytest.mark.skipif(shutil.which("iverilog") is None, reason="iverilog not installed")
def test_replay_walks_upstream_when_the_output_logic_is_right(tmp_path):
    from wavewhy.pipeline import diagnose

    # Inverted reset in an FSM: everything is x from cycle 0. `z = (state == S4)` is
    # right on the golden state, so replay follows the diverging input (state) upstream
    # and finds the reset condition blocking `state <= S0`.
    design = ROOT / "eval" / "designs" / "seq_det"
    ref = design / "ref.v"
    dut = tmp_path / "dut.v"
    dut.write_text(ref.read_text().replace("if (rst)", "if (!(rst))"))
    d = diagnose(dut, ref, design / "tb.v", "seq_det")
    assert d.suspects[0].line == 21, [(s.line, s.reason) for s in d.suspects[:3]]
    assert "blocks the branch" in d.suspects[0].reason


@pytest.mark.skipif(shutil.which("iverilog") is None, reason="iverilog not installed")
def test_holding_is_not_blamed_on_blocked_branches(tmp_path):
    from wavewhy.pipeline import diagnose

    # traffic: when the failure shows on `light`, the reference's light simply HOLDS (no
    # assignment runs). The YELLOW branch would also give the expected value, but
    # nothing "blocks" it: holding is what the design does. Replay must not blame the
    # conditions on that branch, and must walk on to the real bug in `timer`.
    design = ROOT / "eval" / "designs" / "traffic"
    ref = design / "ref.v"
    lines = ref.read_text().splitlines(keepends=True)
    assert lines[21].strip() == "timer <= 4'd0;"
    lines[21] = lines[21].replace("4'd0", "4'd1")
    dut = tmp_path / "dut.v"
    dut.write_text("".join(lines))
    d = diagnose(dut, ref, design / "tb.v", "traffic")
    assert not any("blocks the branch that gives light" in s.reason for s in d.suspects)
    assert 22 in [s.line for s in d.suspects[:3]]
