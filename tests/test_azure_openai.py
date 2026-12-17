import sys
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from bedrock_core import App
from bedrock_core.providers.azure_openai import AzureOpenAIProvider
from bedrock_core.providers.openai import OpenAIProvider


@pytest.fixture
def sdk(monkeypatch):
    sdk = MagicMock()
    sdk.AzureOpenAI.return_value.chat.completions.create.return_value = SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content="Azure response"))],
        usage=SimpleNamespace(prompt_tokens=12, completion_tokens=7),
    )
    monkeypatch.setitem(sys.modules, "openai", sdk)
    return sdk


def test_azure_agent_uses_deployment_and_reports_usage(monkeypatch, sdk):
    monkeypatch.setenv("AZURE_OPENAI_ENDPOINT", "https://example.openai.azure.com")
    monkeypatch.setenv("OPENAI_API_VERSION", "2024-10-21")
    monkeypatch.setenv("AZURE_OPENAI_API_KEY", "test-key")

    result = App().agent(provider="azure_openai", deployment="my-deployment").ask(
        "Hello", max_tokens=42
    )

    sdk.AzureOpenAI.assert_called_once_with(
        azure_endpoint="https://example.openai.azure.com",
        api_version="2024-10-21",
        api_key="test-key",
    )
    sdk.AzureOpenAI.return_value.chat.completions.create.assert_called_once_with(
        model="my-deployment",
        max_tokens=42,
        messages=[{"role": "user", "content": "Hello"}],
    )
    assert result.output == "Azure response"
    assert result.metrics()["tokens"] == {"prompt_tokens": 12, "completion_tokens": 7}
    assert result.cost()["usd"] is None


def test_explicit_azure_configuration_overrides_environment(monkeypatch, sdk):
    monkeypatch.setenv("AZURE_OPENAI_ENDPOINT", "https://env.example.com")
    monkeypatch.setenv("OPENAI_API_VERSION", "old")
    monkeypatch.setenv("AZURE_OPENAI_API_KEY", "environment-key")
    provider = AzureOpenAIProvider(
        deployment="deployment",
        endpoint="https://explicit.example.com",
        api_version="new",
        api_key="explicit-key",
    )
    provider.complete("Hi")
    sdk.AzureOpenAI.assert_called_once_with(
        azure_endpoint="https://explicit.example.com",
        api_version="new",
        api_key="explicit-key",
    )


@pytest.mark.parametrize(
    ("field", "environment"),
    [
        ("endpoint", "AZURE_OPENAI_ENDPOINT"),
        ("api_version", "OPENAI_API_VERSION"),
        ("api_key", "AZURE_OPENAI_API_KEY"),
    ],
)
def test_missing_configuration_raises(monkeypatch, field, environment):
    config = {"endpoint": "https://example.com", "api_version": "v1", "api_key": "test-key"}
    config[field] = ""
    monkeypatch.delenv(environment, raising=False)
    with pytest.raises(ValueError, match=environment):
        AzureOpenAIProvider(deployment="deployment", **config)


def test_missing_openai_sdk_explains_installation(monkeypatch):
    monkeypatch.setitem(sys.modules, "openai", None)
    with pytest.raises(ImportError, match=r"bedrock-core\[openai\]"):
        AzureOpenAIProvider(
            "deployment", endpoint="https://example.com", api_version="v1", api_key="x"
        )


def test_azure_request_errors_are_propagated(sdk):
    sdk.AzureOpenAI.return_value.chat.completions.create.side_effect = RuntimeError("request failed")
    provider = AzureOpenAIProvider(
        "deployment", endpoint="https://example.com", api_version="v1", api_key="x"
    )
    with pytest.raises(RuntimeError, match="request failed"):
        provider.complete("Hi")


def test_openai_provider_still_uses_standard_client(monkeypatch, sdk):
    sdk.OpenAI.return_value.chat.completions.create.return_value = (
        sdk.AzureOpenAI.return_value.chat.completions.create.return_value
    )
    provider = OpenAIProvider(model="gpt-4o-mini", api_key="test-key")
    text, usage = provider.complete("Hi")
    sdk.OpenAI.assert_called_once_with(api_key="test-key")
    sdk.OpenAI.return_value.chat.completions.create.assert_called_once_with(
        model="gpt-4o-mini",
        max_tokens=1000,
        messages=[{"role": "user", "content": "Hi"}],
    )
    assert text == "Azure response"
    assert usage == {"prompt_tokens": 12, "completion_tokens": 7}
