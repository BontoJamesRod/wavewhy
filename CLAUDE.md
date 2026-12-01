# CLAUDE.md

Guidance for AI coding assistants (Claude Code, etc.) working in this repository.

## Project
**WaveWhy** is a CLI tool that diagnoses Verilog simulation failures. It simulates a DUT and a golden reference with the same testbench (Icarus Verilog), finds the first diverging cycle in the VCDs, traces the mismatched signal back to suspect source lines (pyslang), and asks an LLM to explain the root cause using a structured evidence packet.

Read `docs/ARCHITECTURE.md` before making structural changes. Scope is defined in `docs/MVP.md`; do not implement items listed under "Out of scope" unless asked.

## The owner is learning
The developer is a computer engineering student building this to learn semiconductor and hardware design.
- **Explain before you write** anything non-trivial in `waveform.py`, `diff.py`, or `tracer.py`: describe the approach and the hardware concept, then write the code.
- **`examples/`** holds 5 examples the owner asked an AI assistant to write (2026-12-01); they are
  labelled as such. Don't change their bugs or claim they are hand-made. `tests/test_examples.py`
  requires each true bug line (from its `BUG.md`) to be ranked first.
- Prefer small, reviewable changes over large rewrites.
- When a Verilog or simulation concept comes up (delta cycles, X propagation, blocking vs. non-blocking), add a short explanation in your reply.

## Working method (skills in `.claude/skills/`)
Adapted from [superpowers](https://github.com/obra/superpowers); see `.claude/skills/README.md`.
- **Bug or failing test** → `systematic-debugging`: root cause before any fix.
- **Any code change** → `test-driven-development`: a failing test first. In `waveform.py`,
  `diff.py`, `tracer.py` this is already a rule (regression test + fixture).
- **Ranking change or benchmark miss** → `ranking-change`: both suites, combined top-1 rule.
- **Owner's own Verilog fails** → `debug-verilog-with-wavewhy`: run the tool, teach from it.
- **Before claiming done** → `verification-before-completion`: `uv run pytest`,
  `uv run ruff check .`, and for ranking the eval, run fresh in that message.

Where a skill disagrees with this file, this file wins:
- No `git commit`/push, and no paid (`anthropic:`) eval runs, without the owner's OK.
- Don't spawn subagents unless the owner asks for them.
- "Explain before you write" (below) still comes first; it is part of the RED step here.

## Core principle
**Tools find facts; the LLM only explains.** Never move logic that can be computed deterministically (simulation, diffing, tracing, ranking) into an LLM prompt. The LLM receives only the evidence packet (`wavewhy/evidence.py`) and must pick from given suspects or answer `UNCERTAIN`.

## Commands
```bash
uv sync --all-extras                 # install deps
uv run pytest                        # run tests
uv run pytest tests/test_diff.py -k x_values   # single test
uv run ruff check . && uv run ruff format .    # lint + format
uv run wavewhy diagnose --dut examples/counter_reset_polarity/dut.v \
  --ref examples/counter_reset_polarity/ref.v \
  --tb examples/counter_reset_polarity/tb.v --top counter --llm none
uv run python eval/run_eval.py --model ollama:<model> --limit 20
```
External tools required on PATH: `iverilog`, `vvp` (Icarus Verilog 12+). Optional: `yosys`, `gtkwave`/`surfer`.

## Layout
- `wavewhy/` is the product code. Pipeline order: `runner → waveform → diff → tracer → replay → evidence → llm → report`, orchestrated by `pipeline.py`. `replay.py` re-ranks suspects by re-evaluating the DUT's branches on the reference's values; any change to ranking must be checked with `uv run python eval/run_eval.py` (current: top-1 94%, top-3 100% on 101 mutants) and on `--suite holdout` (91% / 99% on 108). Both suites have been inspected, so keep a ranking change only if the combined top-1 count over both suites improves (current 193/209).
- `eval/designs/` (tuning) and `eval/holdout/` (held-out) hold benchmark reference designs (generated for the eval, not owner-written examples).
- `wavewhy/models.py` holds all shared dataclasses. Change these deliberately; they are the contracts between stages.
- `wavewhy/llm/prompts/*.md` holds prompt templates. Version them; don't inline prompts in Python.
- `examples/` has 5 small buggy designs with `BUG.md` write-ups (AI-written at the owner's request).
- `eval/` has the mutation benchmark and scoring. Keep it separate from product code.
- `tests/fixtures/` has tiny `.v` and `.vcd` files for unit tests.

## Conventions
- Python 3.11+, type hints everywhere, dataclasses/pydantic for data.
- Each pipeline stage is a pure-ish function: inputs in, a result object out, no hidden global state.
- Signal values are **strings** (to preserve `x`/`z`); never convert to int before comparison.
- Run simulations in temp directories with a timeout; never write into the user's source folder.
- Every bug fix in `waveform.py`, `diff.py`, or `tracer.py` gets a regression test with a fixture.
- LLM calls go through `wavewhy/llm/base.py` and are **cached on disk** keyed by a prompt hash (important for eval cost).
- No secrets in code. API keys come from env vars (`ANTHROPIC_API_KEY`, `OPENAI_API_KEY`).

## Gotchas
- Sample signals at the **opposite clock edge** (negedge for posedge designs). See ARCHITECTURE.md D5.
- A reference `x` means don't-care; a DUT `x` vs. a known reference value is a mismatch.
- The DUT and reference must share the same module name and ports. The runner compiles them separately.
- Icarus needs `-g2012` for SystemVerilog-lite syntax (`logic`, `always_ff`).
- Under WSL, keep the repo inside the Linux filesystem (`~/…`), not `/mnt/c/…`. It's much faster.
