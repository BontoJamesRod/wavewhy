module updown(input clk, input rst, input load, input up, input en, input [3:0] din,
              output reg [3:0] cnt, output at_max, output at_min);
  assign at_max = (cnt == 4'd15);
  assign at_min = (cnt == 4'd0);
  always @(posedge clk) begin
    if (rst) begin
      cnt <= 4'd0;
    end else if (load) begin
      cnt <= din;
    end else if (en) begin
      if (up) begin
        if (!at_max)
          cnt <= cnt + 4'd1;
      end else begin
        if (!at_min)
          cnt <= cnt - 4'd1;
      end
    end
  end
endmodule
