from __future__ import annotations

from typing import Any

from ..adapter import Adapter


class BedrockProvider(Adapter):
    """AWS Bedrock provider using the bedrock-runtime Converse API.

    Requires: pip install "bedrock-core[bedrock]" and AWS credentials
    configured through the standard boto3 credential chain.
    """

    name = "bedrock"

    def __init__(
        self,
        model: str,
        region_name: str | None = None,
        client: Any | None = None,
    ):
        self.model = model
        if client is not None:
            self._client = client
            return

        try:
            import boto3
        except ImportError as exc:
            raise ImportError(
                "BedrockProvider requires the 'boto3' package. "
                'Install with: pip install "bedrock-core[bedrock]"'
            ) from exc

        client_kwargs = {"region_name": region_name} if region_name else {}
        self._client = boto3.client("bedrock-runtime", **client_kwargs)

    def complete(self, prompt: str, **kwargs: Any) -> tuple[str, dict[str, Any]]:
        inference_config: dict[str, Any] = {
            "maxTokens": kwargs.get("max_tokens", 1000),
        }
        if "temperature" in kwargs:
            inference_config["temperature"] = kwargs["temperature"]
        if "top_p" in kwargs:
            inference_config["topP"] = kwargs["top_p"]
        if "stop" in kwargs:
            inference_config["stopSequences"] = kwargs["stop"]

        response = self._client.converse(
            modelId=self.model,
            messages=[{"role": "user", "content": [{"text": prompt}]}],
            inferenceConfig=inference_config,
        )
        content = response["output"]["message"]["content"]
        text = "".join(block["text"] for block in content if "text" in block)
        usage = {
            "prompt_tokens": response["usage"]["inputTokens"],
            "completion_tokens": response["usage"]["outputTokens"],
        }
        return text, usage
