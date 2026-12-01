"""List the ranking misses in an eval results file, and rebuild one mutant to debug it.

    uv run python eval/misses.py eval/results/2026-12-01_none.json
    uv run python eval/misses.py eval/results/2026-12-01_none.json M3_L13_1a2b --out tmp/m

The second form writes the mutated design to <out>/dut.v and prints the `wavewhy diagnose`
command that reproduces the miss (with --waves, so you can open it in GTKWave).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from mutate import mutants

ROOT = Path(__file__).resolve().parents[1]
SUITES = (ROOT / "eval" / "designs", ROOT / "eval" / "holdout")


def misses(rows: list[dict]) -> list[dict]:
    """Valid mutants whose true line was not ranked first; not-found first, then by rank."""
    bad = [r for r in rows if r["status"] == "valid" and r["rank"] != 1]
    return sorted(bad, key=lambda r: (r["rank"] is not None, r["rank"] or 0))


def rebuild(design: Path, mutant_id: str, out: Path) -> Path:
    """Write mutant `mutant_id` of `design` to out/dut.v and return that path."""
    for m in mutants(design / "ref.v"):
        if m.id == mutant_id:
            out.mkdir(parents=True, exist_ok=True)
            dut = out / "dut.v"
            dut.write_text(m.text)
            return dut
    raise KeyError(f"no mutant {mutant_id} in {design.name}")


def _design_dir(name: str) -> Path:
    for suite in SUITES:
        if (suite / name / "ref.v").exists():
            return suite / name
    raise KeyError(f"no design named {name}")


def main() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("results", type=Path, help="eval/results/<date>_<model>[_holdout].json")
    ap.add_argument("mutant", nargs="?", help="mutant id to rebuild, e.g. M3_L13_1a2b")
    ap.add_argument("--out", type=Path, default=Path("tmp_mutant"), help="folder for dut.v")
    args = ap.parse_args()
    rows = json.loads(args.results.read_text(encoding="utf-8"))

    if args.mutant is None:
        bad = misses(rows)
        valid = sum(r["status"] == "valid" for r in rows)
        print(f"{len(bad)} misses out of {valid} valid mutants (worst first)\n")
        for r in bad:
            rank = "not found" if r["rank"] is None else f"rank {r['rank']}"
            print(f"  {r['design']:14} {r['mutant']:14} {rank:10} {r['original']!r} -> "
                  f"{r['mutated']!r}")  # fmt: skip
        return

    row = next((r for r in rows if r["mutant"] == args.mutant), None)
    if row is None:
        sys.exit(f"{args.mutant} is not in {args.results.name}")
    design = _design_dir(row["design"])
    dut = rebuild(design, args.mutant, args.out)
    print(f"Wrote {dut}  (bug on line {row['line']}: {row['mutated']!r})")
    print("Reproduce with:")
    print(f"  uv run wavewhy diagnose --dut {dut} --ref {design / 'ref.v'} "
          f"--tb {design / 'tb.v'} --waves {args.out / 'waves'}")  # fmt: skip


if __name__ == "__main__":
    main()
