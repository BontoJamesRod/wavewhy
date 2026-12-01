"""Tests for eval/misses.py: list ranking misses and rebuild one mutant to debug it."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "eval"))
from misses import misses, rebuild  # noqa: E402

ROWS = [
    {"design": "traffic", "mutant": "M1_L14_aaaa", "mtype": "M1", "line": 14, "status": "valid",
     "rank": 1},
    {"design": "traffic", "mutant": "M3_L13_bbbb", "mtype": "M3", "line": 13, "status": "valid",
     "rank": 3},
    {"design": "alu", "mutant": "M5_L9_cccc", "mtype": "M5", "line": 9, "status": "valid",
     "rank": None},
    {"design": "alu", "mutant": "M5_L14_dddd", "mtype": "M5", "line": 14, "status": "equivalent",
     "rank": None},
]  # fmt: skip


def test_misses_are_valid_rows_not_ranked_first_worst_first():
    # Not found at all (rank None) is worse than rank 3; rank 1 and equivalents are not misses.
    assert [r["mutant"] for r in misses(ROWS)] == ["M5_L9_cccc", "M3_L13_bbbb"]


def test_rebuild_writes_the_exact_mutant(tmp_path):
    from mutate import mutants

    design = ROOT / "eval" / "designs" / "traffic"
    m = mutants(design / "ref.v")[5]
    dut = rebuild(design, m.id, tmp_path)
    text = dut.read_text()
    assert text == m.text
    assert text.splitlines()[m.line - 1].strip().startswith(m.mutated.strip()[:10])
