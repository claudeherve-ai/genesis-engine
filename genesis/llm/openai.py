"""Microsoft Foundry / Azure OpenAI v1 provider implementation."""

import asyncio
import os
from typing import Any, Dict, Optional

from azure.identity import (
    DefaultAzureCredential,
    ManagedIdentityCredential,
    get_bearer_token_provider,
)
from openai import AsyncOpenAI

from genesis.llm.provider import LLMProvider, LLMResponse


_TOKEN_SCOPE = "https://ai.azure.com/.default"
_AUTH_ALIASES = {
    "entra": "default_credential",
    "default": "default_credential",
    "defaultazurecredential": "default_credential",
    "managed-identity": "managed_identity",
    "managedidentity": "managed_identity",
    "key": "api_key",
}
_AUTH_MODES = frozenset({"auto", "api_key", "default_credential", "managed_identity"})


def _normalize_base_url(endpoint: str) -> str:
    value = endpoint.strip().rstrip("/")
    if not value:
        raise RuntimeError("AZURE_OPENAI_ENDPOINT must be configured")
    if value.endswith("/openai/v1"):
        return f"{value}/"
    return f"{value}/openai/v1/"


def _normalize_auth_mode(value: str) -> str:
    mode = value.strip().lower()
    mode = _AUTH_ALIASES.get(mode, mode)
    if mode not in _AUTH_MODES:
        raise RuntimeError(
            "GENESIS_LLM_AUTH_MODE must be auto, api_key, "
            "default_credential, or managed_identity"
        )
    return mode


def _uses_fixed_sampling(model: str) -> bool:
    name = model.lower()
    return name.startswith(("gpt-5", "gpt-6", "o1", "o3", "o4"))


class OpenAIProvider(LLMProvider):
    """LLM provider using the Foundry v1 Responses API."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        azure_endpoint: Optional[str] = None,
        default_model: Optional[str] = None,
        auth_mode: Optional[str] = None,
        managed_identity_client_id: Optional[str] = None,
        token_scope: Optional[str] = None,
    ):
        endpoint = azure_endpoint or os.getenv("AZURE_OPENAI_ENDPOINT", "")
        key = (
            api_key
            or os.getenv("GENESIS_LLM_API_KEY")
            or os.getenv("AZURE_OPENAI_API_KEY")
        )
        mode = _normalize_auth_mode(
            auth_mode or os.getenv("GENESIS_LLM_AUTH_MODE", "auto")
        )
        if mode == "auto":
            if key:
                mode = "api_key"
            elif os.getenv("GENESIS_ENV", "development").lower() in {
                "production",
                "prod",
            }:
                mode = "managed_identity"
            else:
                mode = "default_credential"

        self.auth_mode = mode
        self._credential = None
        if mode == "api_key":
            if not key:
                raise RuntimeError(
                    "GENESIS_LLM_API_KEY or AZURE_OPENAI_API_KEY must be "
                    "configured when GENESIS_LLM_AUTH_MODE=api_key"
                )
            client_credential: Any = key
        else:
            scope = token_scope or os.getenv(
                "AZURE_OPENAI_TOKEN_SCOPE", _TOKEN_SCOPE
            )
            if mode == "managed_identity":
                client_id = (
                    managed_identity_client_id
                    or os.getenv("AZURE_CLIENT_ID")
                    or os.getenv("GENESIS_MANAGED_IDENTITY_CLIENT_ID")
                )
                if not client_id:
                    raise RuntimeError(
                        "AZURE_CLIENT_ID or GENESIS_MANAGED_IDENTITY_CLIENT_ID "
                        "must identify the user-assigned managed identity"
                    )
                self._credential = ManagedIdentityCredential(client_id=client_id)
            else:
                self._credential = DefaultAzureCredential()
            client_credential = get_bearer_token_provider(
                self._credential,
                scope,
            )
            sync_token_provider = client_credential

            async def client_credential() -> str:
                return await asyncio.to_thread(sync_token_provider)

        self.client = AsyncOpenAI(
            api_key=client_credential,
            base_url=_normalize_base_url(endpoint),
        )
        self.default_model = (
            default_model
            or os.getenv("GENESIS_LLM_MODEL")
            or os.getenv("AZURE_OPENAI_DEPLOYMENT")
            or "gpt-6.3-astra"
        )

    async def complete(
        self,
        system_prompt: str,
        user_prompt: str,
        model: Optional[str] = None,
        temperature: float = 0.7,
        max_tokens: int = 4096,
        response_format: Optional[Dict[str, Any]] = None,
    ) -> LLMResponse:
        selected_model = model or self.default_model
        input_text = user_prompt
        if (
            response_format
            and response_format.get("type") == "json_object"
            and "json" not in input_text.lower()
        ):
            input_text = f"{input_text}\n\nReturn the response as valid JSON."
        kwargs: Dict[str, Any] = {
            "model": selected_model,
            "instructions": system_prompt,
            "input": input_text,
            "max_output_tokens": max_tokens,
        }

        if not _uses_fixed_sampling(selected_model):
            kwargs["temperature"] = temperature
        if response_format:
            kwargs["text"] = {"format": response_format}

        response = await self.client.responses.create(**kwargs)
        usage = getattr(response, "usage", None)
        details = getattr(usage, "output_tokens_details", None) if usage else None

        return LLMResponse(
            content=getattr(response, "output_text", "") or "",
            model=getattr(response, "model", selected_model),
            usage={
                "prompt_tokens": getattr(usage, "input_tokens", 0) if usage else 0,
                "completion_tokens": (
                    getattr(usage, "output_tokens", 0) if usage else 0
                ),
                "total_tokens": getattr(usage, "total_tokens", 0) if usage else 0,
                "reasoning_tokens": (
                    getattr(details, "reasoning_tokens", 0) if details else 0
                ),
            },
        )

    async def health_check(self) -> bool:
        try:
            await self.client.models.list()
            return True
        except Exception:
            return False
