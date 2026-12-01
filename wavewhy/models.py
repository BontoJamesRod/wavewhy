"""Shared data contracts between pipeline stages.

Change these deliberately: every stage depends on them.
Signal values are always STRINGS (e.g. "0101", "x", "z") so x/z are preserved.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class SimResult:
    """Output of runner.simulate()."""

    ok: bool
    vcd_path: Path | None
    stdout: str = ""
    stderr: str = ""
    compile_errors: str = ""
    timed_out: bool = False


@dataclass
class CycleTable:
    """Signal values sampled once per clock cycle.

    values[cycle][signal_name] -> value string
    times[cycle] -> simulation time of the sample
    """

    values: list[dict[str, str]] = field(default_factory=list)
    times: list[int] = field(default_factory=list)
    # pre_edge[cycle]: values just BEFORE the active clock edge that precedes sample
    # `cycle`, i.e. what the flip-flops captured to produce it. Differs from
    # values[cycle-1] when the testbench changes an input between the sample and the edge.
    # None for a cycle with no active edge before it.
    pre_edge: list[dict[str, str] | None] = field(default_factory=list)
    # Seconds per VCD time unit ($timescale), e.g. 1e-12 for `timescale 1ns/1ps`.
    seconds_per_tick: float | None = None

    @property
    def num_cycles(self) -> int:
        return len(self.values)


@dataclass
class SignalMismatch:
    name: str
    expected: str
    actual: str


@dataclass
class Mismatch:
    """First point where DUT and reference disagree."""

    cycle: int
    time: int
    signals: list[SignalMismatch]
    first_internal_divergence: str | None = None
    first_internal_divergence_cycle: int | None = None
    seconds_per_tick: float | None = None  # to show `time` in ns/us (display only)


@dataclass
class Suspect:
    """A source line that might cause the mismatch."""

    file: str
    line: int
    code: str
    signal: str  # signal this line drives
    depth: int  # distance from the mismatched output in the cone (0 = drives it directly)
    score: float = 0.0
    reason: str = ""


@dataclass
class Explanation:
    root_cause_line: str  # "file:line" or "UNCERTAIN"
    what_went_wrong: str
    why: str
    suggested_fix: str
    confidence: str  # low | medium | high
    raw: str = ""


@dataclass
class Diagnosis:
    """Final result of the whole pipeline."""

    mismatch: Mismatch | None
    suspects: list[Suspect] = field(default_factory=list)
    evidence: dict | None = None
    explanation: Explanation | None = None
    notes: list[str] = field(default_factory=list)
    gtkwave: list[str] = field(default_factory=list)  # commands to open the saved waves
