"""BedrockProvider tests use a mocked boto3 client; no AWS access is required."""

import sys
from unittest.mock import MagicMock, patch

import pytest

from bedrock_core import App
from bedrock_core.providers.bedrock import BedrockProvider


def _mock_converse_response() -> dict:
    return {
        "output": {
            "message": {
                "content": [{"text": "Hello "}, {"text": "from Bedrock."}],
            },
        },
        "usage": {"inputTokens": 12, "outputTokens": 7},
    }


def test_bedrock_converse_completion_maps_options_and_usage():
    client = MagicMock()
    client.converse.return_value = _mock_converse_response()
    provider = BedrockProvider(model="provider.model-v1", client=client)

    text, usage = provider.complete(
        "Hi",
        max_tokens=64,
        temperature=0.25,
        top_p=0.8,
        stop=["END"],
    )

    assert text == "Hello from Bedrock."
    assert usage == {"prompt_tokens": 12, "completion_tokens": 7}
    client.converse.assert_called_once_with(
        modelId="provider.model-v1",
        messages=[{"role": "user", "content": [{"text": "Hi"}]}],
        inferenceConfig={
            "maxTokens": 64,
            "temperature": 0.25,
            "topP": 0.8,
            "stopSequences": ["END"],
        },
    )


def test_bedrock_provider_reports_usage_through_agent_metrics():
    client = MagicMock()
    client.converse.return_value = _mock_converse_response()

    result = App().agent(
        provider="bedrock",
        model="provider.model-v1",
        client=client,
    ).ask("Hi")

    assert result.output == "Hello from Bedrock."
    assert result.metrics()["tokens"] == {
        "prompt_tokens": 12,
        "completion_tokens": 7,
    }


def test_bedrock_provider_creates_runtime_client_for_region():
    boto3 = MagicMock()
    boto3.client.return_value = MagicMock()

    with patch.dict(sys.modules, {"boto3": boto3}):
        provider = BedrockProvider(model="provider.model-v1", region_name="us-west-2")

    boto3.client.assert_called_once_with("bedrock-runtime", region_name="us-west-2")
    assert provider._client is boto3.client.return_value


def test_bedrock_provider_explains_missing_optional_dependency():
    with (
        patch.dict(sys.modules, {"boto3": None}),
        pytest.raises(ImportError, match=r'bedrock-core\[bedrock\]'),
    ):
        BedrockProvider(model="provider.model-v1")
