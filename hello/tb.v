module tb;
  reg clk = 0, reset = 1;
  wire [3:0] count;
  counter dut(.clk(clk), .reset(reset), .count(count));
  always #5 clk = ~clk;
  initial begin
    $dumpfile("wave.vcd"); $dumpvars(0, tb);
    #12 reset = 0;
    #200 $finish;
  end
endmodule
