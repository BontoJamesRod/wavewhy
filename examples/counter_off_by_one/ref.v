// Mod-6 counter (0..5), like the tens digit of a seconds display.
// `wrap` pulses for one cycle when the count rolls over from 5 to 0.
module counter_mod6(input clk, input rst, output reg [3:0] count, output reg wrap);
  always @(posedge clk) begin
    if (rst) begin
      count <= 4'd0;
      wrap <= 1'b0;
    end else if (count == 4'd5) begin
      count <= 4'd0;
      wrap <= 1'b1;
    end else begin
      count <= count + 4'd1;
      wrap <= 1'b0;
    end
  end
endmodule
