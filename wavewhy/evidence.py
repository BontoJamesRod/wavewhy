"""Stage 5: assemble the evidence packet: the ONLY thing the LLM sees.

MVP Week 4. See docs/ARCHITECTURE.md section 3.6 for the JSON shape.
"""

from __future__ import annotations

from dataclasses import asdict
from pathlib import Path

from wavewhy.models import CycleTable, Mismatch, Suspect
from wavewhy.source import read_source


def build_evidence(
    top: str,
    dut_file: Path,
    mismatch: Mismatch,
    suspects: list[Suspect],
    dut_cycles: CycleTable,
    ref_cycles: CycleTable,
    window: int = 8,
) -> dict:
    """Return a JSON-serializable dict. Keep it small: only cone signals, ±window cycles."""
    lo = max(0, mismatch.cycle - window)
    hi = min(dut_cycles.num_cycles, mismatch.cycle + window + 1)
    cone_signals = sorted({s.signal for s in suspects} | {m.name for m in mismatch.signals})

    wave: dict[str, list[str]] = {}
    for sig in cone_signals:
        wave[f"{sig}_expected"] = [ref_cycles.values[c].get(sig, "?") for c in range(lo, hi)]
        wave[f"{sig}_actual"] = [dut_cycles.values[c].get(sig, "?") for c in range(lo, hi)]

    src = read_source(dut_file).splitlines()
    numbered = "\n".join(f"{i:4d}: {line}" for i, line in enumerate(src, start=1))

    return {
        "design": {"top": top, "dut_file": dut_file.name},
        # Display-only fields stay out: the packet is the LLM cache key.
        "mismatch": {k: v for k, v in asdict(mismatch).items() if k != "seconds_per_tick"},
        "waveform_window": {"cycles": list(range(lo, hi)), "signals": wave},
        # File NAMES only: shorter prompt, no machine-specific paths, stable cache keys.
        "suspects": [{**asdict(s), "file": Path(s.file).name} for s in suspects],
        "dut_source": numbered,
    }
