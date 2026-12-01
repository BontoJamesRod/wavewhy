module tb;
  reg clk = 0, rst = 1;
  reg [7:0] req = 0;
  wire [2:0] idx;
  wire valid;
  prio_enc dut(.clk(clk), .rst(rst), .req(req), .idx(idx), .valid(valid));
  always #5 clk = ~clk;
  integer i, seed;
  initial begin
    seed = 14;
    $dumpfile("wave.vcd"); $dumpvars(0, tb);
    @(negedge clk); @(negedge clk); rst = 0;
    for (i = 0; i < 250; i = i + 1) begin
      @(negedge clk);
      // Sparse requests so lower-priority bits actually win sometimes.
      req = $random(seed) & $random(seed) & $random(seed);
      rst = ($random(seed) % 100) == 0;
    end
    $finish;
  end
endmodule
