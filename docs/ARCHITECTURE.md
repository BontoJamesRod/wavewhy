# System Architecture: WaveWhy

## 1. Core principle

> **Tools find the facts. The LLM only explains them.**

Everything that can be computed deterministically (simulation, waveform comparison, code tracing) is done in plain Python with real EDA tools. The LLM gets a small, precise **evidence packet** and is asked to explain it, not to discover it. This keeps hallucinations down, makes the tool testable, and means it still works without an LLM.

## 2. Big picture

```mermaid
flowchart LR
    A[DUT .v<br/>Reference .v<br/>Testbench .v] --> B[Runner<br/>iverilog + vvp]
    B --> C1[dut.vcd]
    B --> C2[ref.vcd]
    C1 --> D[Waveform Loader<br/>+ Cycle Sampler]
    C2 --> D
    D --> E[Diff Engine<br/>first divergence]
    E --> F[Tracer<br/>pyslang: drivers +<br/>cone of influence]
    A --> F
    E --> G[Evidence Builder]
    F --> G
    D --> G
    G --> H{--no-llm?}
    H -- no --> I[Explainer<br/>LLM provider]
    H -- yes --> J[Reporter]
    I --> J
    J --> K[Terminal / Markdown / JSON]
```

## 3. Components

### 3.1 CLI (`wavewhy/cli.py`)
- Built with **Typer**.
- Main command:
  ```
  wavewhy diagnose --dut dut.v --ref ref.v --tb tb.v [--top <module>]
                   [--clock clk] [--edge pos|neg] [--outputs a,b,c]
                   [--window 8] [--llm ollama:<model> | anthropic:<model> | none]
                   [--format pretty|md|json] [--out report.md]
                   [--waves DIR] [--extra shared.v ...]
  wavewhy demo        # built-in buggy design, no files needed
  wavewhy doctor      # required (Icarus) and optional (GTKWave, Ollama) tools
  ```
- `--top`, `--clock`, `--edge` default to auto-detection (`wavewhy/detect.py`): the module
  in `--ref` that nothing instantiates, and the signal used most in `@(posedge/negedge X)`.
- Its only job is to parse arguments, call the pipeline, and print the result. No logic lives here.

### 3.2 Runner (`wavewhy/runner.py`)
- Compiles `tb.v + dut.v` and `tb.v + ref.v` separately with `iverilog -g2012`, then runs each with `vvp`.
- The reference module must have the **same module name and ports** as the DUT, so the same testbench works for both.
- If the testbench has no `$dumpvars`, the runner compiles a generated `wavewhy_dump` module next to it (Icarus runs every uninstantiated module as a root), so the user's testbench needs no edits.
- `--extra` files (shared submodules in their own files) are compiled with both designs; only the `--dut` file is traced.
- Sources saved with a UTF-8 BOM are compiled from a BOM-free copy (Icarus rejects the BOM).
- Each run happens in its own temp directory, with a timeout.
- Returns `SimResult { ok, vcd_path, stdout, stderr, compile_errors }`.
- If the **DUT fails to compile**, the pipeline stops and reports compile errors. That's a different problem from the one we're solving.

### 3.3 Waveform Loader + Cycle Sampler (`wavewhy/waveform.py`)
- Loads VCDs with **vcdvcd**.
- Maps hierarchical names (`tb.dut.count`) to a common form so DUT and reference signals line up.
- **Sampling rule (MVP):** sample every signal at the **opposite clock edge** (the negedge, for a posedge design). Values are stable mid-cycle, which avoids race and delta-cycle confusion.
- Output: a `CycleTable`, meaning `cycle -> {signal: value}` plus `cycle -> time`.
- Values are kept as strings so `x`/`z` are preserved.

### 3.4 Diff Engine (`wavewhy/diff.py`)
- Compares DUT and reference `CycleTable`s, cycle by cycle, for the output ports (or the `--outputs` list).
- **X/Z rule:** reference `x` means "don't care" (skip it). DUT `x` where the reference is a known value counts as a mismatch.
- Finds the **first divergent cycle** and every output that differs at that cycle.
- Bonus: if internal signal names match (common when the bug is small), also finds the **earliest diverging internal signal**, which is often closer to the root cause than the output.
- Returns `Mismatch { cycle, time, signals: [{name, expected, actual}], first_internal_divergence? }`.

### 3.5 Tracer (`wavewhy/tracer.py`)
- Parses the DUT with **pyslang**, a full SystemVerilog parser with Python bindings.
- Builds a **driver map**: for each signal, the statements that assign to it (`assign`, `always` blocks), with file and line and the signals read on the right-hand side and in conditions (`if`, `case`).
- **Cone of influence:** starting from the mismatched signal, walk backwards through the driver map up to depth N (default 4).
- **Ranking heuristics (MVP):**
  1. Lines that drive the **earliest diverging internal signal** (if known).
  2. Lines that directly drive the mismatched output.
  3. Lines that are closer to the output in the cone.
  4. Lines whose condition signals change value near the failure cycle.
- Returns `Suspect[] { file, line, code, signal, depth, score, reason }`.

### 3.6 Evidence Builder (`wavewhy/evidence.py`)
Assembles everything into one JSON-serializable packet. This is the **contract** between the deterministic part and the LLM:

```json
{
  "design": {"top": "counter", "dut_file": "counter.v"},
  "mismatch": {
    "cycle": 12, "time_ns": 125,
    "signals": [{"name": "count", "expected": "0101", "actual": "0100"}]
  },
  "first_internal_divergence": {"name": "count", "cycle": 12},
  "waveform_window": {
    "cycles": [8, 9, 10, 11, 12, 13],
    "signals": {
      "reset":  ["0","0","0","0","0","0"],
      "enable": ["1","1","1","0","1","1"],
      "count_expected": ["0001","0010","0011","0100","0101","0110"],
      "count_actual":   ["0001","0010","0011","0100","0100","0101"]
    }
  },
  "suspects": [
    {"file": "counter.v", "line": 25, "code": "if (enable) count <= count + 1;", "reason": "directly drives count"}
  ],
  "dut_source_excerpt": "…numbered lines around suspects…"
}
```

The waveform window covers ±`window` cycles around the failure, limited to the signals in the cone. That keeps the LLM prompt small.

### 3.7 Explainer (`wavewhy/llm/`)
- `base.py`: a provider interface: `complete(system: str, user: str) -> str`.
- `ollama.py`: local models through the Ollama HTTP API.
- `anthropic.py` (and/or `openai.py`): cloud providers, using a key from an environment variable.
- `prompts/explain.md`: the prompt template, stored as a file so it can be versioned and compared.
- The prompt **requires** a structured answer:
  ```
  ROOT_CAUSE_LINE: <file:line or UNCERTAIN>
  WHAT_WENT_WRONG: <1–3 sentences referencing specific cycles/values>
  WHY: <the hardware concept involved>
  SUGGESTED_FIX: <code change>
  CONFIDENCE: low|medium|high
  ```
- The output is parsed, and if parsing fails it falls back to raw text. The LLM may only pick from the given suspects or answer `UNCERTAIN`.

### 3.8 Reporter (`wavewhy/report.py`)
- **pretty:** a terminal report built with **Rich**: mismatch table, a "leading up to it" waveform table, suspects with plain-English reasons, FSM state names from `localparam`s, times in real units from the VCD `$timescale`.
- **GTKWave** (`wavewhy/gtkwave.py`, with `--waves DIR`): keeps both VCDs and writes `.gtkw` save files with the marker on the failing cycle and the relevant signals loaded.
- **md:** a Markdown report you can paste into an issue or lab notes.
- **json:** the evidence packet plus the explanation, for pipelines and evaluation.

### 3.9 Evaluation harness (`eval/`)
Separate from the product code. See EVALUATION.md.
- `mutate.py` injects known bugs into correct designs.
- `run_eval.py` runs WaveWhy on every mutant and scores the results.
- `misses.py` lists ranking misses from a results file and rebuilds one mutant to debug.
- `baseline.py` is the naive "paste the code + 'test failed'" LLM baseline used for comparison.

## 4. Folder structure

```
wavewhy/
├── README.md
├── CLAUDE.md
├── pyproject.toml
├── docs/
├── wavewhy/
│   ├── __init__.py
│   ├── cli.py
│   ├── pipeline.py        # orchestrates runner → … → reporter
│   ├── runner.py
│   ├── waveform.py
│   ├── diff.py
│   ├── tracer.py
│   ├── evidence.py
│   ├── replay.py          # golden-state replay: re-ranks suspects with the waveforms
│   ├── detect.py          # auto --top / --clock / --edge
│   ├── gtkwave.py         # --waves: VCD copies + .gtkw save files
│   ├── source.py          # BOM-safe source reading
│   ├── report.py
│   ├── demo/              # `wavewhy demo`: kettle FSM ref/dut/tb
│   ├── models.py          # dataclasses: SimResult, CycleTable, Mismatch, Suspect, Evidence
│   └── llm/
│       ├── base.py
│       ├── ollama.py
│       ├── anthropic.py
│       └── prompts/explain.md
├── examples/              # hand-written buggy designs + refs + tbs
│   └── counter_reset_polarity/
│       ├── dut.v  ref.v  tb.v  BUG.md
├── eval/
│   ├── mutate.py
│   ├── run_eval.py
│   ├── baseline.py
│   ├── misses.py
│   ├── designs/  holdout/ # tuning and held-out benchmark designs
│   └── results/
└── tests/
    ├── test_waveform.py
    ├── test_diff.py
    ├── test_tracer.py
    └── fixtures/          # tiny .v and .vcd files
```

## 5. Key design decisions

| # | Decision | Why | Alternative considered |
|---|---|---|---|
| D1 | Deterministic first, LLM last | Accuracy, testability, works offline | LLM reads the raw VCD (too big, hallucinates) |
| D2 | Golden reference model for MVP | Gives exact expected values; VerilogEval provides references | Self-checking testbench log parsing (v1.1) |
| D3 | Icarus Verilog as simulator | Easy to install, beginner-friendly, handles testbench constructs | Verilator (faster but stricter; v2) |
| D4 | VCD format | Universal and human-readable | FST (smaller, faster; v2) |
| D5 | Sample at the opposite clock edge | Avoids race and delta-cycle sampling bugs | Sampling at the active edge plus epsilon |
| D6 | pyslang for parsing | Real, maintained parser with Python bindings | Regex (fragile), Pyverilog (older, Verilog-2001 only) |
| D7 | Prompts stored as files | Versionable; easy to A/B in evaluation | Inline strings |
| D8 | CLI first | Smallest useful product; easy to script for evaluation | GUI or VS Code extension (later) |

## 6. Failure modes the design must handle
- The DUT doesn't compile → report compiler errors and stop.
- Simulation hangs → timeout and report.
- No mismatch → "outputs match the reference for all N cycles" (the testbench may be too weak; say so).
- A signal is missing from the DUT VCD → report a port or name mismatch.
- The tracer can't parse a construct → fall back to "all lines that mention the signal" and warn.
- The LLM is unavailable → return the deterministic report with a warning.
