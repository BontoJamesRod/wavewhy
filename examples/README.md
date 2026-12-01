# Examples

Five small buggy designs, one bug each, following `_template/`. They were written with an AI
assistant (Claude) at the owner's request, not by hand. Each folder has `ref.v` (correct),
`dut.v` (one changed line), `tb.v` and `BUG.md` (the bug, the hardware concept, and how
WaveWhy and the LLM did).

| Example | Bug type | WaveWhy rank of the true line | 7B LLM names the line | LLM fix correct |
|---|---|---|---|---|
| `counter_reset_polarity` | M4 reset polarity | **1** | ✓ | ✗ |
| `counter_off_by_one` | M2 off-by-one | **1** | ✓ | half |
| `shiftreg_blocking` | M5 `=` vs `<=` | **1** | ✗ (names the next line) | ✓ |
| `fsm_wrong_transition` | M7 FSM transition | **1** | ✓ | ✗ |
| `alu_wrong_op` | M1 operator swap | **1** | ✓ | ✓ |

These are a sanity check, not a benchmark (the benchmark is in `eval/`). Same lesson as the
benchmark: the deterministic ranking finds the line, and the LLM's *explanations* need a
critical reader. `tests/test_examples.py` keeps the "rank 1" column true.

```bash
uv run wavewhy diagnose --dut examples/alu_wrong_op/dut.v --ref examples/alu_wrong_op/ref.v \
  --tb examples/alu_wrong_op/tb.v --waves waves
```
