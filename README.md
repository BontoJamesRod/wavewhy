# WaveWhy

**Find the line that broke your Verilog design, and see why.**

[![CI](https://github.com/BontoJamesRod/wavewhy/actions/workflows/ci.yml/badge.svg)](https://github.com/BontoJamesRod/wavewhy/actions/workflows/ci.yml)
![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue)
![Icarus Verilog 12](https://img.shields.io/badge/simulator-Icarus%20Verilog%2012-orange)
![License: MIT](https://img.shields.io/badge/license-MIT-green)
![LLM optional](https://img.shields.io/badge/LLM-optional%20(Ollama%20%2F%20Claude)-lightgrey)

WaveWhy compares your design with a known-good one, finds the **first clock cycle** where
they disagree, and ranks the **source lines** most likely to blame. It gives a reason for each
one in plain English. On a benchmark of 209 injected bugs it puts the true line first
**92% of the time** and in the top 3 **99% of the time**, with no AI involved. An optional
local LLM adds an explanation on top.

<p align="center">
  <img src="docs/img/demo.svg" alt="WaveWhy output: the mismatch, the cycles leading up to it, and suspect lines with reasons" width="860">
</p>

---

## The problem, in plain English

Chips are designed in code (Verilog) and tested in a simulator before anything is built.
When a test fails, the simulator only tells you *that* the output was wrong. To find out
*why*, an engineer opens a **waveform**, a timeline of every signal in the chip, and scrolls
back through thousands of clock ticks looking for where things first went off track. Then
they hunt for the line of code responsible.

It's like comparing two videos frame by frame to find where they start to differ, then
working out which scene caused it. WaveWhy does both steps automatically.

## How it works

```mermaid
flowchart LR
    A["Your design + a known-good one + a testbench"] --> B["Simulate both (Icarus Verilog)"]
    B --> C["Compare cycle by cycle: first mismatch"]
    C --> D["Trace back through the code (pyslang)"]
    D --> E["Replay each suspect line on the good design's values"]
    E --> F["Ranked suspects + reasons"]
    F -. optional .-> G["LLM explains (Ollama or Claude)"]
```

1. **Simulate** your design and the reference with the same testbench.
2. **Diff** the two waveforms one clock cycle at a time, and stop at the first output that differs.
3. **Trace** that signal back through the code: every line that assigns it, every `if`/`case`
   that decides which assignment runs, and so on upstream.
4. **Replay** (the core idea): re-run each suspect line using the *correct* design's values at
   that cycle. If a line still produces the wrong value when given the right inputs, the
   bug is in that line. If it produces the right value, the bug is further upstream. This is
   what puts the true line first most of the time.
5. **Explain** (optional): a local or cloud LLM gets only the facts above (no guessing from
   raw code) and must pick one of the suspects or say it is uncertain.

> **Tools find the facts; the LLM only explains.** Everything that can be computed
> (simulation, diffing, tracing, ranking) is computed, not asked of a model.

## Results

Measured with a mutation benchmark: 13 small designs (counters, FSMs, ALU, LFSR, priority
encoder, debouncer, MAC…). Bugs are injected one line at a time, and WaveWhy is checked on
whether it names the right line. The held-out suite was written *after* the ranking was
built, to check it isn't overfitted.

| Method | Tuning suite (101 bugs) | Held-out suite (108 bugs) |
|---|---|---|
| Ask an LLM: code + "find the bug" (qwen2.5-coder 7B) | 49% | 53% |
| **WaveWhy, no LLM** | **94%** top-1 · 100% top-3 | **91%** top-1 · 99% top-3 |
| WaveWhy evidence + the same LLM | 93% | 87% |

What this shows:
- **WaveWhy's evidence lifts the 7B model from about 50% to about 90%**, compared with giving it the code alone.
- **The deterministic ranking now beats the LLM at choosing the line**, so the LLM's job is the
  explanation, and a small local model's explanations are hit-and-miss (right fix 11/20 in a
  rubric review). WaveWhy's own reasons are computed, so they're the ones to trust. The full write-up, including what didn't work, is in
  [docs/FINDINGS.md](docs/FINDINGS.md).

## Try it

**Install** (Windows, macOS or Linux): [Icarus Verilog](https://steveicarus.github.io/iverilog/)
12+ and [uv](https://docs.astral.sh/uv/). GTKWave and Ollama are optional.

```bash
git clone https://github.com/BontoJamesRod/wavewhy.git
cd wavewhy
uv sync --all-extras
uv run wavewhy doctor     # checks your tools
uv run wavewhy demo       # the example in the picture above
```

**Your own design:**

```bash
uv run wavewhy diagnose --dut my_design.v --ref known_good.v --tb testbench.v
```

| Option | What it does |
|---|---|
| `--waves DIR` | keep both waveforms + GTKWave files that open **right at the failing cycle** |
| `--llm ollama:qwen2.5-coder:7b` | add a plain-English explanation and suggested fix (local, free) |
| `--extra sub.v` | submodules that live in other files (repeatable) |
| `--format md --out report.md` | a Markdown report for lab notes or an issue (`json` also available) |
| `--top`, `--clock`, `--edge` | normally auto-detected; set them to override |

Your testbench doesn't need `$dumpfile`/`$dumpvars`: WaveWhy adds the waveform dump itself.
On Windows, a `winget install astral-sh.uv Icarus.Verilog` covers the install; see
[docs/SETUP.md](docs/SETUP.md) for details and WSL.

## What's in the repo

| Path | What it is |
|---|---|
| `wavewhy/` | the tool: `runner` → `waveform` → `diff` → `tracer` → `replay` → `evidence` → `llm` → `report` |
| `examples/` | 5 small buggy designs (counter, shift register, FSM, ALU) with write-ups; all ranked #1 |
| `eval/` | the mutation benchmark: bug injector, 13 designs, scoring, results |
| `tests/` | 105 tests with tiny Verilog/VCD fixtures; CI runs them plus both benchmarks on every push |
| `docs/` | [architecture](docs/ARCHITECTURE.md), [findings](docs/FINDINGS.md), [evaluation method](docs/EVALUATION.md), [roadmap](docs/ROADMAP.md), [PRD](docs/PRD.md) |
| `.claude/skills/` | development workflow for AI coding assistants (TDD, debugging, the benchmark rule), partly from [superpowers](https://github.com/obra/superpowers) |

## Limitations

- Needs a **known-good reference** design. A mode without a reference (self-checking
  testbenches, assertions) is on the [roadmap](docs/ROADMAP.md).
- Traces one design file. Submodules in other files compile (`--extra`), but bugs *inside* them are not ranked.
- The benchmark designs are small (10–40 lines). Big hierarchical designs are not measured yet.
- Weakest bug types: a wrong constant in one branch when a sibling branch is correct, and wrong
  bit indices in priority logic.

## Built with

[Icarus Verilog](https://github.com/steveicarus/iverilog) (simulation) ·
[pyslang](https://github.com/MikePopoloski/pyslang) (Verilog parsing) ·
[vcdvcd](https://github.com/cirosantilli/vcdvcd) (waveforms) ·
[Rich](https://github.com/Textualize/rich) + [Typer](https://github.com/fastapi/typer) (CLI) ·
[Ollama](https://ollama.com) / Claude (optional explanations)

Built as a learning project in hardware verification by a computer engineering student.
MIT licensed; see [LICENSE](LICENSE).
