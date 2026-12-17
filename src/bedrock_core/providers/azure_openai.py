from __future__ import annotations

import os
from typing import Any

from ..adapter import Adapter
from .openai import _complete


class AzureOpenAIProvider(Adapter):
    """Azure OpenAI chat adapter using the optional OpenAI SDK."""

    name = "azure_openai"

    def __init__(
        self,
        deployment: str,
        endpoint: str | None = None,
        api_version: str | None = None,
        api_key: str | None = None,
    ):
        self.deployment = deployment
        self.endpoint = endpoint or os.environ.get("AZURE_OPENAI_ENDPOINT")
        self.api_version = api_version or os.environ.get("OPENAI_API_VERSION")
        self.api_key = api_key or os.environ.get("AZURE_OPENAI_API_KEY")
        for value, name in (
            (self.deployment, "deployment"),
            (self.endpoint, "endpoint or AZURE_OPENAI_ENDPOINT"),
            (self.api_version, "api_version or OPENAI_API_VERSION"),
            (self.api_key, "api_key or AZURE_OPENAI_API_KEY"),
        ):
            if not value:
                raise ValueError(f"AzureOpenAIProvider requires {name}.")
        try:
            import openai  # noqa: F401
        except ImportError as exc:
            raise ImportError(
                "AzureOpenAIProvider requires the 'openai' package. "
                'Install with: pip install "bedrock-core[openai]"'
            ) from exc

    def complete(self, prompt: str, **kwargs: Any) -> tuple[str, dict[str, Any]]:
        import openai

        client = openai.AzureOpenAI(
            azure_endpoint=self.endpoint,
            api_version=self.api_version,
            api_key=self.api_key,
        )
        return _complete(client, self.deployment, prompt, **kwargs)

    def estimate_cost(self, usage: dict[str, Any]) -> dict[str, Any]:
        return {"usd": None, "note": "Azure OpenAI deployment pricing is not configured"}
