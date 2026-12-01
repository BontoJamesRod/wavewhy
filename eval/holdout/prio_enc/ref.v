module prio_enc(input clk, input rst, input [7:0] req, output reg [2:0] idx,
                output reg valid);
  reg [2:0] n_idx;
  always @(*) begin
    if (req[7]) n_idx = 3'd7;
    else if (req[6]) n_idx = 3'd6;
    else if (req[5]) n_idx = 3'd5;
    else if (req[4]) n_idx = 3'd4;
    else if (req[3]) n_idx = 3'd3;
    else if (req[2]) n_idx = 3'd2;
    else if (req[1]) n_idx = 3'd1;
    else n_idx = 3'd0;
  end
  always @(posedge clk) begin
    if (rst) begin
      idx <= 3'd0;
      valid <= 1'b0;
    end else begin
      idx <= n_idx;
      valid <= (req != 8'd0);
    end
  end
endmodule
