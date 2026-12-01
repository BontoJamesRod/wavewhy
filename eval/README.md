# Evaluation (Week 6)

See `docs/EVALUATION.md` for the plan. What is here:

| File | What it does |
|---|---|
| `designs/<name>/ref.v`, `tb.v` | **Tuning suite**: reference designs + deterministic random testbenches (seeded `$random`). Ranking heuristics were developed against these. |
| `holdout/<name>/ref.v`, `tb.v` | **Held-out suite** (`--suite holdout`): written after the heuristics, to check they generalise. Report it; do not tune on it. |
| `mutate.py` | Injects ONE bug per mutant (M1–M9), one line changed, so that line is the ground truth |
| `run_eval.py` | Runs WaveWhy on every mutant, drops non-compiling/equivalent ones, scores the rest |
| `baseline.py` + `prompts/baseline.md` | Naive LLM baseline: DUT code + "find the bug", no waveforms |
| `results/` | `<date>_<model>.json` (per mutant, git-ignored) and `.md` (summary tables) |

```bash
uv run python eval/mutate.py eval/designs/alu/ref.v      # list one design's mutants
uv run python eval/run_eval.py                           # heuristics only
uv run python eval/run_eval.py --model ollama:qwen2.5-coder:3b --baseline --limit 40
uv run python eval/run_eval.py --model anthropic:claude-opus-5-5 --baseline
```

Metrics on **valid** mutants (a mismatch was found):
- **in cone**: the true line is anywhere in the suspect list (tracer recall)
- **top-1 / top-3**: the true line's rank among suspects (heuristics)
- **LLM top-1**: the LLM's `ROOT_CAUSE_LINE` is the true line
- **naive LLM top-1**: same, for the code-only baseline

Notes:
- These designs are small and written for the benchmark; the plan's VerilogEval/RTLLM
  designs would need their testbenches adapted to dump `wave.vcd` and share a top name.
- Mutations are single-line by construction; multi-line `else` branches (M8) are mostly
  skipped, which is why M8 has few samples.
- Equivalent mutants (often M5 in single-assignment blocks) are counted and excluded.
