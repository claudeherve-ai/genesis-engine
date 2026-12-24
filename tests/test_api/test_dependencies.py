"""LLM provider dependency selection tests."""

from genesis.api import dependencies
from genesis.llm.anthropic import AnthropicProvider
from genesis.llm.openai import OpenAIProvider


def _reset_provider():
    dependencies.get_llm_provider.cache_clear()


def test_selects_anthropic_as_primary_provider(monkeypatch):
    monkeypatch.setenv("GENESIS_LLM_PROVIDER", "anthropic")
    monkeypatch.setenv("GENESIS_LLM_API_KEY", "test-key")
    _reset_provider()

    provider = dependencies.get_llm_provider()

    assert isinstance(provider._inner, AnthropicProvider)
    _reset_provider()


def test_selects_azure_openai_as_primary_provider(monkeypatch):
    monkeypatch.setenv("GENESIS_LLM_PROVIDER", "azure_openai")
    monkeypatch.setenv("GENESIS_LLM_API_KEY", "test-key")
    monkeypatch.setenv("AZURE_OPENAI_ENDPOINT", "https://example.openai.azure.com/")
    _reset_provider()

    provider = dependencies.get_llm_provider()

    assert isinstance(provider._inner, OpenAIProvider)
    _reset_provider()
