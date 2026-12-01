module inc(input [3:0] a, output [3:0] y);
  assign y = a + 4'd1;
endmodule
module top(input clk, input rst, output reg [3:0] q);
  wire [3:0] n;
  inc u0(.a(q), .y(n));
  always @(posedge clk) begin
    if (rst) q <= 4'd0;
    else q <= n;
  end
endmodule
