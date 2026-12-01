// 4-bit up counter with an active-high synchronous reset and an enable.
module counter(input clk, input reset, input en, output reg [3:0] count);
  always @(posedge clk) begin
    if (!reset)
      count <= 4'd0;
    else if (en)
      count <= count + 4'd1;
  end
endmodule
