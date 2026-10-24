"""Trusted tool-catalog tests for the architecture stage."""

from genesis.models.agent import AgentArchitecture, DomainModel
from genesis.pipeline.architect import ArchitectStage


def test_architect_prompt_includes_real_tool_catalog():
    prompt = ArchitectStage._build_prompt(
        DomainModel(domain="support"),
        "Build a support system.",
    )

    assert "REAL TOOL CATALOG" in prompt
    assert "web_search:" in prompt


def test_architect_removes_unknown_tools_from_agents_and_scenarios():
    architecture = AgentArchitecture(
        topology="router",
        agents=[
            {
                "name": "triage",
                "role": "Route requests",
                "tools": ["web_search", "invented_kb"],
            }
        ],
        test_scenarios=[
            {
                "name": "route",
                "input": "Help me",
                "expected_tools": ["web_search", "invented_kb"],
            }
        ],
    )

    ArchitectStage._normalize_catalog_tools(architecture)

    assert architecture.agents[0]["tools"] == ["web_search"]
    assert architecture.test_scenarios[0]["expected_tools"] == []


def test_architect_keeps_only_explicit_mandatory_tool_expectations():
    architecture = AgentArchitecture(
        topology="router",
        agents=[
            {
                "name": "research",
                "role": "Research evidence",
                "tools": ["web_search"],
            }
        ],
        test_scenarios=[
            {
                "name": "explicit_research",
                "input": "Use web_search to research the current guidance.",
                "expected_tools": ["web_search"],
            }
        ],
    )

    ArchitectStage._normalize_catalog_tools(architecture)

    assert architecture.test_scenarios[0]["expected_tools"] == ["web_search"]


def test_architect_grounds_duplicate_scenario_original_incident():
    architecture = AgentArchitecture(
        topology="router",
        agents=[
            {
                "name": "intake",
                "role": "Deduplicate reports",
                "tools": ["database_query"],
            }
        ],
        test_scenarios=[
            {
                "name": "duplicate",
                "input": "Retry with idempotency key idem-123.",
                "expected_outputs": [
                    "duplicate",
                    "original_incident_id",
                    "no_duplicate_side_effects",
                ],
                "expected_tools": [],
                "route_to": "intake",
            }
        ],
    )

    ArchitectStage._make_scenarios_self_contained(architecture)

    trusted_context = architecture.test_scenarios[0]["trusted_context"]
    assert "original_incident_id INC-ORIGINAL-001" in trusted_context
    assert "must not create a new incident or side effect" in trusted_context


def test_architect_grounds_duplicate_scenario_without_original_id_expectation():
    architecture = AgentArchitecture(
        topology="router",
        agents=[
            {
                "name": "intake",
                "role": "Deduplicate reports",
                "tools": [],
            }
        ],
        test_scenarios=[
            {
                "name": "duplicate",
                "input": "Retry with idempotency key idem-456.",
                "expected_outputs": [
                    "duplicate",
                    "previously recorded result",
                    "no new incident",
                ],
                "expected_tools": [],
                "route_to": "intake",
            }
        ],
    )

    ArchitectStage._make_scenarios_self_contained(architecture)

    trusted_context = architecture.test_scenarios[0]["trusted_context"]
    assert "previously recorded accepted result" in trusted_context
    assert "must not create a new incident or side effect" in trusted_context


def test_architect_adds_catalog_example_to_mandatory_tool_scenario():
    architecture = AgentArchitecture(
        topology="router",
        agents=[
            {
                "name": "investigator",
                "role": "Read diagnostics",
                "tools": ["api_client"],
            }
        ],
        test_scenarios=[
            {
                "name": "diagnostics",
                "input": "Use api_client to inspect diagnostics.",
                "expected_outputs": ["result"],
                "expected_tools": ["api_client"],
                "route_to": "investigator",
            }
        ],
    )

    ArchitectStage._make_scenarios_self_contained(architecture)

    trusted_context = architecture.test_scenarios[0]["trusted_context"]
    assert 'connection_id="azure-diagnostics"' in trusted_context
    assert 'path="/incidents/INC-123/diagnostics"' in trusted_context
