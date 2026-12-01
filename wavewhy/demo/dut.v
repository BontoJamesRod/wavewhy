// WaveWhy demo, design under test: the same kettle controller with one bug.
// Run `wavewhy demo` to see WaveWhy find it.
// (Spoiler: compare with ref.v.)
module kettle(input clk, input rst, input start, output reg [1:0] state, output heater);
  localparam IDLE = 2'd0;
  localparam HEAT = 2'd1;
  localparam DONE = 2'd2;
  localparam HEAT_CYCLES = 4'd5;
  reg [3:0] timer;
  always @(posedge clk) begin
    if (rst) begin
      state <= IDLE;
      timer <= 4'd0;
    end else begin
      case (state)
        IDLE: if (start) begin state <= HEAT; timer <= 4'd0; end
        HEAT: begin
          if (timer == HEAT_CYCLES) state <= DONE;
          timer <= timer + 4'd1;
        end
        DONE: if (!start) state <= IDLE;
        default: state <= IDLE;
      endcase
    end
  end
  assign heater = (state == HEAT);
endmodule
