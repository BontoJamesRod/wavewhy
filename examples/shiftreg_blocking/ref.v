// 4-stage shift register: din enters stage 0 and moves one stage per clock.
// Every stage uses a non-blocking assignment (<=), so all stages update together.
module shift4(input clk, input rst, input din, output [3:0] q);
  reg s0, s1, s2, s3;
  always @(posedge clk) begin
    if (rst) begin
      s0 <= 1'b0; s1 <= 1'b0; s2 <= 1'b0; s3 <= 1'b0;
    end else begin
      s0 <= din;
      s1 <= s0;
      s2 <= s1;
      s3 <= s2;
    end
  end
  assign q = {s3, s2, s1, s0};
endmodule
