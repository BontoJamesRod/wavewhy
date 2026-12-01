// No $dumpvars here: WaveWhy adds the waveform dump itself.
`timescale 1ns/1ps
module tb;
  reg clk = 0, rst = 1;
  wire [3:0] count;
  wire wrap;
  counter_mod6 dut(.clk(clk), .rst(rst), .count(count), .wrap(wrap));
  always #5 clk = ~clk;
  initial begin
    repeat (2) @(negedge clk);
    #1 rst = 0;
    repeat (20) @(negedge clk);
    $finish;
  end
endmodule
