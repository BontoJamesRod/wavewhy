// WaveWhy demo testbench. It has no $dumpfile/$dumpvars on purpose: WaveWhy adds
// the waveform dump itself.
`timescale 1ns/1ps
module tb;
  reg clk = 0, rst = 1, start = 0;
  wire [1:0] state;
  wire heater;
  kettle dut(.clk(clk), .rst(rst), .start(start), .state(state), .heater(heater));
  always #5 clk = ~clk;
  initial begin
    repeat (2) @(negedge clk);
    #1 rst = 0;
    @(negedge clk) #1 start = 1;
    repeat (9) @(negedge clk);
    #1 start = 0;
    repeat (3) @(negedge clk);
    #1 start = 1;
    repeat (12) @(negedge clk);
    $finish;
  end
endmodule
