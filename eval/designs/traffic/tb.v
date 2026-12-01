module tb;
  reg clk = 0, rst = 1, car = 0;
  wire [1:0] light;
  traffic dut(.clk(clk), .rst(rst), .car(car), .light(light));
  always #5 clk = ~clk;
  integer i, seed;
  initial begin
    seed = 6;
    $dumpfile("wave.vcd"); $dumpvars(0, tb);
    @(negedge clk); @(negedge clk); rst = 0;
    for (i = 0; i < 300; i = i + 1) begin
      @(negedge clk);
      car = ($random(seed) % 3) == 0;
      rst = ($random(seed) % 120) == 0;
    end
    $finish;
  end
endmodule
