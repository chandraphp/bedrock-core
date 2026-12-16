"""Tests for the per-model price table (issue #22)."""

from __future__ import annotations


def test_default_table_covers_anthropic_and_openai_models():
    from bedrock_core.pricing import DEFAULT_PRICES

    assert "claude-sonnet-4-6" in DEFAULT_PRICES
    assert "gpt-4o-mini" in DEFAULT_PRICES
    assert all(
        price.input_per_million > 0 and price.output_per_million > 0
        for price in DEFAULT_PRICES.values()
    )


def test_known_model_cost_from_tokens():
    from bedrock_core.pricing import estimate_cost

    # gpt-4o-mini list price: 0.15 input / 0.60 output per 1M tokens
    cost = estimate_cost(
        "gpt-4o-mini",
        {"prompt_tokens": 1_000_000, "completion_tokens": 500_000},
    )
    assert cost["usd"] == 0.45
    assert "not billed" in cost["note"]


def test_unknown_model_is_unknown_with_a_note():
    from bedrock_core.pricing import estimate_cost

    cost = estimate_cost("no-such-model", {"prompt_tokens": 100, "completion_tokens": 10})
    assert cost["usd"] is None
    assert "no-such-model" in cost["note"]


def test_custom_price_table_overrides_defaults():
    from bedrock_core.pricing import ModelPrice, estimate_cost

    prices = {
        "claude-sonnet-4-6": ModelPrice(1.0, 2.0),
        "my-local-model": ModelPrice(0.0, 0.0),
    }
    cost = estimate_cost(
        "claude-sonnet-4-6",
        {"prompt_tokens": 1_000_000, "completion_tokens": 1_000_000},
        prices=prices,
    )
    assert cost["usd"] == 3.0
    assert estimate_cost("gpt-4o", {"prompt_tokens": 10}, prices=prices)["usd"] is None


def test_provider_adapters_use_the_shared_table():
    from bedrock_core.providers.anthropic import AnthropicProvider
    from bedrock_core.providers.openai import OpenAIProvider

    anthropic = AnthropicProvider.__new__(AnthropicProvider)
    anthropic.model = "claude-sonnet-4-6"
    assert anthropic.estimate_cost(
        {"prompt_tokens": 1_000_000, "completion_tokens": 0}
    )["usd"] == 3.0

    openai = OpenAIProvider.__new__(OpenAIProvider)
    openai.model = "gpt-4o-mini"
    assert openai.estimate_cost(
        {"prompt_tokens": 0, "completion_tokens": 1_000_000}
    )["usd"] == 0.6
