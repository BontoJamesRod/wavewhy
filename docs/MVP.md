# MVP Plan: WaveWhy v0.1

## The MVP in one line
`wavewhy diagnose` takes a buggy design, a reference, and a testbench, and prints **the first failing cycle, the top suspect lines, and an LLM explanation**, then is measured on 100+ injected bugs.

## In scope
- ✅ Verilog-2005 plus common SystemVerilog-lite (`logic`, `always_ff`, `always_comb`)
- ✅ Single clock, sequential designs (plus simple combinational ones if time allows)
- ✅ Golden reference mode (DUT vs. reference, same testbench)
- ✅ Icarus Verilog + VCD
- ✅ Tracer for `assign`, `always`, `if`/`else`, `case`
- ✅ Ollama (local) + one cloud provider
- ✅ Pretty terminal + JSON output
- ✅ Bug-injection evaluation with a baseline comparison

## Out of scope (written down so you don't drift)
- ❌ Auto-applying fixes
- ❌ Multiple clocks or clock domain crossing
- ❌ Self-checking testbenches with no reference
- ❌ GUI, VS Code extension, web app
- ❌ Verilator, FST, cocotb
- ❌ Fine-tuning models

## Milestones (about 8 weeks at 8–10 hrs/week)

### Week 0: Setup and hand-made examples
- Install everything (SETUP.md).
- **By hand**, write 5 small designs with a correct version and a buggy version:
  1. Counter with the wrong reset polarity
  2. Counter with an off-by-one wrap value
  3. Shift register using blocking instead of non-blocking assignments
  4. FSM with a wrong state transition
  5. Mux/ALU with a wrong operator
- Debug each one **yourself in GTKWave** and write down how you found the bug in `BUG.md`.
- ✅ **Done when:** you have 5 examples, each with `dut.v`, `ref.v`, `tb.v`, and `BUG.md`. This is your ground truth, and it's how you learn what the tool should do.

### Week 1: Runner
- Compile and run DUT and reference, produce two VCDs, handle compile errors and timeouts.
- ✅ **Done when:** `pytest tests/test_runner.py` passes on all 5 examples.

### Week 2: Waveform + Diff
- Load VCDs, sample per cycle, find the first mismatch, handle X/Z.
- ✅ **Done when:** for all 5 examples, the reported failing cycle matches what you found by hand in Week 0.

### Week 3: Tracer
- pyslang driver map and cone of influence; rank suspects.
- ✅ **Done when:** the real bug line appears in the suspect list for all 5 examples.

### Week 4: Evidence + `--no-llm` report
- Evidence packet, Rich terminal output, JSON output.
- ✅ **Done when:** `wavewhy diagnose ... --llm none` gives a useful report. **This is already a working product.**

### Week 5: Explainer
- LLM provider interface, Ollama, one cloud provider, prompt template, structured output parsing.
- ✅ **Done when:** you get sensible explanations for all 5 examples, and you have read every one critically.

### Week 6: Evaluation harness
- Mutation script, run over VerilogEval reference designs, scoring, and the baseline.
- ✅ **Done when:** `python eval/run_eval.py` outputs a results table.

### Week 7: Improve and analyze
- Look at the failures. Tune the ranking heuristics and the prompt. Compare models.
- ✅ **Done when:** you've written a one-page findings summary: what works, what doesn't, and why.

### Week 8: Polish and ship
- README with a demo GIF, install instructions, results table, limitations.
- ✅ **Done when:** a classmate can install it and diagnose a bug in under 10 minutes.

## Definition of done (MVP)
- [ ] `pip install -e .` works on a clean WSL/Ubuntu machine
- [ ] All 5 hand-made examples diagnosed correctly with `--no-llm`
- [ ] Eval run on ≥ 100 mutants with a results table checked into the repo
- [ ] Top-3 localization ≥ 70% (or an honest write-up of why not)
- [ ] Beats the naive LLM baseline
- [ ] README with a demo, results, and limitations

## Demo script (for your portfolio or interviews)
1. Show a buggy counter failing. "Normally I'd spend 20 minutes in GTKWave."
2. Run `wavewhy diagnose`. It finds cycle 12 and line 23 and explains the reset polarity.
3. Show the eval table: "On 150 injected bugs, it puts the right line in the top 3 X% of the time, versus Y% for a plain LLM."
