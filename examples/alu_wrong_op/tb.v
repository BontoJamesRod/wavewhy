`timescale 1ns/1ps
module tb;
  reg clk = 0;
  reg [1:0] op = 0;
  reg [3:0] a = 0, b = 0;
  wire [3:0] y;
  wire carry;
  alu4 dut(.clk(clk), .op(op), .a(a), .b(b), .y(y), .carry(carry));
  always #5 clk = ~clk;
  integer i, seed;
  initial begin
    $dumpfile("wave.vcd"); $dumpvars(0, tb);
    seed = 7;
    for (i = 0; i < 24; i = i + 1) begin
      @(negedge clk) #1;
      op = i % 4;
      a = $random(seed);
      b = $random(seed);
    end
    repeat (2) @(negedge clk);
    $finish;
  end
endmodule
