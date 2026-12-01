module tb;
  reg clk = 0, rst = 1, clr = 0;
  reg [3:0] a = 0, b = 0;
  wire [9:0] acc;
  mac dut(.clk(clk), .rst(rst), .clr(clr), .a(a), .b(b), .acc(acc));
  always #5 clk = ~clk;
  integer i, seed;
  initial begin
    seed = 16;
    $dumpfile("wave.vcd"); $dumpvars(0, tb);
    @(negedge clk); @(negedge clk); rst = 0;
    for (i = 0; i < 200; i = i + 1) begin
      @(negedge clk);
      a = $random(seed);
      b = $random(seed);
      clr = ($random(seed) % 15) == 0;
    end
    $finish;
  end
endmodule
