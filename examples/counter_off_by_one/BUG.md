# Bug: counter_off_by_one

- **File/line:** dut.v:8 (`count == 4'd5` became `count == 4'd6`)
- **Mutation type:** M2, off-by-one constant
- **First failing cycle:** cycle 7 (80 ns)
- **Signal / expected / actual:** `count` / `0` / `6`, and `wrap` / `1` / `0`
- **How it was found:** WaveWhy ranked dut.v:8 first. Replay: on the reference's values
  (`count = 5`) this condition picks the `count + 1` branch (giving 6) and blocks the
  branch that gives 0. The testbench has no `$dumpvars`; WaveWhy added the dump itself.
- **Hardware concept:** terminal count. A mod-N counter that starts at 0 must wrap when it
  *reaches* N−1 (5 for mod-6). Comparing with N lets one extra value (6) through, so the
  digit shows 0-6 and `wrap` fires one cycle late.

## LLM explanation (qwen2.5-coder:7b): right line, half-right fix
Named dut.v:8 and the first half of the fix (`== 4'd5`) is correct. The second half
("update `count <= 4'd0` to `count <= 4'd6`") is wrong and would break the counter.
