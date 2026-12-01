module tb;
  reg clk = 0, rst = 1, clr = 0, valid = 0;
  reg [3:0] din = 0;
  wire [7:0] sum;
  wire sat;
  accum dut(.clk(clk), .rst(rst), .clr(clr), .valid(valid), .din(din), .sum(sum), .sat(sat));
  always #5 clk = ~clk;
  integer i, seed;
  initial begin
    seed = 7;
    $dumpfile("wave.vcd"); $dumpvars(0, tb);
    @(negedge clk); @(negedge clk); rst = 0;
    for (i = 0; i < 300; i = i + 1) begin
      @(negedge clk);
      valid = ($random(seed) % 4) != 0;
      din = $random(seed);
      clr = ($random(seed) % 90) == 0;
    end
    $finish;
  end
endmodule
