module tb;
  reg clk = 0, rst = 1, btn = 0;
  wire out;
  debounce dut(.clk(clk), .rst(rst), .btn(btn), .out(out));
  always #5 clk = ~clk;
  integer i, seed;
  initial begin
    seed = 15;
    $dumpfile("wave.vcd"); $dumpvars(0, tb);
    @(negedge clk); @(negedge clk); rst = 0;
    for (i = 0; i < 400; i = i + 1) begin
      @(negedge clk);
      // Mostly stable button with occasional bounces.
      if (($random(seed) % 9) == 0) btn = ~btn;
      rst = ($random(seed) % 150) == 0;
    end
    $finish;
  end
endmodule
