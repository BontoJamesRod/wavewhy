"""Provider interface + disk cache. All LLM calls go through here."""

from __future__ import annotations

import hashlib
import json
from abc import ABC, abstractmethod
from pathlib import Path

CACHE_DIR = Path(".wavewhy_cache")


class LLMError(Exception):
    """Provider unreachable, misconfigured, or refused. The pipeline reports it as a note."""


class LLMProvider(ABC):
    name: str = "base"

    @abstractmethod
    def _complete(self, system: str, user: str) -> str: ...

    def complete(self, system: str, user: str) -> str:
        """Cached completion, keyed by provider + prompt hash (saves money during eval)."""
        key = hashlib.sha256(json.dumps([self.name, system, user]).encode()).hexdigest()
        path = CACHE_DIR / f"{key}.txt"
        if path.exists():
            return path.read_text(encoding="utf-8")
        out = self._complete(system, user)
        CACHE_DIR.mkdir(exist_ok=True)
        path.write_text(out, encoding="utf-8")
        return out
