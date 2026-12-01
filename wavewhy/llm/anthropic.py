"""Cloud provider: Claude through the official Anthropic SDK.

Credentials come from the environment (ANTHROPIC_API_KEY, or an `ant auth login` profile).
Never put a key in code.
"""

from __future__ import annotations

from wavewhy.llm.base import LLMError, LLMProvider

DEFAULT_MODEL = "claude-opus-5-5"
MAX_TOKENS = 16000
EFFORT = "medium"  # the answer is short; raise to "high" if explanations look shallow


class AnthropicProvider(LLMProvider):
    def __init__(self, model: str = DEFAULT_MODEL) -> None:
        self.model = model
        self.name = f"anthropic:{model}"

    def _complete(self, system: str, user: str) -> str:
        try:
            import anthropic
        except ImportError as e:
            raise LLMError("anthropic SDK missing. Run: uv sync --all-extras") from e

        client = anthropic.Anthropic()
        try:
            # Current models reject `temperature`; effort is the knob instead.
            # Server-side fallback: if a safety classifier declines, the API retries
            # the same request on a fallback model inside this call.
            response = client.beta.messages.create(
                model=self.model,
                max_tokens=MAX_TOKENS,
                system=system,
                messages=[{"role": "user", "content": user}],
                output_config={"effort": EFFORT},
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
            )
        except anthropic.AuthenticationError as e:
            raise LLMError("Anthropic credentials missing or invalid (ANTHROPIC_API_KEY)") from e
        except anthropic.NotFoundError as e:
            raise LLMError(f"Unknown Anthropic model '{self.model}'") from e
        except anthropic.RateLimitError as e:
            raise LLMError("Anthropic rate limit hit; try again shortly") from e
        except anthropic.APIStatusError as e:
            raise LLMError(f"Anthropic API error {e.status_code}: {e.message}") from e
        except anthropic.APIConnectionError as e:
            raise LLMError("cannot reach the Anthropic API (network)") from e

        if response.stop_reason == "refusal":
            raise LLMError("the model declined to answer")
        text = "".join(b.text for b in response.content if b.type == "text")
        if not text:
            raise LLMError(f"empty answer (stop_reason={response.stop_reason})")
        return text
