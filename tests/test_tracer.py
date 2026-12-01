"""Tests for wavewhy.tracer (stage 4: driver map + cone of influence)."""

from pathlib import Path

from wavewhy.tracer import build_driver_map, find_suspects

FIX = Path(__file__).resolve().parent / "fixtures" / "tracer_mix.v"


def test_driver_map_records_reads_and_conditions():
    d = build_driver_map(FIX)
    assert sorted(drv.line for drv in d["q"] if not drv.implicit) == [9, 12, 13]

    case_item = next(drv for drv in d["q"] if drv.line == 12 and not drv.implicit)
    assert case_item.reads == {"t"}
    assert case_item.conds == {"rst", "en", "sel"}  # nested if / else-if / case

    assert d["t"][0].reads == {"a", "u"}


def test_net_declaration_initializer_is_a_driver_but_reg_init_is_not():
    d = build_driver_map(FIX)
    assert d["u"][0].line == 4 and d["u"][0].reads == {"a", "b"}
    assert [drv.line for drv in d["r"]] == [17]  # only the {r} <= a; line


def test_indexed_lhs_reads_its_index():
    mem = build_driver_map(FIX)["mem"][0]
    assert mem.reads == {"b", "addr"}


def test_cone_depth_and_ranking():
    s = find_suspects(FIX, "w")
    by_line = {x.line: x for x in s}
    assert by_line[7].depth == 0  # assign w = t
    assert by_line[6].depth == 1  # assign t = a & u
    assert by_line[4].depth == 2  # wire u = a | b
    assert [x.line for x in s] == [7, 6, 4]  # closest first


def test_internal_divergence_bonus_moves_line_up():
    s = find_suspects(FIX, "q", internal_divergence="t")
    assert s[0].line == 6  # drives t, beats the direct drivers of q
    assert "earliest diverging" in s[0].reason


def test_max_depth_limits_the_cone():
    assert {x.line for x in find_suspects(FIX, "w", max_depth=1)} == {7, 6}


def test_undriven_signal_falls_back():
    s = find_suspects(FIX, "nosuch")
    assert s == []


def test_output_ports_ansi_and_non_ansi(tmp_path):
    from wavewhy.tracer import output_ports

    assert output_ports(FIX, "mix") == ["q", "w", "mem"]
    old = tmp_path / "old.v"
    old.write_text(
        "module old(clk, q, w);\n  input clk;\n  output reg [3:0] q;\n  output w;\nendmodule\n"
        "module m(input clk, output logic [1:0] a, b, inout z);\nendmodule\n"
    )
    assert output_ports(old, "old") == ["q", "w"]
    assert output_ports(old, "m") == ["a", "b"]  # b inherits 'output'
    assert output_ports(old, "nosuch") == []


def test_port_connections_link_parent_and_child(tmp_path):
    # Named and positional connections both become wires: inputs drive the child's port,
    # outputs drive the parent's net. Modules defined elsewhere are skipped.
    v = tmp_path / "h.v"
    v.write_text(
        "module inc(input [3:0] a, output [3:0] y);\n"
        "  assign y = a + 4'd1;\n"
        "endmodule\n"
        "module top(input clk, output reg [3:0] q, output [3:0] m);\n"
        "  wire [3:0] n;\n"
        "  inc u0(.a(q), .y(n));\n"
        "  inc u1(q, m);\n"
        "  ext u2(.p(q), .r(n));\n"
        "  always @(posedge clk) q <= n;\n"
        "endmodule\n"
    )
    d = build_driver_map(v)
    assert [(x.line, x.reads) for x in d["n"]] == [(6, {"y"})]  # ext's .r(n) is not followed
    assert [(x.line, x.reads) for x in d["m"]] == [(7, {"y"})]
    assert sorted((x.line, tuple(x.reads)) for x in d["a"]) == [(6, ("q",)), (7, ("q",))]
    lines = [s.line for s in find_suspects(v, "q")]
    assert 2 in lines and 6 in lines  # the cone reaches inside the submodule


def test_empty_branches_and_missing_else_are_hold_paths(tmp_path):
    v = tmp_path / "hold.v"
    v.write_text(
        "module h(input clk, input en, input [1:0] s, output reg [3:0] q, output reg [3:0] r);\n"
        "  always @(posedge clk) begin\n"
        "    if (en) q <= q + 4'd1;\n"  # no else: q holds when !en
        "  end\n"
        "  always @(*) begin\n"
        "    case (s)\n"
        "      2'd0: r = 4'd1;\n"
        "      default: ;\n"  # empty branch in combinational logic: latch
        "    endcase\n"
        "  end\n"
        "endmodule\n"
    )
    d = build_driver_map(v)
    imp = [x for x in d["q"] if x.implicit]
    assert len(imp) == 1 and imp[0].hold and imp[0].line == 3
    assert imp[0].guards[-1].polarity is False  # the hold path is the `en` false side
    assert 3 in {s.line for s in find_suspects(v, "q")}  # via the condition, not as a hold

    empty = [x for x in d["r"] if x.hold and not x.implicit]
    assert [x.line for x in empty] == [8]
    s = next(x for x in find_suspects(v, "r") if x.line == 8)
    assert "not assigned on this path" in s.reason and "latch" in s.reason


def test_module_name_ignores_comments_before_module():
    # pyslang keeps leading comments in the module's text; the name regex used to see
    # "// Header..." instead of "module", so output_ports() returned [] and the diff
    # compared every signal. Found by the `wavewhy demo` design.
    from wavewhy.detect import find_top
    from wavewhy.tracer import output_ports

    f = FIX.parent / "leading_comment.v"
    assert output_ports(f, "commented") == ["q"]
    assert find_top(f) == "commented"
