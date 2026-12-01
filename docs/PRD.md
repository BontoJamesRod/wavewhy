# Product Requirements Document: WaveWhy

## 1. Problem

When a Verilog design fails simulation, the engineer has to:
1. Open a waveform viewer (GTKWave) with hundreds of signals and thousands of clock cycles.
2. Manually find *when* the output first went wrong.
3. Trace backwards through the code to find *which line* caused it.
4. Figure out *why* that line is wrong.

This is slow, tedious, and especially hard for students and junior engineers. Existing AI tools handle syntax and compile errors well, but published research (e.g., RTLFixer) reports that **feeding simulation (logic) errors back to an LLM gives limited improvement**. The LLM gets a vague "test failed" message instead of precise evidence.

## 2. Solution (one sentence)

A command-line tool that **finds the first point of failure in a simulation, traces it back to suspect lines of code, and explains the bug in plain English**, using deterministic tools for facts and an LLM only for explanation.

## 3. Target users

| User | Pain | What they get |
|---|---|---|
| **Computer engineering students** (primary) | Lose hours on lab bugs; don't know where to look | A pointer to the likely bug and an explanation they can learn from |
| **Junior RTL / verification engineers** | Slow waveform debugging | Faster triage of failing tests |
| **LLM-for-hardware researchers** | Generators get weak feedback on logic errors | Structured, precise failure evidence to feed back into generation loops |

## 4. Goals
- **G1:** Automatically find the first cycle and signal where the design diverges from a reference.
- **G2:** Narrow the search to a small set of suspect code lines.
- **G3:** Produce an explanation that is correct, grounded in evidence, and educational.
- **G4:** Work fully offline with a free local LLM, and optionally with cloud LLMs.
- **G5:** Measure accuracy objectively (see EVALUATION.md).

## 5. Non-goals (for MVP)
- ❌ Automatically fixing the code (it can *suggest* a fix but doesn't apply it).
- ❌ Full SystemVerilog, UVM, or VHDL support.
- ❌ A GUI or VS Code extension.
- ❌ Large industrial designs (thousands of modules).
- ❌ Debugging without any reference or expected behavior.

## 6. User stories
1. *As a student*, I run one command on my failing lab design and see **which cycle went wrong and which line to look at**.
2. *As a student*, I read an explanation that tells me **why** the line is wrong, not just that it is.
3. *As a user without an API key*, I can run everything **locally for free**.
4. *As a user who doesn't trust AI*, I can run with `--no-llm` and still get the mismatch report and suspect lines.
5. *As a researcher*, I get **JSON output** I can feed into my own LLM pipeline.
6. *As a user*, I can open the failure point directly in GTKWave/Surfer (post-MVP).

## 7. Functional requirements

| ID | Requirement | Priority |
|---|---|---|
| F1 | Compile and simulate a DUT and a reference with the same testbench using Icarus Verilog | Must |
| F2 | Parse the resulting VCD waveforms | Must |
| F3 | Sample signals per clock cycle (configurable clock name and edge) | Must |
| F4 | Report the first cycle where any output differs (value, expected, time) | Must |
| F5 | Parse the DUT source and find the assignments that drive the mismatched signal (cone of influence) | Must |
| F6 | Rank suspect lines and show code snippets | Must |
| F7 | Build an evidence packet (JSON) containing the mismatch, a waveform window, and suspect code | Must |
| F8 | Send the evidence to an LLM and return an explanation plus a suggested fix | Must |
| F9 | `--no-llm` mode | Must |
| F10 | Output formats: terminal (pretty), Markdown, JSON | Should |
| F11 | Support Ollama (local) plus at least one cloud provider | Should |
| F12 | Handle X/Z (unknown) values correctly in comparisons | Should |
| F13 | Purely combinational designs (no clock) | Could |
| F14 | Export a GTKWave save file with a marker at the failure | Could |

## 8. Non-functional requirements
- **Speed:** small designs (< 500 lines, < 10k cycles) give a deterministic report in < 5 s. LLM time is extra.
- **Honesty:** every claim in the explanation must be traceable to the evidence packet. The LLM is told to say "uncertain" rather than guess.
- **Privacy:** local mode sends nothing over the network.
- **Reproducibility:** same inputs produce the same deterministic report.
- **Portability:** Linux, macOS, Windows via WSL2.

## 9. Success metrics (MVP)
Measured on the bug-injection benchmark described in EVALUATION.md:

| Metric | Target |
|---|---|
| First-mismatch detection (when a bug changes outputs) | 100% |
| True bug line is inside the traced cone (tracer recall) | ≥ 90% |
| True bug line in top-3 suspects (final ranking) | ≥ 70% |
| Explanation judged correct (manual rubric, 50 samples) | ≥ 60% |
| Improvement over a "just paste the code + 'test failed'" LLM baseline | Clear, measurable gain |

## 10. Risks
See CONCERNS.md. The top three are LLM hallucination, the gap between a symptom and its root cause, and scope creep.

## 11. Open questions
- Name: keep "WaveWhy"?
- Support self-checking testbenches (no reference model) in v1.1 or v2?
- Publish the benchmark as its own dataset?
