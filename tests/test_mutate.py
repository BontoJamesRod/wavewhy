"""Tests for eval/mutate.py: the benchmark's ground truth must be exact."""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "eval"))
from mutate import mutants  # noqa: E402

SUITES = sorted((ROOT / "eval" / "designs").glob("*/ref.v")) + sorted(
    (ROOT / "eval" / "holdout").glob("*/ref.v")
)


@pytest.mark.parametrize("ref", SUITES, ids=lambda p: p.parent.name)
def test_every_mutant_changes_exactly_the_reported_line(ref):
    original = ref.read_text().splitlines()
    ms = mutants(ref)
    assert ms, "every design should yield mutants"
    for m in ms:
        lines = m.text.splitlines()
        assert len(lines) == len(original), m.id  # line numbers stay valid
        changed = [i + 1 for i, (a, b) in enumerate(zip(original, lines, strict=True)) if a != b]
        assert changed == [m.line], (m.id, changed)


def test_mutants_are_unique_and_deterministic():
    ref = ROOT / "eval" / "designs" / "counter_mod10" / "ref.v"
    a, b = mutants(ref), mutants(ref)
    assert [m.text for m in a] == [m.text for m in b]
    assert len({m.text for m in a}) == len(a)
    # ids must not depend on the process (Python's str hash() is randomised per run)
    digest = __import__("hashlib").sha1(a[0].mutated.encode()).hexdigest()[:4]
    assert a[0].id == f"{a[0].mtype}_L{a[0].line}_{digest}"


def test_mutation_types_cover_the_plan():
    kinds = {m.mtype for ref in SUITES for m in mutants(ref)}
    assert {"M1", "M2", "M3", "M4", "M5", "M6", "M7", "M8", "M9"} <= kinds


def test_specific_mutations():
    ref = ROOT / "eval" / "designs" / "counter_mod10" / "ref.v"
    got = {(m.mtype, m.mutated) for m in mutants(ref)}
    assert ("M4", "if (!(rst))") in got  # reset polarity
    assert ("M2", "if (count == 4'd8)") in got  # off-by-one
    assert ("M5", "count = count + 4'd1;") in got  # blocking
    assert ("M1", "count <= count - 4'd1;") in got  # operator swap
