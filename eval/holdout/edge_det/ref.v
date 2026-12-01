module edge_det(input clk, input rst, input sig, output rise, output fall,
                output reg [7:0] rises);
  reg prev;
  assign rise = sig & ~prev;
  assign fall = ~sig & prev;
  always @(posedge clk) begin
    if (rst) begin
      prev <= 1'b0;
      rises <= 8'd0;
    end else begin
      prev <= sig;
      if (rise)
        rises <= rises + 8'd1;
    end
  end
endmodule
