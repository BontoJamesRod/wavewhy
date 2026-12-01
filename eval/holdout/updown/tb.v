module tb;
  reg clk = 0, rst = 1, load = 0, up = 0, en = 0;
  reg [3:0] din = 0;
  wire [3:0] cnt;
  wire at_max, at_min;
  updown dut(.clk(clk), .rst(rst), .load(load), .up(up), .en(en), .din(din),
             .cnt(cnt), .at_max(at_max), .at_min(at_min));
  always #5 clk = ~clk;
  integer i, seed;
  initial begin
    seed = 11;
    $dumpfile("wave.vcd"); $dumpvars(0, tb);
    @(negedge clk); @(negedge clk); rst = 0;
    for (i = 0; i < 300; i = i + 1) begin
      @(negedge clk);
      en = ($random(seed) % 5) != 0;
      if (($random(seed) % 12) == 0) up = ~up;
      load = ($random(seed) % 25) == 0;
      din = $random(seed);
      rst = ($random(seed) % 100) == 0;
    end
    $finish;
  end
endmodule
