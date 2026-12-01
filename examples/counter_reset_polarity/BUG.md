# Bug: counter_reset_polarity

- **File/line:** dut.v:4 (`if (reset)` became `if (!reset)`)
- **Mutation type:** M4, reset polarity
- **First failing cycle:** cycle 0 (10 ns)
- **Signal / expected / actual:** `count` / `0` / `x`
- **How it was found:** `wavewhy diagnose` ranked dut.v:4 first. Replay showed that, on the
  reference's values (reset = 1), this `if` blocks the only branch that gives `count = 0`.
- **Hardware concept:** reset polarity. An active-high reset acts when the signal is 1. Inverting
  the test means the counter is never cleared while reset is held, so it starts as `x`
  (unknown), and `x + 1` stays `x` forever. An `x` right after reset almost always points at
  the reset logic.

## LLM explanation (qwen2.5-coder:7b): right line, wrong fix
Named dut.v:4 and correctly said the branch that sets `count = 0` never runs. But the
suggested fix, "ensure that reset is 0 in the first cycle", would change the testbench
instead of the design. The correct fix is `if (reset)`.
