module tb;
  reg clk = 0, rst = 1, en = 0;
  wire [3:0] count;
  wire wrap;
  counter_mod10 dut(.clk(clk), .rst(rst), .en(en), .count(count), .wrap(wrap));
  always #5 clk = ~clk;
  integer i, seed;
  initial begin
    seed = 1;
    $dumpfile("wave.vcd"); $dumpvars(0, tb);
    @(negedge clk); @(negedge clk); rst = 0;
    for (i = 0; i < 200; i = i + 1) begin
      @(negedge clk);
      en = ($random(seed) % 4) != 0;
      rst = ($random(seed) % 50) == 0;
    end
    $finish;
  end
endmodule
