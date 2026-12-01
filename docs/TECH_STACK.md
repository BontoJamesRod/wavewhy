# Tech Stack: WaveWhy

## Summary

| Layer | Choice | Why |
|---|---|---|
| Language | **Python 3.11+** | Best ecosystem for EDA scripting and LLMs; fast to iterate |
| Package/env manager | **uv** | Fast, one tool for venvs + deps + running |
| HDL simulator | **Icarus Verilog (iverilog/vvp) 12+** | Free, easy install, beginner-friendly, testbench support |
| Waveform format | **VCD** | Universal and readable; every simulator outputs it |
| VCD parsing | **vcdvcd** | Simple Python VCD reader |
| HDL parsing | **pyslang** | Python bindings for *slang*, a fast, complete SystemVerilog parser |
| CLI | **Typer** | Clean CLIs from type hints |
| Terminal output | **Rich** | Colored tables, syntax-highlighted code |
| Data models | **dataclasses** (or **pydantic** for JSON validation) | Typed, serializable contracts between stages |
| Local LLM | **Ollama** + a coding model | Free, offline, private |
| Cloud LLM (optional) | **Anthropic SDK** and/or **OpenAI SDK** | Stronger reasoning for comparison |
| Testing | **pytest** | Standard |
| Lint/format | **ruff** | Fast, one tool for both |
| Waveform viewer (for you) | **GTKWave** or **Surfer** | To check the tool's answers by eye |
| Synthesis (later) | **Yosys** | Netlist-based tracing, synthesizability checks |
| Editor | **VS Code** + WSL + Verilog extension | Works well on Windows via WSL |
| Version control | **Git + GitHub** | Portfolio visibility |

## Python dependencies (`pyproject.toml`)

```toml
[project]
name = "wavewhy"
version = "0.1.0"
requires-python = ">=3.11"
dependencies = [
  "typer>=0.12",
  "rich>=13",
  "vcdvcd>=2.3",
  "pyslang>=5",
  "httpx>=0.27",        # Ollama HTTP API
  "pydantic>=2",
]

[project.optional-dependencies]
cloud = ["anthropic", "openai"]
dev = ["pytest", "ruff"]

[project.scripts]
wavewhy = "wavewhy.cli:app"
```
> Check the latest versions when you install. Pin exact versions once things work.

## Choosing a local model
- Use an **instruction-tuned coding model** that fits your RAM/VRAM. On 8–16 GB RAM, a 7B–8B model (quantized) is realistic. With a decent GPU, try 14B+.
- Check the Ollama model library for the current best coder models when you start. They change every few months.
- Treat the model as a **swappable variable**. Comparing models is part of your evaluation.

## Why not…
- **Verilator instead of Icarus?** Faster, but stricter about testbench constructs (`#delays` need `--timing`). Add it in v2.
- **Pyverilog?** It's older and Verilog-2001 only. pyslang handles modern code.
- **LangChain or agent frameworks?** Unneeded complexity for one LLM call. Plain HTTP and SDK calls are easier to debug and learn from.
- **A web UI?** A CLI is faster to build, easier to script for evaluation, and fits engineers' workflow.

## Hardware requirements
- **Minimum:** any laptop with 8 GB RAM (use a small local model or a cloud API).
- **Comfortable:** 16 GB RAM, or an NVIDIA GPU with 6 GB+ VRAM for faster local models.
- **No GPU?** Use a cloud API for development, or Google Colab for heavier experiments.
