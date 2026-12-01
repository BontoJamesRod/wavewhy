"""Build a review sheet for the explanation-quality rubric (docs/EVALUATION.md section 2).

Samples valid mutants from a results JSON, rebuilds each diagnosis (LLM answers come from
the on-disk cache, so this is fast once run_eval.py has run), and writes a Markdown sheet
with the true bug, the evidence and the model's explanation, plus blank rubric scores
for a human to fill in.

    uv run python eval/review.py eval/results/2026-12-01_ollama-qwen2.5-coder-7b.json -n 20
"""

from __future__ import annotations

import argparse
import json
import random
import re
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).parent))

from mutate import mutants  # noqa: E402

from wavewhy.pipeline import diagnose  # noqa: E402

RUBRIC = """\
| Criterion | 0 | 1 | 2 | Score |
|---|---|---|---|---|
| Correct cause | wrong | partly | exactly | |
| Grounded (cites real cycles/values) | no | some | yes | |
| Educational (explains the concept) | no | somewhat | clearly | |
"""


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("results", type=Path, help="eval/results/<date>_<model>[_suite].json")
    ap.add_argument("-n", type=int, default=20, help="how many to sample")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--out", type=Path, default=None)
    args = ap.parse_args()

    stem = args.results.stem  # <date>_<model-slug>[_unranked][_holdout]
    suite = "holdout" if stem.endswith("_holdout") else "designs"
    model_slug = stem.split("_", 1)[1].removesuffix("_holdout").removesuffix("_unranked")
    provider, _, model = model_slug.partition("-")
    llm = f"{provider}:{model}" if model else "none"
    if llm == "none":
        sys.exit("This results file has no LLM answers to review.")
    # The slug replaced ':' with '-'; recover it for ollama tags like qwen2.5-coder:7b.
    llm = re.sub(r"-(\d+(?:\.\d+)?b)$", r":\1", llm)

    rows = [r for r in json.loads(args.results.read_text()) if r["status"] == "valid"]
    random.Random(args.seed).shuffle(rows)
    rows = rows[: args.n]

    out = [
        f"# Explanation review — `{llm}`, suite `{suite}`",
        "",
        f"{len(rows)} random valid bugs (seed {args.seed}). Fill in each Score column.",
        "",
    ]
    for i, r in enumerate(rows, 1):
        design = ROOT / "eval" / suite / r["design"]
        # Match on content, not id: results written before ids were stable have other ids.
        key = (r["mtype"], r["line"], r["mutated"])
        m = next(x for x in mutants(design / "ref.v") if (x.mtype, x.line, x.mutated) == key)
        top = re.search(r"\bmodule\s+(\w+)", (design / "ref.v").read_text()).group(1)
        dut = Path(tempfile.mkdtemp(prefix="wavewhy_review_")) / "dut.v"
        dut.write_text(m.text)
        d = diagnose(dut, design / "ref.v", design / "tb.v", top, llm=llm)
        e = d.explanation
        mm = d.mismatch
        out += [
            f"## {i}. `{r['design']}` {r['mtype']} — true bug on line {m.line}",
            "",
            f"- **Original:** `{m.original}`",
            f"- **Mutated:** `{m.mutated}`",
            f"- **First mismatch:** cycle {mm.cycle}: "
            + ", ".join(f"`{s.name}` expected `{s.expected}` got `{s.actual}`" for s in mm.signals),
            "- **Top suspects:** " + ", ".join(f"L{s.line}" for s in d.suspects[:3]),
            f"- **LLM root cause:** {e.root_cause_line if e else '(none)'}"
            + (" ✓" if r.get("llm_correct") else " ✗"),
            "",
        ]
        if e:
            out += [
                _quote("What went wrong", e.what_went_wrong),
                ">",
                _quote("Why", e.why),
                ">",
                _quote("Suggested fix", e.suggested_fix),
                "",
            ]
        out += [RUBRIC, ""]

    dest = args.out or args.results.with_name(f"{stem}_review.md")
    dest.write_text("\n".join(out), encoding="utf-8")
    print(f"Wrote {dest}")


def _quote(label: str, text: str) -> str:
    """A Markdown blockquote of the model's text. Every line is quoted and an unclosed
    ``` fence is closed, so one answer cannot swallow the rest of the sheet."""
    if text.count("```") % 2:
        text += "\n```"
    return "\n".join(f"> {ln}" for ln in f"**{label}:** {text}".splitlines())


if __name__ == "__main__":
    main()
