module traffic(input clk, input rst, input car, output reg [1:0] light);
  localparam GREEN = 2'd0;
  localparam YELLOW = 2'd1;
  localparam RED = 2'd2;
  reg [3:0] timer;
  always @(posedge clk) begin
    if (rst) begin
      light <= RED;
      timer <= 4'd0;
    end else begin
      case (light)
        RED: begin
          if (timer == 4'd7) begin
            light <= GREEN;
            timer <= 4'd0;
          end else
            timer <= timer + 4'd1;
        end
        GREEN: begin
          if (car && timer >= 4'd3) begin
            light <= YELLOW;
            timer <= 4'd0;
          end else if (timer != 4'd15)
            timer <= timer + 4'd1;
        end
        YELLOW: begin
          if (timer == 4'd1) begin
            light <= RED;
            timer <= 4'd0;
          end else
            timer <= timer + 4'd1;
        end
        default: light <= RED;
      endcase
    end
  end
endmodule
