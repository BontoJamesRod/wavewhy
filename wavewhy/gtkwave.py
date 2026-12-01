"""Keep the DUT/reference waveforms and write GTKWave save files that open at the failure.

A GTKWave save file (.gtkw) is plain text: which VCD to load, where the view starts,
the zoom, the marker (the vertical cursor) and the list of traces to show.
"""

from __future__ import annotations

import math
import shutil
from pathlib import Path

from vcdvcd import VCDVCD

from wavewhy.models import CycleTable, Diagnosis
from wavewhy.waveform import _pick_signals

CYCLES_BEFORE = 6  # cycles of context to the left of the marker
VIEW_PIXELS = 900  # rough width of the wave pane at the default window size
MAX_TRACES = 10


def save_waves(
    out_dir: Path, dut_vcd: Path, ref_vcd: Path, clock: str, d: Diagnosis, cycles: CycleTable
) -> list[str]:
    """Copy both VCDs into `out_dir`, write a .gtkw for each, return the commands to open them."""
    out_dir.mkdir(parents=True, exist_ok=True)
    cmds = []
    for label, src in (("dut", dut_vcd), ("ref", ref_vcd)):
        vcd = out_dir / f"{label}.vcd"
        shutil.copyfile(src, vcd)
        if d.mismatch is None:
            cmds.append(f'gtkwave "{vcd}"')
            continue
        save = out_dir / f"{label}.gtkw"
        save.write_text(save_file(vcd, _wanted(clock, d), d.mismatch.cycle, cycles), "utf-8")
        cmds.append(f'gtkwave "{vcd}" "{save}"')
    return cmds


def _wanted(clock: str, d: Diagnosis) -> list[str]:
    """Clock, then the mismatched signals, then the signals the top suspects drive."""
    names = [clock] + [s.name for s in d.mismatch.signals] + [s.signal for s in d.suspects]
    return list(dict.fromkeys(names))[:MAX_TRACES]


def save_file(vcd: Path, signals: list[str], cycle: int, cycles: CycleTable) -> str:
    """Text of a .gtkw that shows `signals` with the marker at sample `cycle`."""
    full = _pick_signals(VCDVCD(str(vcd), only_sigs=True).signals)
    times = cycles.times
    period = times[1] - times[0] if len(times) > 1 else 10
    marker = times[cycle]
    start = max(0, times[max(0, cycle - CYCLES_BEFORE)] - period)
    end = marker + 2 * period
    # GTKWave shows 2**(-zoom) time units per pixel.
    zoom = -math.log2(max(end - start, 1) / VIEW_PIXELS)
    lines = [
        "[*] written by wavewhy: marker = first mismatch",
        f'[dumpfile] "{vcd}"',
        f"[timestart] {start}",
        "[size] 1200 600",
        f"*{zoom:.6f} {marker}" + " -1" * 26,
    ]
    for name in signals:
        if name not in full:
            continue
        lines.append("@24" if "[" in full[name] else "@28")  # decimal for vectors, binary for 1-bit
        lines.append(full[name])
    return "\n".join(lines) + "\n"
