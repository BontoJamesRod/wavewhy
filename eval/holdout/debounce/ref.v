module debounce(input clk, input rst, input btn, output reg out);
  reg [2:0] cnt;
  reg last;
  always @(posedge clk) begin
    if (rst) begin
      cnt <= 3'd0;
      last <= 1'b0;
      out <= 1'b0;
    end else begin
      last <= btn;
      if (btn != last) begin
        cnt <= 3'd0;
      end else if (cnt == 3'd4) begin
        out <= last;
      end else begin
        cnt <= cnt + 3'd1;
      end
    end
  end
endmodule
