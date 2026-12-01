# Bug: shiftreg_blocking

- **File/line:** dut.v:9 (`s0 <= din;` became `s0 = din;`)
- **Mutation type:** M5, blocking vs non-blocking
- **First failing cycle:** cycle 3 (40 ns)
- **Signal / expected / actual:** `q` / `1` / `3` (`q` is `{s3, s2, s1, s0}`; `s1` already
  holds the new bit). Earliest internal divergence: `s1` at cycle 3.
- **How it was found:** WaveWhy ranked dut.v:9 first with a lint note: `s0` is assigned
  with both `=` and `<=` in clocked logic, and line 10 then reads the NEW value.
- **Hardware concept:** blocking (`=`) updates a variable immediately, so the next statement
  in the same `always` block already sees the new value. Non-blocking (`<=`) schedules every
  update for the end of the time step, so all flip-flops capture their inputs from *before*
  the clock edge. Here `s1 <= s0` sees the new `din`, and stage 0 is skipped. Rule of thumb:
  use `<=` in clocked `always` blocks.

## LLM explanation (qwen2.5-coder:7b): right concept and fix, wrong line
Explained the race correctly and suggested the right fix (make `s0` non-blocking), but named
dut.v:10 (`s1 <= s0;`, where the symptom shows) instead of dut.v:9 (the cause).
