# Bug: fsm_wrong_transition

- **File/line:** dut.v:20 (`if (push) state <= LOCKED;` became `... <= UNLOCKED;`)
- **Mutation type:** M7, wrong FSM transition
- **First failing cycle:** cycle 7 (80 ns), the cycle after someone walks through
- **Signal / expected / actual:** `state` / `LOCKED (0)` / `UNLOCKED (1)`
- **How it was found:** WaveWhy ranked dut.v:20 first. Replay: run on the reference's state,
  this line itself produces `UNLOCKED` where `LOCKED` is expected, so its right-hand side is wrong.
- **Hardware concept:** an FSM is a set of states plus a next-state rule for each input.
  This bug is in the next-state rule for (UNLOCKED, push), so the turnstile stays open after
  a person passes: everyone after them gets in free and the alarm never fires.

## LLM explanation (qwen2.5-coder:7b): right line, wrong fix
Named dut.v:20 correctly, but suggested deleting the line. Then a push would leave the
turnstile UNLOCKED forever, which is the same bug. The correct fix is `state <= LOCKED`.
