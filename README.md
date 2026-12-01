# WaveWhy

**An AI-assisted debugging helper for Verilog simulation failures.**

When a hardware design fails simulation, engineers spend hours scrolling through waveforms to find *where* and *why* it went wrong. WaveWhy does the tedious part for them:

1. Runs your design and a known-good reference through the same test.
2. Finds the **first clock cycle** where your design's outputs differ from the reference.
3. Traces backwards through your code to find the **lines that could have caused it**.
4. Uses an LLM to **explain the bug in plain English** and suggest a fix, based only on facts the tools have already confirmed.

```
$ wavewhy demo        # same as: wavewhy diagnose --dut dut.v --ref ref.v --tb tb.v

✗ Mismatch at cycle 8 (time 90 ns)
┌────────┬──────────┬──────────┐
│ signal │ expected │ actual   │
├────────┼──────────┼──────────┤
│ state  │ DONE (2) │ HEAT (1) │
│ heater │ 0        │ 1        │
└────────┴──────────┴──────────┘

Leading up to it (expected / actual per cycle)
┌────────┬──────────┬──────────┬──────────┬──────────┬─────────────────────┐
│ signal │ 4        │ 5        │ 6        │ 7        │ 8                   │
├────────┼──────────┼──────────┼──────────┼──────────┼─────────────────────┤
│ state  │ HEAT (1) │ HEAT (1) │ HEAT (1) │ HEAT (1) │ DONE (2) / HEAT (1) │
│ heater │ 1        │ 1        │ 1        │ 1        │ 0 / 1               │
│ timer  │ 1        │ 2        │ 3        │ 4        │ 5                   │
└────────┴──────────┴──────────┴──────────┴──────────┴─────────────────────┘

Suspect lines (most likely first):
  1. dut.v:18  if (timer == HEAT_CYCLES) state <= DONE;
       • Directly drives state.
       • Fed the correct design's values for cycle 8, this line gives
         state = HEAT, but DONE was expected.
       • This decision picks the branch that sets state = HEAT.
       • It also blocks the branch that would set state = DONE.
  2. dut.v:12  state <= IDLE;
       • Directly drives state.
  ...
```

## Why this project
- **Niche:** Current AI tools fix Verilog *syntax* errors well but struggle with *logic* errors found in simulation. This targets that gap.
- **Helps rather than replaces:** It assists an engineer's existing workflow (Icarus Verilog, GTKWave, testbenches) instead of trying to write the whole chip for them.
- **All software:** It runs on a laptop and needs no hardware.

## Docs
| File | What it covers |
|---|---|
| [docs/PRD.md](docs/PRD.md) | The problem, users, goals, requirements, success metrics |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | System design, components, data flow, key decisions |
| [docs/MVP.md](docs/MVP.md) | What's in the first version, week-by-week milestones |
| [docs/TECH_STACK.md](docs/TECH_STACK.md) | Languages, libraries and tools, and why each was chosen |
| [docs/SETUP.md](docs/SETUP.md) | Programs to download and how to install them |
| [docs/EVALUATION.md](docs/EVALUATION.md) | How we prove it works (bug injection + scoring) |
| [docs/CONCERNS.md](docs/CONCERNS.md) | Risks, pitfalls, and suggestions |
| [docs/ROADMAP.md](docs/ROADMAP.md) | What comes after the MVP |
| [CLAUDE.md](CLAUDE.md) | Instructions for AI coding assistants working in this repo |

## Quick start (VS Code)
1. Install the tools in `docs/SETUP.md` (WSL2, iverilog, gtkwave, uv, VS Code).
2. Unzip this folder **inside WSL** (e.g. `~/projects/wavewhy`), then:
   ```bash
   cd ~/projects/wavewhy
   code .
   ```
3. Accept the recommended extensions popup.
4. **Terminal → Run Task…**, then run these in order:
   - `Setup: install dependencies (uv sync)`
   - `Doctor: check tools` → should say ✓
   - `Smoke test: simulate hello counter`
   - `Open waveform: hello`
   - `Tests: run all` → all green
5. Bottom-right of VS Code: select the interpreter `.venv/bin/python`.

## Project status
| Stage | File | Week | Status |
|---|---|---|---|
| Runner | `wavewhy/runner.py` | 1 | ✅ temp dirs, timeouts, BOM-safe, auto `$dumpvars`, `--extra` shared files |
| Waveform sampler | `wavewhy/waveform.py` | 2 | ✅ negedge sampling, tested |
| Diff engine | `wavewhy/diff.py` | 2 | ✅ first mismatch + earliest internal divergence |
| Tracer | `wavewhy/tracer.py` | 3 | ✅ driver map + cone + condition lines + hold paths + submodule ports (same file) |
| Replay ranking | `wavewhy/replay.py` | 7 | ✅ golden-state replay re-ranks suspects using the waveforms |
| Evidence | `wavewhy/evidence.py` | 4 | ✅ |
| Report | `wavewhy/report.py` | 4 | ✅ pretty / md / json, `--out`; FSM state names, waveform lead-up table, plain-English reasons, progress spinner, `--waves` GTKWave files; `--top`/`--clock` auto-detected (`wavewhy/detect.py`) |
| LLM explainer | `wavewhy/llm/` | 5 | ✅ Ollama + Anthropic providers, parsing, suspect-only answers (Ollama scored; Anthropic untested) |
| Eval | `eval/` | 6 | ✅ mutation benchmark, tuning + held-out suites, scoring, naive-LLM baseline |
| Demo | `wavewhy demo` | – | ✅ built-in kettle FSM with an off-by-one; ranked #1 |
| Dev workflow | `.claude/skills/`, `.github/workflows/ci.yml` | – | ✅ superpowers skills (TDD, debugging, verification) + WaveWhy skills; CI runs lint, tests, demo, both benchmarks |
| Hand-made examples | `examples/` | 0 | ⬜ yours to write (see `examples/_template/`) |

Findings write-up: [docs/FINDINGS.md](docs/FINDINGS.md).

## Results (heuristics only, no LLM)

`uv run python eval/run_eval.py [--suite holdout]`. Two suites of reference designs:
`eval/designs/` (7 designs, **101 valid** bugs) was used to develop the ranking;
`eval/holdout/` (6 designs, **108 valid** bugs) was written afterwards to check that the
ranking generalises. "Valid" = the testbench can see the bug (equivalent mutants dropped).

| Method (tuning suite) | In cone | Top-1 | Top-3 |
|---|---|---|---|
| Tracer, depth + line order | 67% | 23% | 50% |
| + condition lines as suspects | 99% | 23% | 51% |
| + golden-state replay | 99% | 47% | 87% |
| + first-cycle replay, blocking/non-blocking lint | 99% | 50% | 92% |
| + case decisions on the item's label line | 99% | 78% | 93% |
| + empty branches are "hold" suspects (latch / hold) | 100% | 79% | 94% |
| + an `if` without `else` gives replay a hold alternative | 100% | 80% | 97% |
| + replay walks upstream along diverging inputs | 100% | 83% | 99% |
| + "no assignment ran" is a hold, not a blocked branch | 100% | 85% | 100% |
| + whole-trace single-fault check (current) | 100% | **94%** | **100%** |

| Ranking on | Top-1 | Top-3 |
|---|---|---|
| tuning suite (101 bugs), current | 94% | 100% |
| held-out suite (108 bugs), first run of the 78% ranking | 84% | 96% |
| held-out suite, current | **91%** | **99%** |

Since both suites have now been looked at, a ranking change is kept only if the
**combined** count over both suites improves (current: 193/209). Two changes that helped
the tuning suite but not the total were reverted (see `docs/FINDINGS.md`).

The held-out suite scores as well as the tuning suite, so the ranking is not just fitted to
the bugs it was developed on (its designs are simpler, which helps). Honest caveats: the
mixed-assignment lint was changed after a held-out false positive (in `mac`), and the
held-out miss list was looked at during the 2026-12-01 audit, although the later changes
were driven by the tuning-suite misses and general Verilog semantics (hold paths, upstream
replay), not tuned on held-out numbers. 84% is the last pure held-out number.
Remaining weak spots: a wrong constant inside one branch while a sibling branch assigns
the expected value (genuinely ambiguous at the failing cycle; most tuning misses), wrong
bit index in a priority chain (M6, 73% top-1 on held-out, down from 86% with the
whole-trace check), and `=`/`<=` swaps (M5, 2 samples per suite).
Per-type tables: `eval/results/*.md`.

Not measured by the benchmark (all its designs are single-module with inputs changing on
the sampling edge), but fixed and covered by tests: bugs inside **submodules** (port
connections are followed), testbenches that change inputs **mid-cycle** (replay uses the
values just before the active edge), `always_ff`/`always_comb` blocks, and source files
saved **with a UTF-8 BOM** by Windows editors (Icarus rejects those; WaveWhy compiles a
clean copy).

## Results with local LLMs (Ollama, RTX 3050 4 GB)

`uv run python eval/run_eval.py --model ollama:<model> --baseline [--unranked] [--suite holdout]`,
top-1 = the true line is the one named.

**`qwen2.5-coder:7b` with the current ranking** (94% / 91%):

| Method | Tuning (101) | Held-out (108) |
|---|---|---|
| Naive LLM (code + "find the bug", no waveforms) | 49% | 53% |
| WaveWhy heuristics only (`--llm none`) | **94%** | **91%** |
| WaveWhy evidence + LLM | 93% | 87% |
| seconds per diagnosis | ~16 | ~17 |

The LLM keeps a correct #1 89/95 (tuning) and 91/98 (held-out) times, and recovers a
2nd–3rd ranked true line 5/6 and 3/9 times. It helps on the ambiguous off-by-one and FSM
cases (M2 88→97%, M7 94→100% on tuning) and still hurts on reset polarity (M4 100→83%,
100→60%) and wrong bit indices (M6 73→68% held-out). Use the ranking for "which line" and
the LLM for "what and why".

**`qwen2.5-coder:7b` with the 78% ranking** (before the 2026-12-01 audit fixes; raw files
`eval/results/*7b_rank78*`):

| Method | Tuning (101) | Held-out (108) |
|---|---|---|
| Naive LLM (code + "find the bug", no waveforms) | 49% | 53% |
| WaveWhy heuristics only (`--llm none`) | **78%** | **86%** |
| **WaveWhy evidence + LLM** | 77% | 84% |
| seconds per diagnosis | ~19 | ~26 |

**Headline: WaveWhy's evidence lifts the 7B model from ~50% (code only) to ~80%, but with
the current ranking the LLM no longer beats the heuristics on localization.** It keeps a
correct #1 most of the time but overrides it 7 times per suite, and recovers a 2nd–3rd
ranked true line only 6/15 (tuning) and 5/11 (held-out) times; the two roughly cancel.
It helps on off-by-one (M2) and FSM (M7) bugs and on the debouncer (71% → 100%), and hurts
on reset polarity (M4: 83% → 50%, 100% → 40%) and inverted conditions on the tuning suite.
So the LLM's job here is the explanation, which is what the core principle intended.

**Earlier ranking (47% top-1), tuning suite**, kept for comparison:

| Method | `qwen2.5-coder:3b` | `qwen2.5-coder:7b` |
|---|---|---|
| Naive LLM (code + "find the bug", no waveforms) | 14% | 49% |
| WaveWhy heuristics only (`--llm none`) | 47% | 47% |
| WaveWhy evidence + LLM, suspects unranked (ablation) | 18% | 51% |
| **WaveWhy evidence + LLM** | 48% | **65%** |
| seconds per diagnosis | ~3 | ~23 |

With the weaker ranking the 7B model did add localization (47% → 65%): it recovered a
2nd–3rd ranked true line 18/41 times and overrode a correct #1 only twice.

### 3B details
The evidence makes the 3B model 3.4× better than code-only (48% vs 14%), but it mostly
*repeats suspect #1*: it was
right on all 47 bugs where the heuristic #1 was right, and recovered the true line only
1 time out of 41 when it was ranked 2nd–3rd. It never answered UNCERTAIN. So at this size
the LLM adds explanations, not localization.

**Ablation: hide the ranking** (`--unranked`: same evidence, suspects in line order, no
scores). The 3B model falls from 48% to **18%**, barely above code-only (14%). It was
copying the order, and without it picks by position (reset-polarity bugs jump to 83%
because `if (rst)` is usually listed first). The waveform window is not what it uses.
The 7B model also leans on the ranking (65% → 51% unranked), but stays above code-only.

## Quick start (native Windows, no WSL)
```powershell
winget install astral-sh.uv Icarus.Verilog   # then add C:\iverilog\bin to PATH
uv sync --all-extras
uv run wavewhy doctor     # Icarus required; GTKWave and Ollama optional
uv run wavewhy demo       # a built-in buggy design, to see what the output looks like
uv run pytest
uv run wavewhy diagnose --dut my_bug.v --ref eval/designs/counter_mod10/ref.v `
  --tb eval/designs/counter_mod10/tb.v --waves waves
```
Testbenches don't need `$dumpfile`/`$dumpvars`; WaveWhy adds a dump if there is none.
Submodules in their own files go in with `--extra sub.v` (repeatable); they are compiled with
both designs, and the `--dut` file is the one traced.
`--top`, `--clock` and `--edge` are optional: the top module is the one in `--ref` that
nothing else instantiates, and the clock is the signal used most in `@(posedge …)` /
`@(negedge …)`. The report says what it picked; pass the option to override it.
`--waves DIR` keeps both waveforms plus GTKWave save files, and the report prints the
`gtkwave …` commands that open them with the marker on the failing cycle and the
failing signal and its drivers already added.

In VS Code pick the interpreter `.venv\Scripts\python.exe`; the tasks have Windows variants.
