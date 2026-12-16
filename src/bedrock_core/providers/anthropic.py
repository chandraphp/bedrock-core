from __future__ import annotations

import os
from typing import Any

from ..adapter import Adapter
from ..pricing import estimate_cost


class AnthropicProvider(Adapter):
    """Real provider adapter for Claude models.

    Requires: pip install "bedrock-core[anthropic]"  and an ANTHROPIC_API_KEY.
    Cost estimation uses the shared per-model table in pricing.py.
    """

    name = "anthropic"

    def __init__(self, model: str = "claude-sonnet-4-6", api_key: str | None = None):
        self.model = model
        self.api_key = api_key or os.environ.get("ANTHROPIC_API_KEY")
        if not self.api_key:
            raise RuntimeError(
                "AnthropicProvider requires an ANTHROPIC_API_KEY environment variable "
                "or an explicit api_key argument."
            )
        try:
            import anthropic  # noqa: F401
        except ImportError as exc:
            raise ImportError(
                "AnthropicProvider requires the 'anthropic' package. "
                "Install with: pip install \"bedrock-core[anthropic]\""
            ) from exc

    def complete(self, prompt: str, **kwargs: Any) -> tuple[str, dict[str, Any]]:
        import anthropic

        client = anthropic.Anthropic(api_key=self.api_key)
        response = client.messages.create(
            model=self.model,
            max_tokens=kwargs.get("max_tokens", 1000),
            messages=[{"role": "user", "content": prompt}],
        )
        text = "".join(
            block.text for block in response.content if getattr(block, "type", None) == "text"
        )
        usage = {
            "prompt_tokens": response.usage.input_tokens,
            "completion_tokens": response.usage.output_tokens,
        }
        return text, usage

    def estimate_cost(self, usage: dict[str, Any]) -> dict[str, Any]:
        return estimate_cost(self.model, usage)
