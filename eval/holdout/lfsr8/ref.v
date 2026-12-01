module lfsr8(input clk, input rst, input en, output reg [7:0] q);
  wire fb = q[7] ^ q[5] ^ q[4] ^ q[3];
  always @(posedge clk) begin
    if (rst)
      q <= 8'd1;
    else if (en)
      q <= {q[6:0], fb};
  end
endmodule
