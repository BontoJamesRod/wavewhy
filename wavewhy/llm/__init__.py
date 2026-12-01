"""LLM explainer. MVP Week 5. See docs/ARCHITECTURE.md section 3.7.

Flow: evidence packet -> prompt (prompts/explain.md) -> provider -> parse -> Explanation.
The LLM only EXPLAINS: its root cause must be one of the given suspects, or UNCERTAIN.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from wavewhy.llm.base import LLMError, LLMProvider
from wavewhy.models import Explanation

__all__ = ["LLMError", "explain", "get_provider", "parse_answer", "render_prompt"]

PROMPT_DIR = Path(__file__).parent / "prompts"
FIELDS = ("ROOT_CAUSE_LINE", "WHAT_WENT_WRONG", "WHY", "SUGGESTED_FIX", "CONFIDENCE")


def get_provider(llm_spec: str) -> LLMProvider:
    """'ollama:<model>' | 'anthropic[:<model>]' -> provider instance."""
    kind, _, model = llm_spec.partition(":")
    if kind == "ollama":
        if not model:
            raise LLMError("ollama needs a model name, e.g. --llm ollama:qwen2.5-coder:3b")
        from wavewhy.llm.ollama import OllamaProvider

        return OllamaProvider(model)
    if kind == "anthropic":
        from wavewhy.llm.anthropic import DEFAULT_MODEL, AnthropicProvider

        return AnthropicProvider(model or DEFAULT_MODEL)
    raise LLMError(f"Unknown LLM provider '{kind}'. Use ollama:<model> or anthropic:<model>.")


def render_prompt(evidence: dict, template: str = "explain") -> tuple[str, str]:
    """Split the template into (system, user) and insert the evidence JSON."""
    text = (PROMPT_DIR / f"{template}.md").read_text(encoding="utf-8")
    system, sep, user = text.partition("# User")
    if not sep:
        raise LLMError(f"Prompt template {template}.md has no '# User' section")
    system = system.split("# System", 1)[-1].strip()
    # sort_keys keeps the prompt byte-identical for identical evidence (cache hits).
    payload = json.dumps(evidence, indent=1, sort_keys=True)
    return system, user.strip().replace("{evidence_json}", payload)


def parse_answer(raw: str, suspects: list[dict] | None = None) -> Explanation:
    """Parse the KEY: value format. Unparseable output keeps `raw` and says so."""
    found: dict[str, str] = {}
    pattern = re.compile(
        r"^\W*(" + "|".join(FIELDS) + r")\W*:\s*(.*?)(?=^\W*(?:" + "|".join(FIELDS) + r")\W*:|\Z)",
        re.MULTILINE | re.DOTALL,
    )
    for key, value in pattern.findall(raw):
        found.setdefault(key, value.strip())

    root = _check_root_cause(found.get("ROOT_CAUSE_LINE", ""), suspects)
    confidence = found.get("CONFIDENCE", "").lower().split()[0] if found.get("CONFIDENCE") else ""
    if confidence not in ("low", "medium", "high"):
        confidence = "low"
    if not found:
        return Explanation("UNCERTAIN", "(could not parse model output)", "", "", "low", raw)
    return Explanation(
        root_cause_line=root,
        what_went_wrong=found.get("WHAT_WENT_WRONG", ""),
        why=found.get("WHY", ""),
        suggested_fix=found.get("SUGGESTED_FIX", ""),
        confidence=confidence,
        raw=raw,
    )


def _check_root_cause(answer: str, suspects: list[dict] | None) -> str:
    """Accept only a listed suspect ('file:line', matched by file NAME + line) or UNCERTAIN."""
    answer = answer.strip().strip("`*")
    m = re.search(r"([\w.\-]+\.s?v)\s*:\s*(\d+)", answer)
    if not m:
        return "UNCERTAIN"
    name, line = m.group(1), int(m.group(2))
    if suspects is None:
        return f"{name}:{line}"
    for s in suspects:
        if Path(s["file"]).name == name and s["line"] == line:
            return f"{name}:{line}"
    return "UNCERTAIN"  # model picked a line the tools did not flag


def explain(evidence: dict, llm_spec: str) -> Explanation:
    provider = get_provider(llm_spec)
    system, user = render_prompt(evidence)
    raw = provider.complete(system, user)
    return parse_answer(raw, evidence.get("suspects"))
