# Evaluation Plan: How We Prove WaveWhy Works

A debugging tool is only convincing if you can **measure** it. The trick is to create bugs where we **already know the answer**.

## 1. Bug injection (mutation testing)
Take a **correct** design (from VerilogEval/RTLLM references or your own), inject **one** known bug, and record the exact file and line. That line is the ground truth.

### Mutation types
| ID | Mutation | Example | Hardware concept tested |
|---|---|---|---|
| M1 | Operator swap | `a + b` → `a - b`, `&` → `\|` | Datapath logic |
| M2 | Off-by-one constant | `count == 9` → `count == 8` | Boundary conditions |
| M3 | Inverted condition | `if (en)` → `if (!en)` | Control logic |
| M4 | Reset polarity | `if (reset)` → `if (!reset)` | Reset behavior |
| M5 | Blocking ↔ non-blocking | `<=` → `=` in sequential `always` | Sequential semantics |
| M6 | Wrong bit index/slice | `data[3]` → `data[2]` | Bit-level wiring |
| M7 | Wrong FSM transition | `next = S2` → `next = S1` | State machines |
| M8 | Missing `default`/`else` | delete the branch | Latches, incomplete logic |
| M9 | Swapped signal | `a` → `b` (same width) | Connectivity |

### Rules
- **Discard equivalent mutants:** if the mutant's outputs match the reference for the whole testbench, the testbench can't see the bug. Drop it and log the count.
- **Discard non-compiling mutants:** those are syntax problems, which are out of scope.
- **Aim for:** 150+ valid mutants spread across mutation types and design types (combinational, counters, FSMs, datapaths).
- Fix a random seed so the benchmark is reproducible.

## 2. What we measure
| Metric | Definition |
|---|---|
| **Detection rate** | % of mutants where a mismatch was found (should be 100%; anything else is a tool bug) |
| **Tracer recall** | % where the true bug line is anywhere in the cone of influence |
| **Top-1 / Top-3 accuracy (no LLM)** | True line ranked #1 / in the top 3 by heuristics alone |
| **Top-1 / Top-3 accuracy (with LLM)** | True line chosen by the LLM as `ROOT_CAUSE_LINE` / in its top 3 |
| **Explanation quality** | Manual rubric on a random 50-sample subset (below) |
| **Fix success (stretch)** | Apply the suggested fix, re-simulate, and check whether it matches the reference |
| **Cost/latency** | Seconds and tokens per diagnosis |

### Explanation rubric (0–2 each, max 6)
- **Correct cause:** identifies the real bug (0 wrong / 1 partially / 2 exactly)
- **Grounded:** references actual cycles and values from the evidence (0 / 1 / 2)
- **Educational:** explains the underlying hardware concept clearly (0 / 1 / 2)

## 3. Baselines (what we compare against)
1. **Naive LLM:** give the LLM the DUT code plus "This design fails its testbench. Find the bug." No waveform evidence.
2. **Naive LLM + reference:** also give it the reference code. This is an *upper-bound-ish* baseline, since real users often don't have the reference code, only its outputs.
3. **WaveWhy `--no-llm`:** heuristics only.
4. **WaveWhy full:** evidence packet + LLM.

**The research claim we want:** *structured waveform evidence makes LLMs significantly better at localizing logic bugs than code-only prompting, especially for small, local models.*

## 4. Experiments (Week 6–7)
- **E1:** Full vs. baselines, across 2–3 models (one small local model, one cloud model).
- **E2:** Accuracy by mutation type. Which bugs are hardest? (Expect M5 and M7 to be hard.)
- **E3:** Ablation: remove one piece of evidence at a time (waveform window, suspect list, internal divergence) to see what matters most.
- **E4:** Window size. Does ±4 vs ±8 vs ±16 cycles help or just add noise?

## 5. Results format
`eval/results/<date>_<model>.json` plus a summary table in the README:

| Method | Model | Top-1 | Top-3 | Explanation (avg /6) | s/diagnosis |
|---|---|---|---|---|---|
| Naive LLM | local-7B | | | | |
| WaveWhy full | local-7B | | | | |
| Naive LLM | cloud | | | | |
| WaveWhy full | cloud | | | | |
