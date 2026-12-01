`timescale 1ns/1ps
module tb;
  reg clk = 0, reset = 1, en = 0;
  wire [3:0] count;
  counter dut(.clk(clk), .reset(reset), .en(en), .count(count));
  always #5 clk = ~clk;
  initial begin
    $dumpfile("wave.vcd"); $dumpvars(0, tb);
    repeat (2) @(negedge clk);
    #1 reset = 0; en = 1;
    repeat (6) @(negedge clk);
    #1 en = 0;
    repeat (2) @(negedge clk);
    #1 en = 1;
    repeat (8) @(negedge clk);
    $finish;
  end
endmodule
