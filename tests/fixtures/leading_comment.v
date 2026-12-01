// Header comment, as most real files have.
/* and a block comment */
module commented(input clk, input d, output reg q);
  always @(posedge clk) q <= d;
endmodule
