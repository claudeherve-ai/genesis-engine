"""Generated deployment runtime contract tests."""

from types import SimpleNamespace

from fastapi.testclient import TestClient

from genesis.deployment.guides import DeploymentGuideGenerator
from genesis.models.agent import AgentDefinition, ToolConfig


def test_portable_runtime_executes_generated_prompt():
    agent = AgentDefinition(
        name="billing_agent",
        role="Resolve billing questions",
        system_prompt="Use the billing policy and answer concisely.",
        tools=[ToolConfig(name="web_search")],
    )
    package = DeploymentGuideGenerator().generate([agent], "billing-system")
    local = next(option for option in package.options if option.name == "local")
    main_py = local.files["main.py"]

    compile(main_py, "main.py", "exec")
    assert 'agent["system_prompt"] + tool_notice' in main_py
    assert "client.responses.create" in main_py
    assert "await asyncio.to_thread(sync_token_provider)" in main_py
    assert "client.messages.create" in main_py
    assert "Processing:" not in main_py
    assert '"tool_execution_mode": "unavailable" if tools else "none"' in main_py
    assert "GENESIS_LLM_PROVIDER" in local.files[".env.example"]
    assert "GENESIS_LLM_AUTH_MODE" in local.files[".env.example"]
    assert "AZURE_OPENAI_TOKEN_SCOPE" in local.files[".env.example"]
    assert "anthropic>=0.30.0" in local.files["requirements.txt"]
    assert "azure-identity>=1.25.0" in local.files["requirements.txt"]


def _generated_runtime():
    agent = AgentDefinition(
        name="billing_agent",
        role="Resolve billing questions",
        system_prompt="Use the billing policy and answer concisely.",
    )
    package = DeploymentGuideGenerator().generate([agent], "billing-system")
    local = next(option for option in package.options if option.name == "local")
    namespace = {"__name__": "generated_runtime"}
    exec(compile(local.files["main.py"], "main.py", "exec"), namespace)
    return namespace


def test_portable_runtime_smoke_test_with_azure_openai(monkeypatch):
    monkeypatch.setenv("GENESIS_LLM_PROVIDER", "azure_openai")
    monkeypatch.setenv("GENESIS_LLM_MODEL", "test-azure-model")
    monkeypatch.setenv("GENESIS_LLM_AUTH_MODE", "api_key")
    monkeypatch.setenv("GENESIS_LLM_API_KEY", "test-key")
    monkeypatch.setenv(
        "AZURE_OPENAI_ENDPOINT",
        "https://example.services.ai.azure.com/openai/v1/",
    )
    namespace = _generated_runtime()

    class FakeResponses:
        async def create(self, **kwargs):
            assert kwargs["instructions"].startswith("Use the billing policy")
            assert kwargs["input"] == "My invoice is wrong"
            return SimpleNamespace(
                model="test-azure-model",
                output_text="Azure response",
            )

    namespace["get_client"] = lambda: SimpleNamespace(
        responses=FakeResponses()
    )

    response = TestClient(namespace["app"]).post(
        "/chat", json={"message": "My invoice is wrong"}
    )

    assert response.status_code == 200
    assert response.json()["response"] == "Azure response"
    assert response.json()["provider"] == "azure_openai"


def test_portable_runtime_smoke_test_with_anthropic(monkeypatch):
    monkeypatch.setenv("GENESIS_LLM_PROVIDER", "anthropic")
    monkeypatch.setenv("GENESIS_LLM_MODEL", "test-claude-model")
    monkeypatch.setenv("GENESIS_LLM_API_KEY", "test-key")
    namespace = _generated_runtime()

    class FakeMessages:
        async def create(self, **kwargs):
            assert kwargs["system"].startswith("Use the billing policy")
            return SimpleNamespace(
                model="test-claude-model",
                content=[SimpleNamespace(text="Anthropic response")],
            )

    namespace["get_client"] = lambda: SimpleNamespace(messages=FakeMessages())

    response = TestClient(namespace["app"]).post(
        "/chat", json={"message": "My invoice is wrong"}
    )

    assert response.status_code == 200
    assert response.json()["response"] == "Anthropic response"
    assert response.json()["provider"] == "anthropic"
