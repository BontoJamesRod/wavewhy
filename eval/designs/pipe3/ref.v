module pipe3(input clk, input rst, input [7:0] d, output reg [7:0] q);
  reg [7:0] s1;
  reg [7:0] s2;
  always @(posedge clk) begin
    if (rst) begin
      s1 <= 8'd0;
      s2 <= 8'd0;
      q <= 8'd0;
    end else begin
      s1 <= d;
      s2 <= s1;
      q <= s2;
    end
  end
endmodule
