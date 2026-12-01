module mix(input clk, input rst, input en, input [1:0] sel, input a, b,
           input [1:0] addr, output reg q, output w, output reg [3:0] mem);
  wire t;
  wire u = a | b;
  reg r = 1'b0;
  assign t = a & u;
  assign w = t;
  always @(posedge clk) begin
    if (rst) q <= 1'b0;
    else if (en) begin
      case (sel)
        2'd1: q <= t;
        default: q <= ~q;
      endcase
    end
    mem[addr] <= b;
    {r} <= a;
  end
endmodule
