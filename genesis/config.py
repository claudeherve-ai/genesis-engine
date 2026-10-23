"""Environment configuration and production safety validation."""

from __future__ import annotations

import os
from dataclasses import dataclass


class ConfigurationError(RuntimeError):
    """Raised when the process is configured unsafely for its environment."""


def _split_csv(value: str) -> list[str]:
    return [item.strip() for item in value.split(",") if item.strip()]


_PROVIDER_ALIASES = {
    "azure": "azure_openai",
    "azure-openai": "azure_openai",
    "openai": "azure_openai",
    "claude": "anthropic",
}
SUPPORTED_LLM_PROVIDERS = frozenset({"azure_openai", "anthropic"})
SUPPORTED_LLM_AUTH_MODES = frozenset(
    {"api_key", "default_credential", "managed_identity"}
)


def _normalize_provider(value: str) -> str:
    provider = value.strip().lower()
    return _PROVIDER_ALIASES.get(provider, provider)


@dataclass(frozen=True)
class Settings:
    """Process settings derived from environment variables."""

    environment: str
    database_url: str
    cors_origins: tuple[str, ...]
    api_keys_configured: bool
    secret_key_configured: bool
    llm_provider: str
    llm_configured: bool
    llm_auth_mode: str
    max_concurrent_builds: int
    max_queued_builds: int

    @property
    def production(self) -> bool:
        return self.environment in {"production", "prod"}

    @classmethod
    def from_env(cls) -> "Settings":
        environment = os.getenv("GENESIS_ENV", "development").strip().lower()
        database_url = os.getenv("GENESIS_DB", "sqlite:///genesis.db").strip()
        origins = tuple(
            _split_csv(os.getenv("GENESIS_CORS_ORIGINS", "http://localhost:8000"))
        )
        generic_llm_key = os.getenv("GENESIS_LLM_API_KEY", "").strip()
        azure_key = generic_llm_key or os.getenv("AZURE_OPENAI_API_KEY", "").strip()
        requested_auth_mode = os.getenv(
            "GENESIS_LLM_AUTH_MODE", "auto"
        ).strip().lower()
        auth_aliases = {
            "entra": "default_credential",
            "default": "default_credential",
            "managed-identity": "managed_identity",
            "key": "api_key",
        }
        requested_auth_mode = auth_aliases.get(
            requested_auth_mode, requested_auth_mode
        )
        if requested_auth_mode == "auto":
            if azure_key:
                llm_auth_mode = "api_key"
            elif environment in {"production", "prod"}:
                llm_auth_mode = "managed_identity"
            else:
                llm_auth_mode = "default_credential"
        else:
            llm_auth_mode = requested_auth_mode
        azure_endpoint = os.getenv("AZURE_OPENAI_ENDPOINT", "").strip()
        azure_configured = bool(
            azure_endpoint
            and (
                (llm_auth_mode == "api_key" and azure_key)
                or llm_auth_mode == "default_credential"
                or (
                    llm_auth_mode == "managed_identity"
                    and (
                        os.getenv("AZURE_CLIENT_ID", "").strip()
                        or os.getenv(
                            "GENESIS_MANAGED_IDENTITY_CLIENT_ID", ""
                        ).strip()
                    )
                )
            )
        )
        anthropic_configured = bool(
            generic_llm_key or os.getenv("ANTHROPIC_API_KEY", "").strip()
        )
        requested_provider = _normalize_provider(
            os.getenv("GENESIS_LLM_PROVIDER", "auto")
        )
        if requested_provider == "auto":
            if azure_configured:
                llm_provider = "azure_openai"
            elif anthropic_configured:
                llm_provider = "anthropic"
            else:
                llm_provider = "none"
        else:
            llm_provider = requested_provider
        llm_configured = (
            azure_configured
            if llm_provider == "azure_openai"
            else anthropic_configured if llm_provider == "anthropic" else False
        )
        try:
            max_concurrent = int(os.getenv("GENESIS_MAX_CONCURRENT_BUILDS", "2"))
            max_queued = int(os.getenv("GENESIS_MAX_QUEUED_BUILDS", "20"))
        except ValueError as exc:
            raise ConfigurationError(
                "Build concurrency settings must be integers."
            ) from exc

        return cls(
            environment=environment,
            database_url=database_url,
            cors_origins=origins,
            api_keys_configured=bool(os.getenv("GENESIS_API_KEYS", "").strip()),
            secret_key_configured=bool(os.getenv("GENESIS_SECRET_KEY", "").strip()),
            llm_provider=llm_provider,
            llm_configured=llm_configured,
            llm_auth_mode=llm_auth_mode,
            max_concurrent_builds=max_concurrent,
            max_queued_builds=max_queued,
        )

    def validate(self) -> None:
        """Reject unsafe or incomplete production configuration."""
        errors: list[str] = []
        if self.max_concurrent_builds < 1:
            errors.append("GENESIS_MAX_CONCURRENT_BUILDS must be at least 1")
        if self.max_queued_builds < self.max_concurrent_builds:
            errors.append(
                "GENESIS_MAX_QUEUED_BUILDS must be >= GENESIS_MAX_CONCURRENT_BUILDS"
            )
        if self.llm_provider not in SUPPORTED_LLM_PROVIDERS | {"none"}:
            errors.append(
                "GENESIS_LLM_PROVIDER must be azure_openai, anthropic, or auto"
            )
        if self.llm_auth_mode not in SUPPORTED_LLM_AUTH_MODES:
            errors.append(
                "GENESIS_LLM_AUTH_MODE must be api_key, default_credential, "
                "managed_identity, or auto"
            )
        if not self.production:
            if errors:
                raise ConfigurationError("; ".join(errors))
            return

        if self.database_url.startswith("sqlite"):
            errors.append("GENESIS_DB must use a durable database in production")
        if not self.api_keys_configured:
            errors.append("GENESIS_API_KEYS is required in production")
        if not self.secret_key_configured:
            errors.append("GENESIS_SECRET_KEY is required in production")
        if not self.llm_configured:
            errors.append(
                "A configured LLM provider is required in production. Set "
                "GENESIS_LLM_PROVIDER and its endpoint/authentication variables."
            )
        if (
            self.llm_provider == "azure_openai"
            and self.llm_auth_mode == "default_credential"
        ):
            errors.append(
                "Production Azure OpenAI must use managed_identity or api_key, "
                "not DefaultAzureCredential"
            )
        if not self.cors_origins or "*" in self.cors_origins:
            errors.append(
                "GENESIS_CORS_ORIGINS must contain explicit origins in production"
            )
        if errors:
            raise ConfigurationError("; ".join(errors))


settings = Settings.from_env()
settings.validate()
