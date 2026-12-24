"""Microsoft Foundry v1 provider tests."""

import asyncio
import inspect
from types import SimpleNamespace

import pytest

from genesis.llm import openai as openai_module


class _Responses:
    def __init__(self):
        self.kwargs = None

    async def create(self, **kwargs):
        self.kwargs = kwargs
        return SimpleNamespace(
            output_text='{"status":"ok"}',
            model="gpt-6.3-astra",
            usage=SimpleNamespace(
                input_tokens=11,
                output_tokens=7,
                total_tokens=18,
                output_tokens_details=SimpleNamespace(reasoning_tokens=3),
            ),
        )


class _Client:
    def __init__(self):
        self.responses = _Responses()
        self.models = SimpleNamespace(list=self._list_models)

    async def _list_models(self):
        return []


def test_managed_identity_builds_v1_client(monkeypatch):
    captured = {}
    client = _Client()
    credential = object()

    def managed_identity_credential(*, client_id):
        captured["client_id"] = client_id
        return credential

    monkeypatch.setattr(
        openai_module,
        "ManagedIdentityCredential",
        managed_identity_credential,
    )
    monkeypatch.setattr(
        openai_module,
        "get_bearer_token_provider",
        lambda selected, scope: (
            captured.update(credential=selected, scope=scope)
            or (lambda: "token-provider")
        ),
    )
    monkeypatch.setattr(
        openai_module,
        "AsyncOpenAI",
        lambda **kwargs: captured.update(client_kwargs=kwargs) or client,
    )

    provider = openai_module.OpenAIProvider(
        azure_endpoint="https://example.services.ai.azure.com/openai/v1",
        auth_mode="managed_identity",
        managed_identity_client_id="client-id",
    )

    assert provider.auth_mode == "managed_identity"
    assert captured["client_id"] == "client-id"
    assert captured["scope"] == "https://ai.azure.com/.default"
    assert (
        captured["client_kwargs"]["base_url"]
        == "https://example.services.ai.azure.com/openai/v1/"
    )
    token_provider = captured["client_kwargs"]["api_key"]
    assert inspect.iscoroutinefunction(token_provider)
    assert asyncio.run(token_provider()) == "token-provider"


@pytest.mark.asyncio
async def test_complete_uses_responses_api(monkeypatch):
    client = _Client()
    monkeypatch.setattr(openai_module, "AsyncOpenAI", lambda **_: client)
    provider = openai_module.OpenAIProvider(
        api_key="test-key",
        azure_endpoint="https://example.services.ai.azure.com",
        auth_mode="api_key",
        default_model="gpt-6.3-astra",
    )

    response = await provider.complete(
        system_prompt="Follow the contract.",
        user_prompt="Return JSON.",
        temperature=0.2,
        max_tokens=100,
        response_format={"type": "json_object"},
    )

    assert client.responses.kwargs == {
        "model": "gpt-6.3-astra",
        "instructions": "Follow the contract.",
        "input": "Return JSON.",
        "max_output_tokens": 100,
        "text": {"format": {"type": "json_object"}},
    }
    assert response.content == '{"status":"ok"}'
    assert response.usage == {
        "prompt_tokens": 11,
        "completion_tokens": 7,
        "total_tokens": 18,
        "reasoning_tokens": 3,
    }


@pytest.mark.asyncio
async def test_json_mode_adds_required_input_instruction(monkeypatch):
    client = _Client()
    monkeypatch.setattr(openai_module, "AsyncOpenAI", lambda **_: client)
    provider = openai_module.OpenAIProvider(
        api_key="test-key",
        azure_endpoint="https://example.services.ai.azure.com",
        auth_mode="api_key",
    )

    await provider.complete(
        system_prompt="Analyze the request.",
        user_prompt="Classify this request.",
        response_format={"type": "json_object"},
    )

    assert client.responses.kwargs["input"].endswith(
        "Return the response as valid JSON."
    )
