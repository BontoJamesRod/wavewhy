---
name: debug-verilog-with-wavewhy
description: Use when the owner has a Verilog design that fails simulation, or asks why their design behaves differently from a reference or what a waveform means - run WaveWhy itself first, then teach from its evidence instead of handing over a fix
---

# Debugging a Verilog Design with WaveWhy

Superpowers' systematic-debugging, applied to hardware, with WaveWhy as the Phase 1
evidence-gathering tool. The owner is a computer engineering student: the goal is that
they find the bug, with you pointing at evidence.

## The Iron Law

```
NO PROPOSED FIX BEFORE THE FIRST FAILING CYCLE IS KNOWN
```

"The counter looks wrong" is a symptom. "At cycle 12 `count` is 4 but the reference has 5,
and line 23 runs on the reference's values and still gives 4" is a root cause.

## Phase 1: Evidence (run the tool)

```bash
uv run wavewhy diagnose --dut <their.v> --ref <reference.v> --tb <tb.v> --waves waves
```

- `--top`/`--clock`/`--edge` are auto-detected; check the `note:` lines say what you expect.
- No reference? WaveWhy needs one. Ask for it, or help them write the expected behaviour
  as a testbench with `$display` checks instead. Do not invent a reference silently.
- "Outputs match for every cycle" means the testbench does not exercise the bug: the
  next step is a better testbench, not a code change.
- Compile errors are syntax, not logic: read Icarus's message with them line by line.

## Phase 2: Read the evidence together

1. **Mismatch table**: which output, which cycle, expected vs actual.
2. **Leading up to it**: which internal signal went wrong *first*. Divergence earlier than
   the output means the bug is upstream.
3. **Suspects**: the plain-English bullets say *why* each line is suspected. Replay
   ("fed the correct design's values ... this line gives X") is the strongest evidence.
4. **GTKWave**: run the printed `gtkwave ...` commands; the marker sits on the failing
   cycle. Have them look at the clock edge before the marker: values sampled there are what
   the flip-flops captured.

## Phase 3: Teach, don't fix

- Explain the concept behind the top suspect (non-blocking vs blocking, inferred latch,
  active-low reset, off-by-one terminal count, FSM next-state vs current state).
- Ask what they think the line should be. Confirm or correct with the waveform.
- In `examples/`, never edit their files (CLAUDE.md). Elsewhere, edit only when they ask.
- After their fix, re-run the same `wavewhy diagnose` command: verification means
  "Outputs match the reference for every cycle", not "looks right".

## If WaveWhy gets it wrong

The true line is not in the top 3, or the reason is misleading: that is a WaveWhy bug and
a useful one. Save the design as a new owner example (they write it) or reproduce it with
a fixture, then use the `ranking-change` skill.
