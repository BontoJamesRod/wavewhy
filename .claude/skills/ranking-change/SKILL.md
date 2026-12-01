---
name: ranking-change
description: Use when changing how WaveWhy ranks suspect lines (wavewhy/tracer.py, wavewhy/replay.py, scores, weights, reasons) or when asked to fix a benchmark miss - test-first on the miss, then both eval suites and the combined top-1 rule before the change is kept
---

# Changing the Ranking

WaveWhy's version of superpowers' test-driven-development + verification-before-completion,
for the one part of the code where "the tests pass" is not enough: the ranking.

## The Iron Law

```
NO RANKING CHANGE IS KEPT UNTIL BOTH SUITES HAVE BEEN RUN
AND THE COMBINED TOP-1 COUNT WENT UP
```

Current numbers live in `CLAUDE.md` (Layout section). Both suites have been inspected, so
the held-out suite is not blind any more; the combined count is the guard against tuning
to one suite. A change that helps one suite and costs the other the same or more is
reverted, however plausible it is.

## The Loop

1. **Baseline.** `uv run python eval/run_eval.py` and `... --suite holdout`. Write the two
   top-1 counts down. Don't trust the numbers in docs: re-run.
2. **Pick a miss.** `uv run python eval/misses.py eval/results/<date>_none.json` lists
   misses worst first. Rebuild one:
   `uv run python eval/misses.py <results.json> <mutant-id> --out tmp/m` and run the
   printed `wavewhy diagnose ... --waves` command. Open the waves in GTKWave.
3. **Root cause first** (superpowers systematic-debugging). Which hypothesis in
   `replay.py` scored the wrong line, and why? Read the reason strings in
   `--format json`. State it in one sentence: "Replay blames X because Y".
4. **Explain the hardware concept to the owner** before writing code (CLAUDE.md: the
   owner is learning). E.g. "an `if` without `else` holds the register: that is a path too".
5. **RED.** Add a regression test with a tiny fixture design in `tests/test_replay.py`
   (or `tests/fixtures/`) that ranks the true line first. Run it, watch it fail for the
   reason you stated. Fixes in `waveform.py`/`diff.py`/`tracer.py` require this.
6. **GREEN.** Smallest change that passes. `uv run pytest` (whole suite), `uv run ruff check .`.
7. **Both suites.** Re-run both evals. Compute the combined top-1.
8. **Decide.**
   - Combined went up: keep. Update the numbers in `CLAUDE.md`, `README.md` (results
     tables) and `docs/FINDINGS.md`.
   - Same or down: revert the code, keep a short comment in `replay.py` saying what was
     tried and the numbers (tuning a→b / held-out c→d), and add it to the "Reverted" line
     in `docs/FINDINGS.md`. A documented negative result is a finished task.

## Red Flags - STOP

| Thought | Reality |
|---|---|
| "The tuning suite went up, good enough" | That is how the earlier reverted changes looked. Run held-out. |
| "Held-out dropped by one, it's noise" | The rule is the rule. Revert or find out why. |
| "I'll special-case this design/mutation type" | Fit to Verilog semantics, not to a benchmark row. |
| "I'll update the docs numbers later" | Stale numbers in CLAUDE.md mislead the next session. |
| "The LLM can sort this out" | Core principle: ranking is deterministic. The LLM only explains. |

## Don't

- Don't touch `examples/` (owner-written).
- Don't change `wavewhy/evidence.py`'s packet as a side effect: it is the LLM cache key, and
  changing it silently invalidates every cached LLM answer.
- Don't run paid (`anthropic:`) evals without the owner's OK.
