"""Tests for the LLM layer: prompt rendering, parsing, caching. No network."""

import pytest

from wavewhy.llm import LLMError, get_provider, parse_answer, render_prompt
from wavewhy.llm import base as llm_base
from wavewhy.llm.base import LLMProvider

SUSPECTS = [{"file": "counter.v", "line": 23}, {"file": "counter.v", "line": 25}]

GOOD = """ROOT_CAUSE_LINE: counter.v:23
WHAT_WENT_WRONG: At cycle 12 count was 4 but 5 was expected.
It stayed in reset.
WHY: Active-low vs active-high reset.
SUGGESTED_FIX: if (reset) count <= 0;
CONFIDENCE: High
"""


def test_parse_well_formed_answer():
    e = parse_answer(GOOD, SUSPECTS)
    assert e.root_cause_line == "counter.v:23"
    assert "It stayed in reset." in e.what_went_wrong  # multi-line values kept
    assert e.confidence == "high"
    assert e.suggested_fix == "if (reset) count <= 0;"


def test_parse_tolerates_markdown_decoration():
    e = parse_answer(GOOD.replace("ROOT_CAUSE_LINE:", "**ROOT_CAUSE_LINE:**"), SUSPECTS)
    assert e.root_cause_line == "counter.v:23"


def test_root_cause_outside_suspects_becomes_uncertain():
    e = parse_answer(GOOD.replace("counter.v:23", "counter.v:99"), SUSPECTS)
    assert e.root_cause_line == "UNCERTAIN"


def test_unparseable_output_keeps_raw():
    e = parse_answer("I think the reset is wrong.", SUSPECTS)
    assert e.root_cause_line == "UNCERTAIN" and e.raw.startswith("I think")


def test_render_prompt_inserts_evidence():
    system, user = render_prompt({"design": {"top": "counter"}})
    assert "EVIDENCE PACKET" in user and '"top": "counter"' in user
    assert "UNCERTAIN" in system and "# User" not in system


def test_provider_specs():
    assert get_provider("ollama:qwen2.5-coder:3b").model == "qwen2.5-coder:3b"
    assert get_provider("anthropic").model == "claude-opus-5-5"
    with pytest.raises(LLMError):
        get_provider("ollama")
    with pytest.raises(LLMError):
        get_provider("gpt:4")


def test_cache_avoids_second_call(tmp_path, monkeypatch):
    monkeypatch.setattr(llm_base, "CACHE_DIR", tmp_path)

    class Counting(LLMProvider):
        name = "fake"
        calls = 0

        def _complete(self, system, user):
            Counting.calls += 1
            return "answer"

    p = Counting()
    assert p.complete("s", "u") == p.complete("s", "u") == "answer"
    assert Counting.calls == 1
