module accum(input clk, input rst, input clr, input valid, input [3:0] din,
             output reg [7:0] sum, output sat);
  wire [8:0] next = {1'b0, sum} + {5'd0, din};
  assign sat = (sum == 8'hFF);
  always @(posedge clk) begin
    if (rst || clr)
      sum <= 8'd0;
    else if (valid) begin
      if (next[8])
        sum <= 8'hFF;
      else
        sum <= next[7:0];
    end
  end
endmodule
