module mac(input clk, input rst, input clr, input [3:0] a, input [3:0] b,
           output reg [9:0] acc);
  reg [7:0] prod;
  always @(posedge clk) begin
    if (rst || clr) begin
      acc <= 10'd0;
    end else begin
      prod = a * b;
      acc <= acc + {2'b00, prod};
    end
  end
endmodule
