"""Every example in examples/ is diagnosed with its true bug line ranked first.

The true line is read from each BUG.md (`**File/line:** dut.v:<n>`), so the table in
examples/README.md cannot silently go stale.
"""

import re
import shutil
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = sorted(p for p in (ROOT / "examples").iterdir() if (p / "dut.v").exists())
pytestmark = pytest.mark.skipif(shutil.which("iverilog") is None, reason="iverilog not installed")


@pytest.mark.parametrize("example", EXAMPLES, ids=lambda p: p.name)
def test_example_bug_is_ranked_first(example):
    from wavewhy.pipeline import diagnose

    line = int(re.search(r"\*\*File/line:\*\* dut\.v:(\d+)", (example / "BUG.md").read_text(
        encoding="utf-8")).group(1))  # fmt: skip
    ref, dut = (example / "ref.v").read_text().splitlines(), (example / "dut.v").read_text()
    assert dut.splitlines()[line - 1] != ref[line - 1]  # BUG.md points at the changed line
    d = diagnose(example / "dut.v", example / "ref.v", example / "tb.v")
    assert d.mismatch is not None
    assert d.suspects[0].line == line, [s.line for s in d.suspects[:5]]


def test_there_are_five_examples():
    assert len(EXAMPLES) == 5
