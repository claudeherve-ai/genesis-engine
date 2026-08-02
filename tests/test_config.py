"""Production configuration safety tests."""

from dataclasses import replace

import pytest

from genesis.config import ConfigurationError, Settings


def valid_production_settings() -> Settings:
    return Settings(
        environment="production",
        database_url="postgresql+psycopg://db/genesis",
        cors_origins=("https://genesis.example.com",),
        api_keys_configured=True,
        secret_key_configured=True,
        llm_provider="azure_openai",
        llm_configured=True,
        max_concurrent_builds=2,
        max_queued_builds=20,
    )


def test_valid_production_configuration_passes():
    valid_production_settings().validate()


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        ({"database_url": "sqlite:///genesis.db"}, "durable database"),
        ({"api_keys_configured": False}, "GENESIS_API_KEYS"),
        ({"secret_key_configured": False}, "GENESIS_SECRET_KEY"),
        ({"llm_configured": False}, "configured LLM provider"),
        ({"llm_provider": "unsupported"}, "GENESIS_LLM_PROVIDER"),
        ({"cors_origins": ("*",)}, "explicit origins"),
    ],
)
def test_unsafe_production_configuration_fails(change, expected):
    settings = replace(valid_production_settings(), **change)
    with pytest.raises(ConfigurationError, match=expected):
        settings.validate()


def test_development_allows_local_dependencies():
    replace(
        valid_production_settings(),
        environment="development",
        database_url="sqlite:///genesis.db",
        api_keys_configured=False,
        secret_key_configured=False,
        llm_provider="none",
        llm_configured=False,
    ).validate()


def test_auto_selects_anthropic_when_it_is_the_only_configured_provider(
    monkeypatch,
):
    monkeypatch.setenv("GENESIS_LLM_PROVIDER", "auto")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    monkeypatch.delenv("GENESIS_LLM_API_KEY", raising=False)
    monkeypatch.delenv("AZURE_OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("AZURE_OPENAI_ENDPOINT", raising=False)

    settings = Settings.from_env()

    assert settings.llm_provider == "anthropic"
    assert settings.llm_configured is True


def test_explicit_anthropic_accepts_generic_key(monkeypatch):
    monkeypatch.setenv("GENESIS_LLM_PROVIDER", "anthropic")
    monkeypatch.setenv("GENESIS_LLM_API_KEY", "test-key")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)

    settings = Settings.from_env()

    assert settings.llm_provider == "anthropic"
    assert settings.llm_configured is True
