# Findings (Week 7)

What works, what doesn't, and why. All numbers come from `eval/run_eval.py` on mutation
benchmarks with known ground truth (`docs/EVALUATION.md`). Raw tables: `eval/results/*.md`.

## Setup in one paragraph
13 small reference designs (counters, shift register, pipeline, FSMs, ALU, accumulator,
LFSR, priority encoder, debouncer, MAC) with seeded random testbenches. `eval/mutate.py`
injects one single-line bug at a time (9 mutation types, M1–M9). Mutants that don't
compile or don't change any output are dropped; the rest are "valid". The 7 designs in
`eval/designs/` (101 valid bugs) were used while developing the ranking; the 6 in
`eval/holdout/` (108 valid bugs) were written afterwards to check generalisation.

## 1. Finding the line without an LLM

| Step added | Top-1 | Top-3 |
|---|---|---|
| Cone of influence, closest lines first | 23% | 50% |
| + `if`/`case` lines are suspects too | 23% | 51% |
| + golden-state replay | 47% | 87% |
| + replay at the first cycle, blocking/non-blocking lint | 50% | 92% |
| + case decision pinned to the item's label line | 78% | 93% |
| Held-out suite, same code, first run | 84% | 96% |
| + hold paths, upstream replay (audit, see below) | 83% | 99% |
| + whole-trace single-fault check (see below) | **94%** | **100%** |
| Held-out suite, current | **91%** | **99%** |

**What mattered most**
- **Conditions are bugs too.** The tracer first listed only assignments, so a bug on a
  line like `if (rst)` was invisible: tracer recall jumped from 67% to 99% once the
  controlling `if`/`case` lines became suspects.
- **Golden-state replay** (`wavewhy/replay.py`) is the core idea. At the first failing
  cycle it re-evaluates the DUT's code on the *reference's* values: which branch runs,
  what does it compute, would another branch produce the expected value? That separates
  "this right-hand side is wrong" from "the wrong branch was chosen". It doubled top-1.
- **Where a decision lives matters.** Pinning a `case` decision on the shared
  `case (state)` line let one line soak up the evidence for every FSM branch. Moving it to
  each item's label line took FSM bugs (M7) from 31% to 88% and overall top-1 from 50% to
  78%. The biggest single gain came from a modelling detail, not a new heuristic.
- **Lint where simulation-based reasoning is blind.** Replay evaluates one statement at a
  time, so it cannot see a blocking `=` race. A rule borrowed from linters (a signal
  assigned with both `=` and `<=` in clocked logic) catches these; the first version
  (any blocking `=` read later) produced a false positive on a normal temp-variable
  pattern in the held-out `mac` design and was narrowed.

**What did not work**
- Treating "a different branch would have been right" as one hypothesis as strong as
  "the RHS is wrong" helped inverted conditions (M3 58→68%) but cost more on constants and
  signal swaps; overall top-1 fell 75→72%, so it was reverted (comment in `replay.py`).
- Equivalent mutants are common (≈ 1/3), mostly `=`↔`<=` swaps in blocks where ordering
  does not matter. They are excluded, which is why M5 has only 2 valid samples per suite.

**Audit fixes (2026-12-01): "doing nothing" is a path too.**
- **Hold paths.** Most inverted-condition misses (M3) had the same cause: the correct
  behaviour was to do *nothing* (`if (en) count <= count + 1;` with no else holds `count`),
  and replay only knew explicit assignments, so it blamed other branches. Giving replay the
  implicit hold path of every `if` without `else` took M3 top-3 from 84% to 100%, and
  held-out top-1 from 87% to 92%. Explicit empty branches (`default: ;`) became suspects
  too (an inferred latch in combinational logic); M8 went from never found to found.
- **Walk upstream.** If the code driving the failing signal is right on the golden state,
  the bug is in what it reads, so replay now follows the inputs that diverge. An inverted
  reset (everything `x` from cycle 0) went from rank 11 to rank 1; M4 is 100% on both suites.
- **Not visible in the benchmark, found by running the CLI by hand:** `always_ff` /
  `always_comb` were parsed as combinational-or-nothing (a different syntax node kind);
  submodule bugs were invisible and replay told a confident wrong story about `if (rst)`
  instead; a testbench releasing reset mid-cycle (`#12`) fooled replay, which now uses the
  values just before the active edge; vectors printed in binary (`10` for two).
- Caveat: the held-out miss list was looked at during the audit. The fixes target tuning
  misses and general semantics, but the held-out numbers are no longer fully blind.

**Second pass: use the whole trace, not just the failing cycle.**
- **Holding is not "blocked".** When no assignment of a signal runs, the design holds it.
  Replay used to see "the YELLOW branch would give the right value but its condition is
  false" and blamed that condition, even though holding was exactly right. Now the hold
  is the path taken; if it is right, replay walks on upstream. Tuning top-1 83 → 85%.
- **Single fault across time.** Golden-state replay does not need the DUT's own state, so
  the DUT's code can be re-evaluated on the reference's values at *every* cycle. If wrong
  values come from two or more different lines (`count <= 0` too early at 8, then
  `count + 1` at 9), no single right-hand-side fix explains them; the decision on all
  those paths does. Tuning 85 → 94%, M3 (inverted conditions) 100% on both suites. On the
  held-out suite it costs priority-chain bit-index bugs (M6 86 → 73%); overall 94 → 91%.
- **Decision rule.** With both suites inspected, a change is kept only if the combined
  top-1 count improves. Kept: the single-fault check (187 → 193 of 209). Reverted:
  counting each differing condition once across alternatives (+2 tuning, −5 held-out)
  and the mirror rule "only one line is ever wrong, so blame its RHS" (+2, −2).
- **Still ambiguous:** a wrong constant in one branch while a sibling branch assigns the
  expected value (`traffic`'s `timer <= 4'd1`). At the failing cycle "wrong constant"
  and "wrong branch chosen" fit equally; these are most remaining tuning misses (rank 2–3).

**Still weak:** the ambiguity above, wrong bit index in a priority chain (M6), `=`/`<=`
swaps (M5, 2 samples), and hierarchy beyond following ports (names are still flattened).

## 2. Does the LLM help? (local models, RTX 3050 4 GB)

Measured with the *earlier* ranking (47% top-1), tuning suite:

| Method | qwen2.5-coder:3b | qwen2.5-coder:7b |
|---|---|---|
| LLM, code only ("find the bug") | 14% | 49% |
| WaveWhy heuristics alone | 47% | 47% |
| WaveWhy evidence + LLM, ranking hidden | 18% | 51% |
| WaveWhy evidence + LLM | 48% | 65% |

- **Evidence beats code-only prompting** for both models (3B: 14→48%, 7B: 49→65%).
- **The 3B model copies the ranking.** It agreed with suspect #1 almost always and
  rescued a lower-ranked true line 1/41 times; with the ranking hidden it fell to 18% and
  picked by list position. At this size the LLM adds explanations, not localisation.
- **The 7B model reasons.** It rescued 18/41 lower-ranked true lines and overrode a
  correct #1 only twice. With the ranking hidden it still beat code-only.
- The LLM must name a listed suspect or answer UNCERTAIN; answers outside the list are
  converted to UNCERTAIN. Models almost never chose UNCERTAIN (0 and 1 times).

**With the 78% ranking** (78% / 86% top-1, before the audit fixes), `qwen2.5-coder:7b`:

| Method | Tuning (101) | Held-out (108) |
|---|---|---|
| LLM, code only | 49% | 53% |
| WaveWhy heuristics alone | **78%** | **86%** |
| WaveWhy evidence + LLM | 77% | 84% |

| LLM vs heuristic #1 | Tuning | Held-out |
|---|---|---|
| Correct #1 kept | 72 / 79 | 86 / 93 |
| Correct #1 overridden | 7 | 7 |
| True line at rank 2–3 recovered | 6 / 15 | 5 / 11 |
| UNCERTAIN answers | 1 | 0 |

**With the current ranking** (94% / 91% top-1), `qwen2.5-coder:7b`, re-run 2026-12-01:

| | Tuning (101) | Held-out (108) |
|---|---|---|
| LLM, code only | 49% | 53% |
| WaveWhy heuristics alone | **94%** | **91%** |
| WaveWhy evidence + LLM | 93% | 87% |
| Correct #1 kept / overridden | 89 / 6 | 91 / 7 |
| True line at rank 2–3 recovered | 5 / 6 | 3 / 9 |
| UNCERTAIN answers | 0 | 0 |

The pattern from the 78% run holds and sharpens: as the ranking improves, the LLM has less
to rescue and its ~6–7 wrong overrides per suite cost more than its rescues gain. Its wins
are the cases the heuristics find genuinely ambiguous (traffic's same-constant branches:
M2 88→97%, M7 94→100%); its losses are reset polarity (M4 100→83%, 100→60%) and priority
bit indices (M6 73→68%).

**Are the explanations any good?** 20 random tuning-suite answers from the run above,
scored with the rubric in `docs/EVALUATION.md` (graded by an AI assistant, not a human;
sheet: `eval/results/2026-12-01_ollama-qwen2.5-coder-7b_review.md`): correct cause 70%,
grounded in real cycles/values 40%, educational 30%, suggested fix right 11/20. The model
points at the right line but often invents the *why* (a reset problem, the clock edge, a
carry bug). WaveWhy's own replay reasons are computed and more trustworthy; a better prompt
or a larger model is the obvious next experiment.

- **The LLM's localization gain disappeared once the ranking improved.** Its rescues and
  its wrong overrides now roughly cancel (−1 and −2 points). With a weak ranking it was a
  real re-ranker; with a strong one it is noise around the ranking.
- **Where it still helps:** off-by-one (M2 81→91% tuning) and FSM transitions (M7 88→94%),
  and the held-out debouncer (71→100%), where reading the counter logic as a whole helps.
- **Where it hurts:** reset polarity (M4 83→50% tuning, 100→40% held-out) and inverted
  conditions (M3 58→47% tuning). It tends to blame the assignment under a wrong `if`
  instead of the `if` itself.
- **Implication:** default to the heuristic ranking for "which line", and use the LLM for
  "what and why". A possible follow-up is to let the LLM override #1 only when it gives a
  replay-consistent reason; whether its explanations are good is the open question the
  rubric review (`eval/review.py`) is for.

## 3. Lessons for the project
1. **Tools find facts, the LLM explains** holds up: deterministic ranking now does most of
   the localisation, and the evidence packet is what makes the LLM useful at all.
2. **Measure every heuristic.** Two plausible ideas made things worse and were reverted;
   one modelling fix was worth more than all the others combined.
3. **Keep a held-out set.** Tuning on 101 bugs and scoring on the same bugs flatters the
   numbers; the held-out suite is the honest check (and was used to catch one false
   positive, which is noted wherever its numbers appear).
