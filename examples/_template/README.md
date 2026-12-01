# Example template

Copy this folder for each hand-made bug (Week 0):

```
examples/<bug_name>/
├── ref.v     # correct design            (you write)
├── dut.v     # same design with ONE bug   (you write)
├── tb.v      # testbench that dumps wave.vcd and instantiates module <top>
└── BUG.md    # where the bug is + how YOU found it in GTKWave
```

`ref.v` and `dut.v` must use the **same module name and ports**.

Ideas for the first 5:
1. `counter_reset_polarity`: `if (reset)` → `if (!reset)`
2. `counter_off_by_one`: wraps at 8 instead of 9
3. `shiftreg_blocking`: `<=` → `=` in a shift register
4. `fsm_wrong_transition`: a traffic light or sequence detector going to the wrong state
5. `alu_wrong_op`: `a - b` where it should be `a + b`
