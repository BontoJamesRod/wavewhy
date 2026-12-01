module seq_det(input clk, input rst, input x, output z);
  localparam S0 = 3'd0;
  localparam S1 = 3'd1;
  localparam S2 = 3'd2;
  localparam S3 = 3'd3;
  localparam S4 = 3'd4;
  reg [2:0] state;
  reg [2:0] next;
  assign z = (state == S4);
  always @(*) begin
    case (state)
      S0: next = x ? S1 : S0;
      S1: next = x ? S1 : S2;
      S2: next = x ? S3 : S0;
      S3: next = x ? S4 : S2;
      S4: next = x ? S1 : S2;
      default: next = S0;
    endcase
  end
  always @(posedge clk) begin
    if (rst)
      state <= S0;
    else
      state <= next;
  end
endmodule
