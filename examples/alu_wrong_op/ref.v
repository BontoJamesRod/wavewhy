// 4-bit ALU with a registered result.
// op: 0 = add, 1 = subtract, 2 = AND, 3 = OR. `carry` is the 5th bit of add/subtract.
module alu4(input clk, input [1:0] op, input [3:0] a, input [3:0] b,
            output reg [3:0] y, output reg carry);
  reg [4:0] r;
  always @(*) begin
    case (op)
      2'd0: r = a + b;
      2'd1: r = a - b;
      2'd2: r = {1'b0, a & b};
      default: r = {1'b0, a | b};
    endcase
  end
  always @(posedge clk) begin
    y <= r[3:0];
    carry <= r[4];
  end
endmodule
