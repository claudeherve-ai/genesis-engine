"""Fail-closed verification tests."""

import pytest

from genesis.llm.provider import LLMResponse
from genesis.pipeline.verify import verify_agents


class FakeLLM:
    def __init__(self, content: str):
        self.content = content

    async def complete(self, **_):
        return LLMResponse(content=self.content, model="fake", usage={})


AGENTS = [
    {
        "name": "triage",
        "role": "Route requests",
        "system_prompt": "Classify the request and route it safely.",
        "tools": [],
        "skills": [],
        "coordination_rules": {},
    }
]


@pytest.mark.asyncio
async def test_verification_rejects_invalid_response():
    with pytest.raises(RuntimeError, match="Agent verification failed"):
        await verify_agents(FakeLLM("not json"), AGENTS, {"topology": "router"})


@pytest.mark.asyncio
async def test_verification_returns_valid_result():
    result = await verify_agents(
        FakeLLM(
            '{"passed": true, "score": 0.9, "issues": [], "agents": []}'
        ),
        AGENTS,
        {"topology": "router"},
    )

    assert result["passed"] is True
    assert result["score"] == 0.9
