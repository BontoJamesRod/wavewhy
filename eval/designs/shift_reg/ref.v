module shift_reg(input clk, input rst, input load, input shift, input sin,
                 input [7:0] din, output reg [7:0] q, output sout);
  assign sout = q[7];
  always @(posedge clk) begin
    if (rst)
      q <= 8'd0;
    else if (load)
      q <= din;
    else if (shift)
      q <= {q[6:0], sin};
  end
endmodule
