"""Orchestrates: runner -> waveform -> diff -> tracer -> evidence -> llm -> report."""

from __future__ import annotations

import re
import shutil
from pathlib import Path

from wavewhy import detect, diff, evidence, gtkwave, replay, runner, tracer, waveform
from wavewhy.models import Diagnosis
from wavewhy.source import read_source


class PipelineError(Exception):
    pass


def diagnose(
    dut: Path,
    ref: Path,
    tb: Path,
    top: str | None = None,
    clock: str | None = None,
    edge: str | None = None,
    outputs: list[str] | None = None,
    window: int = 8,
    llm: str = "none",
    waves: Path | None = None,
    extra: list[Path] | None = None,
) -> Diagnosis:
    """Run the whole pipeline. `top`, `clock` and `edge` are guessed from the reference
    when None. With `waves`, both VCDs and GTKWave save files are kept in that folder.
    `extra` files (shared submodules) are compiled with both designs; only `dut` is traced."""
    missing = runner.check_tools()
    if missing:
        raise PipelineError(f"Missing tools on PATH: {', '.join(missing)}. See docs/SETUP.md")

    notes: list[str] = []
    if top is None:
        try:
            top = detect.find_top(ref)
        except ValueError as e:
            raise PipelineError(str(e)) from e
        notes.append(f"top module: '{top}' (auto-detected; --top to override)")
    if clock is None or edge is None:
        found = detect.find_clock(ref)
        if clock is None:
            clock = found[0] if found else "clk"
        if edge is None:
            edge = found[1] if found and found[0] == clock else "pos"
        notes.append(f"clock: {edge}edge {clock} (auto-detected; --clock/--edge to override)")

    for label, path in (("DUT", dut), ("reference", ref)):
        if not re.search(rf"\bmodule\s+{re.escape(top)}\b", read_source(path)):
            raise PipelineError(
                f"No module named '{top}' in the {label} ({path.name}). Check --top."
            )

    # 1. Simulate
    shared = tuple(extra or ())
    dut_sim = runner.simulate(dut, tb, extra=shared)
    if dut_sim.compile_errors:
        raise PipelineError(f"DUT failed to compile:\n{dut_sim.compile_errors}")
    if dut_sim.timed_out:
        raise PipelineError("DUT simulation timed out (missing $finish?)")
    ref_sim = runner.simulate(ref, tb, extra=shared)
    if not ref_sim.ok:
        _drop(dut_sim, ref_sim)
    if ref_sim.compile_errors:
        raise PipelineError(f"Reference failed to compile:\n{ref_sim.compile_errors}")
    if ref_sim.timed_out:
        raise PipelineError("Reference simulation timed out (missing $finish?)")
    if not (dut_sim.ok and ref_sim.ok):
        _drop(dut_sim, ref_sim)
        raise PipelineError(
            "Simulation produced no VCD. Does the testbench call $dumpfile/$dumpvars?"
        )

    try:  # the runner's temp dirs are only needed until the VCDs are loaded (or kept)
        dut_cycles = waveform.load_cycles(dut_sim.vcd_path, clock, edge)
        ref_cycles = waveform.load_cycles(ref_sim.vcd_path, clock, edge)
        result = _analyse(dut, ref, top, outputs, window, llm, notes, dut_cycles, ref_cycles)
        if waves is not None:
            try:
                result.gtkwave = gtkwave.save_waves(
                    waves, dut_sim.vcd_path, ref_sim.vcd_path, clock, result, dut_cycles
                )
            except OSError as e:
                result.notes.append(f"could not save waveforms to {waves}: {e}")
        return result
    except ValueError as e:
        raise PipelineError(str(e)) from e
    finally:
        _drop(dut_sim, ref_sim)


def _drop(*sims) -> None:
    """Delete the runner's temp dirs (failed runs have already cleaned up after themselves)."""
    for sim in sims:
        if sim.vcd_path is not None:
            shutil.rmtree(sim.vcd_path.parent, ignore_errors=True)


def _analyse(dut, ref, top, outputs, window, llm, notes, dut_cycles, ref_cycles) -> Diagnosis:
    """Stages 3-6 on the sampled waveforms: diff, trace, replay, evidence, explain."""
    # 3. Diff
    outs = outputs or tracer.output_ports(ref, top)
    if not outputs:
        if outs:
            notes.append(f"comparing output ports of '{top}': {', '.join(outs)}")
        else:
            notes.append(f"no output ports found for '{top}'; comparing every signal")
    mismatch = diff.first_mismatch(dut_cycles, ref_cycles, outs)
    if mismatch is None:
        return Diagnosis(mismatch=None, notes=notes)

    # 4. Trace
    # Trace from the output; the earliest internal divergence (if it is in the cone)
    # gets a ranking bonus instead of replacing the starting point.
    sig = mismatch.signals[0].name
    try:
        suspects = tracer.find_suspects(
            dut, sig, internal_divergence=mismatch.first_internal_divergence
        )
    except Exception as e:  # parser hiccup on an unusual construct: degrade, don't die
        suspects = tracer.fallback_suspects(dut, sig)
        notes.append(f"tracer failed ({e}); using fallback (lines mentioning the signal)")
    else:
        try:  # re-rank with the waveforms (golden-state replay)
            suspects = replay.rerank(dut, suspects, mismatch, dut_cycles, ref_cycles)
        except Exception as e:
            notes.append(f"waveform replay skipped ({e})")

    # 5. Evidence
    ev = evidence.build_evidence(top, dut, mismatch, suspects, dut_cycles, ref_cycles, window)

    # 6. Explain
    explanation = None
    if llm != "none":
        from wavewhy.llm import LLMError, explain

        try:
            explanation = explain(ev, llm)
        except LLMError as e:
            notes.append(f"LLM explanation skipped: {e}")

    return Diagnosis(
        mismatch=mismatch, suspects=suspects, evidence=ev, explanation=explanation, notes=notes
    )
