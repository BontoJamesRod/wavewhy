module tb;
  reg clk = 0, rst = 1;
  reg [7:0] d = 0;
  wire [7:0] q;
  pipe3 dut(.clk(clk), .rst(rst), .d(d), .q(q));
  always #5 clk = ~clk;
  integer i, seed;
  initial begin
    seed = 3;
    $dumpfile("wave.vcd"); $dumpvars(0, tb);
    @(negedge clk); @(negedge clk); rst = 0;
    for (i = 0; i < 200; i = i + 1) begin
      @(negedge clk);
      d = $random(seed);
      rst = ($random(seed) % 60) == 0;
    end
    $finish;
  end
endmodule
