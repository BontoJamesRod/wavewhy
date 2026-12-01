module tb;
  reg clk = 0, rst = 1, en = 0;
  wire [7:0] q;
  lfsr8 dut(.clk(clk), .rst(rst), .en(en), .q(q));
  always #5 clk = ~clk;
  integer i, seed;
  initial begin
    seed = 13;
    $dumpfile("wave.vcd"); $dumpvars(0, tb);
    @(negedge clk); @(negedge clk); rst = 0;
    for (i = 0; i < 200; i = i + 1) begin
      @(negedge clk);
      en = ($random(seed) % 6) != 0;
      rst = ($random(seed) % 90) == 0;
    end
    $finish;
  end
endmodule
