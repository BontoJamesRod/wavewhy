`timescale 1ns/1ps
module tb;
  reg clk = 0, rst = 1, coin = 0, push = 0;
  wire [1:0] state;
  wire alarm;
  turnstile dut(.clk(clk), .rst(rst), .coin(coin), .push(push), .state(state), .alarm(alarm));
  always #5 clk = ~clk;
  task step(input c, input p);
    begin @(negedge clk) #1 coin = c; push = p; end
  endtask
  initial begin
    $dumpfile("wave.vcd"); $dumpvars(0, tb);
    repeat (2) @(negedge clk);
    #1 rst = 0;
    step(0, 1);  // push while locked: alarm
    step(0, 0);
    step(1, 0);  // coin: unlock
    step(0, 0);
    step(0, 1);  // walk through: should lock again
    step(0, 0);
    step(0, 1);  // push again: locked, so alarm
    step(0, 0);
    step(1, 0);
    step(0, 1);
    step(0, 0);
    repeat (3) @(negedge clk);
    $finish;
  end
endmodule
