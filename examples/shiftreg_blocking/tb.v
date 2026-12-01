`timescale 1ns/1ps
module tb;
  reg clk = 0, rst = 1, din = 0;
  wire [3:0] q;
  shift4 dut(.clk(clk), .rst(rst), .din(din), .q(q));
  always #5 clk = ~clk;
  integer i;
  initial begin
    $dumpfile("wave.vcd"); $dumpvars(0, tb);
    repeat (2) @(negedge clk);
    #1 rst = 0;
    for (i = 0; i < 16; i = i + 1) begin
      @(negedge clk) #1 din = (i % 3 == 0);
    end
    repeat (4) @(negedge clk);
    $finish;
  end
endmodule
