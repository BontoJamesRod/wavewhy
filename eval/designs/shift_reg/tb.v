module tb;
  reg clk = 0, rst = 1, load = 0, shift = 0, sin = 0;
  reg [7:0] din = 0;
  wire [7:0] q;
  wire sout;
  shift_reg dut(.clk(clk), .rst(rst), .load(load), .shift(shift), .sin(sin),
                .din(din), .q(q), .sout(sout));
  always #5 clk = ~clk;
  integer i, seed;
  initial begin
    seed = 2;
    $dumpfile("wave.vcd"); $dumpvars(0, tb);
    @(negedge clk); @(negedge clk); rst = 0;
    for (i = 0; i < 200; i = i + 1) begin
      @(negedge clk);
      load = ($random(seed) % 8) == 0;
      shift = $random(seed);
      sin = $random(seed);
      din = $random(seed);
      rst = ($random(seed) % 60) == 0;
    end
    $finish;
  end
endmodule
