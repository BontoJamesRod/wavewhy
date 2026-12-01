module tb;
  reg clk = 0, rst = 1, x = 0;
  wire z;
  seq_det dut(.clk(clk), .rst(rst), .x(x), .z(z));
  always #5 clk = ~clk;
  integer i, seed;
  initial begin
    seed = 4;
    $dumpfile("wave.vcd"); $dumpvars(0, tb);
    @(negedge clk); @(negedge clk); rst = 0;
    for (i = 0; i < 300; i = i + 1) begin
      @(negedge clk);
      x = $random(seed);
      rst = ($random(seed) % 80) == 0;
    end
    $finish;
  end
endmodule
