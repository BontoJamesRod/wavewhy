# Bug: alu_wrong_op

- **File/line:** dut.v:9 (`2'd1: r = a - b;` became `2'd1: r = a + b;`)
- **Mutation type:** M1, operator swap
- **First failing cycle:** cycle 2 (30 ns), the first subtract
- **Signal / expected / actual:** `y` / `14` / `6`. Earliest internal divergence: `r` at cycle 2.
- **How it was found:** WaveWhy ranked dut.v:9 first. Replay: on the reference's inputs,
  this line computes `r = 0x16` where `0x1e` is expected. `r` (combinational) diverges in
  the same cycle as `y` (registered), which points into the `always @(*)` block.
- **Hardware concept:** a registered ALU computes `r` combinationally and captures it in
  `y` on the clock edge. `carry` is bit 4 of the 5-bit result: a carry for add, a borrow
  for subtract.

## LLM explanation (qwen2.5-coder:7b): right line and fix, made-up numbers
Named dut.v:9 and the correct fix (`a - b`), but its worked example ("`a` is 1111 and `b`
is 1") doesn't match its own claimed result (1111 + 1 is 10000, not 10110). The explanation
is right overall, but its arithmetic shouldn't be trusted.
