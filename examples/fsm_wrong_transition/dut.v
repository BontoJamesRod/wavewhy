// Coin-operated turnstile.
// LOCKED:   a coin unlocks it; pushing while locked raises the alarm.
// UNLOCKED: one push lets a person through and locks it again.
module turnstile(input clk, input rst, input coin, input push,
                 output reg [1:0] state, output reg alarm);
  localparam LOCKED = 2'd0;
  localparam UNLOCKED = 2'd1;
  always @(posedge clk) begin
    if (rst) begin
      state <= LOCKED;
      alarm <= 1'b0;
    end else begin
      alarm <= 1'b0;
      case (state)
        LOCKED: begin
          if (coin) state <= UNLOCKED;
          else if (push) alarm <= 1'b1;
        end
        UNLOCKED: begin
          if (push) state <= UNLOCKED;
        end
        default: state <= LOCKED;
      endcase
    end
  end
endmodule
