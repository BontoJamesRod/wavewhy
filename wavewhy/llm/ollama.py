"""Local models through the Ollama HTTP API (https://github.com/ollama/ollama/blob/main/docs/api.md)."""

from __future__ import annotations

import os

import httpx

from wavewhy.llm.base import LLMError, LLMProvider

DEFAULT_HOST = "http://localhost:11434"
TIMEOUT_S = 600  # small GPUs can take minutes on a long evidence packet


def installed_models(host: str | None = None, timeout_s: float = 2.0) -> list[str] | None:
    """Model names the Ollama server has pulled, or None if it is not reachable."""
    base = (host or os.environ.get("OLLAMA_HOST") or DEFAULT_HOST).rstrip("/")
    if not base.startswith("http"):
        base = "http://" + base
    try:
        r = httpx.get(f"{base}/api/tags", timeout=timeout_s)
        r.raise_for_status()
        return [m["name"] for m in r.json().get("models", [])]
    except (httpx.HTTPError, ValueError, KeyError):
        return None


class OllamaProvider(LLMProvider):
    def __init__(self, model: str, host: str | None = None) -> None:
        self.model = model
        self.host = (host or os.environ.get("OLLAMA_HOST") or DEFAULT_HOST).rstrip("/")
        if not self.host.startswith("http"):
            self.host = "http://" + self.host
        self.name = f"ollama:{model}"

    def _complete(self, system: str, user: str) -> str:
        body = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "stream": False,
            "options": {"temperature": 0},  # deterministic-ish, so eval runs repeat
        }
        try:
            r = httpx.post(f"{self.host}/api/chat", json=body, timeout=TIMEOUT_S)
        except httpx.HTTPError as e:
            raise LLMError(f"cannot reach Ollama at {self.host} ({e}). Is it running?") from e
        if r.status_code == 404:
            raise LLMError(f"Ollama has no model '{self.model}'. Run: ollama pull {self.model}")
        if r.status_code != 200:
            raise LLMError(f"Ollama returned {r.status_code}: {r.text[:200]}")
        return r.json()["message"]["content"]
