"""Run WaveWhy on every mutant and score it (docs/EVALUATION.md).

    uv run python eval/run_eval.py                          # heuristics only (--model none)
    uv run python eval/run_eval.py --model ollama:qwen2.5-coder:3b --baseline --limit 40
    uv run python eval/run_eval.py --model anthropic:claude-opus-5-5 --baseline

Writes eval/results/<date>_<model>.json (every mutant) and .md (summary tables).
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import random
import re
import shutil
import sys
import tempfile
import time
from collections import defaultdict
from dataclasses import asdict, dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).parent))

from baseline import naive_diagnose  # noqa: E402
from mutate import Mutant, mutants  # noqa: E402

from wavewhy.llm import LLMError, explain  # noqa: E402
from wavewhy.pipeline import PipelineError, diagnose  # noqa: E402

DESIGNS = Path(__file__).parent / "designs"
RESULTS = Path(__file__).parent / "results"
MTYPES = [f"M{i}" for i in range(1, 10)]


@dataclass
class Row:
    design: str
    mutant: str
    mtype: str
    line: int
    original: str
    mutated: str
    status: str  # valid | equivalent | compile_error | error
    cycle: int | None = None
    rank: int | None = None  # 1-based rank of the true line among suspects
    n_suspects: int = 0
    llm_root: str | None = None
    llm_correct: bool | None = None
    baseline_root: str | None = None
    baseline_correct: bool | None = None
    seconds: float = 0.0
    note: str = ""


def unranked(evidence: dict) -> dict:
    """Ablation: same evidence, but suspects in source-line order with no scores.

    Tests whether the LLM reasons from the waveforms/replay notes or just copies #1.
    """
    ev = dict(evidence)
    ev["suspects"] = sorted(
        ({k: v for k, v in s.items() if k != "score"} for s in evidence["suspects"]),
        key=lambda s: s["line"],
    )
    return ev


def run_one(design: Path, m: Mutant, llm: str, baseline: bool, hide_rank: bool = False) -> Row:
    top = re.search(r"\bmodule\s+(\w+)", (design / "ref.v").read_text()).group(1)
    row = Row(design.name, m.id, m.mtype, m.line, m.original, m.mutated, "error")
    work = Path(tempfile.mkdtemp(prefix="wavewhy_eval_"))
    dut = work / "dut.v"
    dut.write_text(m.text)
    truth = f"dut.v:{m.line}"
    t0 = time.perf_counter()
    try:
        d = diagnose(dut, design / "ref.v", design / "tb.v", top, llm="none" if hide_rank else llm)
        if hide_rank and llm != "none" and d.evidence is not None:
            try:
                d.explanation = explain(unranked(d.evidence), llm)
            except LLMError as e:
                d.notes.append(f"LLM explanation skipped: {e}")
    except PipelineError as e:
        row.status = "compile_error" if "compile" in str(e) else "error"
        row.note = str(e).splitlines()[0][:120]
        shutil.rmtree(work, ignore_errors=True)
        return row
    row.seconds = round(time.perf_counter() - t0, 3)

    if d.mismatch is None:
        row.status = "equivalent"  # testbench cannot see this bug: excluded from scores
    else:
        row.status = "valid"
        row.cycle = d.mismatch.cycle
        row.n_suspects = len(d.suspects)
        for i, s in enumerate(d.suspects, start=1):
            if s.line == m.line:
                row.rank = i
                break
        if d.explanation:
            row.llm_root = d.explanation.root_cause_line
            row.llm_correct = row.llm_root == truth
        elif llm != "none":
            row.note = "; ".join(n for n in d.notes if "LLM" in n)
        if baseline and llm != "none":
            try:
                b = naive_diagnose(dut, llm)
                row.baseline_root = b.root_cause_line
                row.baseline_correct = b.root_cause_line == truth
            except LLMError as e:
                row.note += f" baseline: {e}"
    shutil.rmtree(work, ignore_errors=True)
    return row


def summarize(rows: list[Row], llm: str) -> str:
    valid = [r for r in rows if r.status == "valid"]
    counts = defaultdict(int)
    for r in rows:
        counts[r.status] += 1

    def pct(xs: list[bool]) -> str:
        return f"{100 * sum(xs) / len(xs):.0f}% ({sum(xs)}/{len(xs)})" if xs else "-"

    def metrics(rs: list[Row]) -> dict[str, str]:
        llm_rows = [r.llm_correct for r in rs if r.llm_correct is not None]
        base_rows = [r.baseline_correct for r in rs if r.baseline_correct is not None]
        return {
            "n": str(len(rs)),
            "in cone": pct([r.rank is not None for r in rs]),
            "top-1": pct([r.rank == 1 for r in rs]),
            "top-3": pct([r.rank is not None and r.rank <= 3 for r in rs]),
            "LLM top-1": pct(llm_rows),
            "naive LLM top-1": pct(base_rows),
            "s/diag": f"{sum(r.seconds for r in rs) / len(rs):.2f}" if rs else "-",
        }

    lines = [
        f"# WaveWhy eval: {dt.date.today()} — model `{llm}`",
        "",
        f"Mutants: {len(rows)} generated, **{counts['valid']} valid**, "
        f"{counts['equivalent']} equivalent (testbench can't see them), "
        f"{counts['compile_error']} non-compiling, {counts['error']} errors.",
        "Detection rate on valid mutants: 100% by construction "
        "(a mutant is valid when a mismatch was found).",
        "",
    ]

    def table(title: str, groups: dict[str, list[Row]]) -> None:
        cols = ["n", "in cone", "top-1", "top-3", "LLM top-1", "naive LLM top-1", "s/diag"]
        lines.extend([f"## {title}", "", "| | " + " | ".join(cols) + " |"])
        lines.append("|---" * (len(cols) + 1) + "|")
        for name, rs in groups.items():
            if rs:
                m = metrics(rs)
                lines.append(f"| {name} | " + " | ".join(m[c] for c in cols) + " |")
        lines.append("")

    table("Overall", {"all": valid})
    table("By mutation type", {t: [r for r in valid if r.mtype == t] for t in MTYPES})
    designs = sorted({r.design for r in valid})
    table("By design", {d: [r for r in valid if r.design == d] for d in designs})
    return "\n".join(lines)


def main() -> None:
    # Progress lines use ✓/✗; redirected output on Windows defaults to cp1252 and crashed.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--model", default="none", help="none | ollama:<model> | anthropic:<model>")
    ap.add_argument("--baseline", action="store_true", help="also run the naive LLM baseline")
    ap.add_argument("--limit", type=int, default=0, help="max mutants (sampled with --seed)")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--designs", default="", help="comma-separated subset of eval/designs")
    ap.add_argument(
        "--suite",
        default="designs",
        choices=["designs", "holdout"],
        help="designs = tuning set; holdout = never used for tuning (report it, don't tune on it)",
    )
    ap.add_argument(
        "--unranked",
        action="store_true",
        help="ablation: give the LLM suspects in line order without scores",
    )
    args = ap.parse_args()

    suite_dir = Path(__file__).parent / args.suite
    chosen = [d for d in sorted(suite_dir.iterdir()) if (d / "ref.v").exists()]
    if args.designs:
        keep = set(args.designs.split(","))
        chosen = [d for d in chosen if d.name in keep]
    jobs = [(d, m) for d in chosen for m in mutants(d / "ref.v")]
    random.Random(args.seed).shuffle(jobs)
    if args.limit:
        jobs = jobs[: args.limit]

    rows: list[Row] = []
    for i, (design, m) in enumerate(jobs, start=1):
        row = run_one(design, m, args.model, args.baseline, args.unranked)
        rows.append(row)
        mark = {"valid": f"rank={row.rank}", "equivalent": "equiv"}.get(row.status, row.status)
        llm = f" llm={'✓' if row.llm_correct else '✗'}" if row.llm_correct is not None else ""
        base = (
            f" naive={'✓' if row.baseline_correct else '✗'}"
            if row.baseline_correct is not None
            else ""
        )
        print(f"[{i}/{len(jobs)}] {design.name:14} {m.mtype} L{m.line:<3} {mark}{llm}{base}")

    RESULTS.mkdir(exist_ok=True)
    label = args.model + (" (unranked suspects)" if args.unranked else "")
    label += f" — suite `{args.suite}`" if args.suite != "designs" else ""
    stem = f"{dt.date.today()}_{re.sub(r'[^A-Za-z0-9.-]+', '-', args.model)}"
    stem += "_unranked" if args.unranked else ""
    stem += f"_{args.suite}" if args.suite != "designs" else ""
    (RESULTS / f"{stem}.json").write_text(json.dumps([asdict(r) for r in rows], indent=1))
    summary = summarize(rows, label)
    (RESULTS / f"{stem}.md").write_text(summary, encoding="utf-8")
    print("\n" + summary)
    print(f"\nSaved eval/results/{stem}.json and .md")


if __name__ == "__main__":
    main()
