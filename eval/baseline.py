"""Naive LLM baseline (docs/EVALUATION.md section 3, baseline 1).

The LLM gets only the DUT source and "this fails its testbench, find the bug":
no waveforms, no suspects. WaveWhy has to beat this to be worth anything.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from wavewhy.llm import get_provider, parse_answer  # noqa: E402
from wavewhy.models import Explanation  # noqa: E402

PROMPT = Path(__file__).parent / "prompts" / "baseline.md"


def naive_diagnose(dut_file: Path, llm_spec: str) -> Explanation:
    text = PROMPT.read_text(encoding="utf-8")
    system, _, user = text.partition("# User")
    system = system.split("# System", 1)[-1].strip()
    src = dut_file.read_text().splitlines()
    numbered = "\n".join(f"{i:4d}: {line}" for i, line in enumerate(src, start=1))
    user = user.strip().replace("{file_name}", dut_file.name).replace("{dut_source}", numbered)
    raw = get_provider(llm_spec).complete(system, user)
    return parse_answer(raw, suspects=None)  # no suspect list: any line is allowed
