"""The evidence packet is the LLM prompt *and* its cache key (wavewhy/llm/base.py).

A field added to Mismatch for display must not leak into it: that would silently change
every prompt, invalidate every cached answer, and make LLM eval runs incomparable.
"""

from pathlib import Path

from wavewhy.evidence import build_evidence
from wavewhy.models import CycleTable, Mismatch, SignalMismatch

FIX = Path(__file__).parent / "fixtures" / "tracer_mix.v"


def test_mismatch_in_the_packet_has_only_the_diagnostic_fields():
    table = CycleTable(values=[{"q": "0"}, {"q": "1"}], times=[10, 20], seconds_per_tick=1e-9)
    m = Mismatch(cycle=1, time=20, signals=[SignalMismatch("q", "0", "1")], seconds_per_tick=1e-9)
    ev = build_evidence("top", FIX, m, [], table, table, window=1)
    assert set(ev["mismatch"]) == {
        "cycle",
        "time",
        "signals",
        "first_internal_divergence",
        "first_internal_divergence_cycle",
    }
