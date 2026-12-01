module tb;
  reg clk = 0, rst = 1, sig = 0;
  wire rise, fall;
  wire [7:0] rises;
  edge_det dut(.clk(clk), .rst(rst), .sig(sig), .rise(rise), .fall(fall), .rises(rises));
  always #5 clk = ~clk;
  integer i, seed;
  initial begin
    seed = 12;
    $dumpfile("wave.vcd"); $dumpvars(0, tb);
    @(negedge clk); @(negedge clk); rst = 0;
    for (i = 0; i < 250; i = i + 1) begin
      @(negedge clk);
      if (($random(seed) % 3) == 0) sig = ~sig;
      rst = ($random(seed) % 120) == 0;
    end
    $finish;
  end
endmodule
