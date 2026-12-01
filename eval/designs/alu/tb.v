module tb;
  reg clk = 0, rst = 1;
  reg [1:0] op = 0;
  reg [7:0] a = 0, b = 0;
  wire [7:0] y;
  wire zero;
  alu dut(.clk(clk), .rst(rst), .op(op), .a(a), .b(b), .y(y), .zero(zero));
  always #5 clk = ~clk;
  integer i, seed;
  initial begin
    seed = 5;
    $dumpfile("wave.vcd"); $dumpvars(0, tb);
    @(negedge clk); @(negedge clk); rst = 0;
    for (i = 0; i < 200; i = i + 1) begin
      @(negedge clk);
      op = $random(seed);
      a = $random(seed);
      b = (($random(seed) % 5) == 0) ? a : $random(seed);
      rst = ($random(seed) % 60) == 0;
    end
    $finish;
  end
endmodule
