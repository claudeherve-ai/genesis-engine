"""Tool Catalog — registry of REAL, verified tools available for generated agents.

Every tool has a verified endpoint, auth requirements, JSON Schema, and rate limits.
Generated agents can ONLY use tools that exist in this catalog — no hallucinations.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Types
# ---------------------------------------------------------------------------

@dataclass
class CatalogTool:
    """A verified, real tool available to agents."""
    name: str
    description: str
    category: str  # "search", "data", "communication", "storage", "api", "compute"
    endpoint: Optional[str] = None  # API endpoint URL
    auth_required: bool = False
    auth_method: str = "none"  # "api_key", "bearer", "oauth2", "basic"
    env_var: str = ""  # env var for auth credentials
    json_schema: Dict[str, Any] = field(default_factory=dict)
    rate_limit: str = "100/hour"
    is_available: bool = True
    requires_configuration: bool = False
    docs_url: str = ""
    example_usage: str = ""

    @property
    def schema_dict(self) -> Dict[str, Any]:
        return self.json_schema


# ---------------------------------------------------------------------------
# The Actual Catalog
# ---------------------------------------------------------------------------

TOOL_CATALOG: Dict[str, CatalogTool] = {}


def _register(tool: CatalogTool) -> CatalogTool:
    TOOL_CATALOG[tool.name] = tool
    return tool


# --- SEARCH TOOLS ---

_register(CatalogTool(
    name="web_search",
    description="Search the web for real-time information using Tavily, Brave, or DuckDuckGo",
    category="search",
    endpoint="https://api.tavily.com/search",
    auth_required=True,
    auth_method="api_key",
    env_var="TAVILY_API_KEY",
    json_schema={
        "type": "object",
        "properties": {
            "query": {"type": "string", "description": "Search query"},
            "max_results": {"type": "integer", "default": 5, "maximum": 20},
        },
        "required": ["query"],
    },
    rate_limit="100/hour",
    docs_url="https://docs.tavily.com",
    example_usage='web_search(query="latest AI news", max_results=5)',
))

_register(CatalogTool(
    name="web_scrape",
    description="Extract clean text content from a web page URL",
    category="search",
    auth_required=False,
    json_schema={
        "type": "object",
        "properties": {
            "url": {"type": "string", "description": "URL to scrape"},
            "max_chars": {"type": "integer", "default": 5000},
        },
        "required": ["url"],
    },
    rate_limit="50/hour",
    example_usage='web_scrape(url="https://example.com/article", max_chars=3000)',
))

# --- DATA TOOLS ---

_register(CatalogTool(
    name="financial_data",
    description="Get real-time stock and crypto quotes via Yahoo Finance or Alpha Vantage",
    category="data",
    endpoint="https://query1.finance.yahoo.com/v8/finance/chart",
    auth_required=False,
    json_schema={
        "type": "object",
        "properties": {
            "symbol": {"type": "string", "description": "Stock ticker (AAPL) or crypto (BTC-USD)"},
            "type": {"type": "string", "enum": ["stock", "crypto"], "default": "stock"},
        },
        "required": ["symbol"],
    },
    rate_limit="200/hour",
    example_usage='financial_data(symbol="AAPL", type="stock")',
))

_register(CatalogTool(
    name="news_fetch",
    description="Fetch latest news articles from NewsAPI, GNews, or RSS feeds",
    category="data",
    endpoint="https://newsapi.org/v2/everything",
    auth_required=True,
    auth_method="api_key",
    env_var="NEWSAPI_KEY",
    json_schema={
        "type": "object",
        "properties": {
            "query": {"type": "string", "description": "News search query"},
            "category": {"type": "string", "description": "News category"},
            "max_articles": {"type": "integer", "default": 10, "maximum": 100},
        },
        "required": ["query"],
    },
    rate_limit="100/day",
    docs_url="https://newsapi.org/docs",
    example_usage='news_fetch(query="Apple product launch", max_articles=10)',
))

_register(CatalogTool(
    name="github_search",
    description="Search GitHub repositories, get trending repos, and check activity",
    category="data",
    endpoint="https://api.github.com/search/repositories",
    auth_required=False,
    auth_method="bearer",
    env_var="GITHUB_TOKEN",
    json_schema={
        "type": "object",
        "properties": {
            "query": {"type": "string", "description": "Search query or repo name"},
            "type": {"type": "string", "enum": ["search", "trending", "activity"], "default": "search"},
            "limit": {"type": "integer", "default": 10},
        },
        "required": ["query"],
    },
    rate_limit="60/hour (authenticated), 10/hour (anonymous)",
    example_usage='github_search(query="machine learning framework", type="trending")',
))

_register(CatalogTool(
    name="arxiv_search",
    description="Search academic papers on arXiv",
    category="data",
    endpoint="http://export.arxiv.org/api/query",
    auth_required=False,
    json_schema={
        "type": "object",
        "properties": {
            "query": {"type": "string", "description": "Search query"},
            "category": {"type": "string", "description": "arXiv category (e.g., cs.AI)"},
            "max_results": {"type": "integer", "default": 10},
        },
        "required": ["query"],
    },
    rate_limit="Unlimited (please be respectful)",
    example_usage='arxiv_search(query="transformer architecture", category="cs.CL")',
))

# --- COMMUNICATION TOOLS ---

_register(CatalogTool(
    name="email_send",
    description=(
        "Send an approved, immutable communication version to a preconfigured "
        "recipient group"
    ),
    category="communication",
    endpoint="https://api.sendgrid.com/v3/mail/send",
    auth_required=True,
    auth_method="bearer",
    env_var="SENDGRID_API_KEY",
    json_schema={
        "type": "object",
        "properties": {
            "recipient_id": {
                "type": "string",
                "description": "Server-configured, policy-approved recipient identifier",
            },
            "subject": {"type": "string"},
            "body": {"type": "string"},
            "html": {"type": "boolean", "default": False},
            "approval_id": {"type": "string"},
            "artifact_id": {"type": "string"},
            "version_id": {"type": "string"},
            "content_hash": {"type": "string"},
        },
        "required": [
            "recipient_id",
            "subject",
            "body",
            "approval_id",
            "artifact_id",
            "version_id",
            "content_hash",
        ],
    },
    rate_limit="100/day",
    requires_configuration=True,
    example_usage=(
        'email_send(recipient_id="customer-primary", subject="Update", '
        'body="Message", approval_id="approval-123", '
        'artifact_id="message-123", version_id="v3", '
        'content_hash="sha256:...")'
    ),
))

_register(CatalogTool(
    name="notification_send",
    description="Send a notification to a server-configured, policy-approved destination",
    category="communication",
    endpoint="https://hooks.slack.com/services/...",
    auth_required=True,
    auth_method="api_key",
    env_var="SLACK_WEBHOOK_URL",
    json_schema={
        "type": "object",
        "properties": {
            "destination_id": {
                "type": "string",
                "description": "Allowlisted destination identifier resolved server-side",
            },
            "policy_id": {
                "type": "string",
                "description": "Policy authorizing this destination and event",
            },
            "message": {"type": "string"},
            "priority": {"type": "string", "enum": ["low", "normal", "urgent"], "default": "normal"},
        },
        "required": ["destination_id", "policy_id", "message"],
    },
    rate_limit="30/minute",
    requires_configuration=True,
    example_usage=(
        'notification_send(destination_id="incident-operations", '
        'policy_id="p1-escalation", message="Deployment complete!")'
    ),
))

# --- STORAGE TOOLS ---

_register(CatalogTool(
    name="database_query",
    description="Execute a preconfigured read-only database query by allowlisted identifier",
    category="storage",
    endpoint="postgresql://...",
    auth_required=True,
    auth_method="basic",
    env_var="DATABASE_URL",
    json_schema={
        "type": "object",
        "properties": {
            "query_id": {
                "type": "string",
                "description": "Server-configured identifier for a read-only query",
            },
            "params": {"type": "object", "default": {}},
        },
        "required": ["query_id"],
    },
    rate_limit="1000/hour",
    requires_configuration=True,
    example_usage='database_query(query_id="incident-by-id", params={"id": "123"})',
))

_register(CatalogTool(
    name="file_operations",
    description="Read, write, list, and delete files in the agent's workspace",
    category="storage",
    json_schema={
        "type": "object",
        "properties": {
            "operation": {"type": "string", "enum": ["read", "write", "list", "delete"]},
            "path": {"type": "string", "description": "File path relative to workspace"},
            "content": {"type": "string", "description": "Content for write operation"},
        },
        "required": ["operation", "path"],
    },
    rate_limit="Unlimited",
    example_usage='file_operations(operation="read", path="config.json")',
))

# --- API TOOLS ---

_register(CatalogTool(
    name="api_client",
    description="Read from a preconfigured, allowlisted external API connection",
    category="api",
    json_schema={
        "type": "object",
        "properties": {
            "connection_id": {
                "type": "string",
                "description": "Server-configured connection with host and credentials",
            },
            "method": {"type": "string", "enum": ["GET", "HEAD"]},
            "path": {
                "type": "string",
                "pattern": "^/",
                "description": "Relative path on the allowlisted connection",
            },
            "query": {"type": "object", "default": {}},
        },
        "required": ["connection_id", "method", "path"],
    },
    rate_limit="1000/hour",
    requires_configuration=True,
    example_usage=(
        'api_client(connection_id="azure-diagnostics", method="GET", '
        'path="/incidents/INC-123/diagnostics")'
    ),
))

_register(CatalogTool(
    name="code_execute",
    description="Execute safe sandboxed Python code for data processing and computation",
    category="compute",
    json_schema={
        "type": "object",
        "properties": {
            "code": {"type": "string", "description": "Python code to execute"},
            "timeout": {"type": "integer", "default": 30, "maximum": 300},
            "packages": {"type": "array", "items": {"type": "string"}, "default": [],
                         "description": "Allowed packages (requests, pandas, numpy, etc.)"},
        },
        "required": ["code"],
    },
    rate_limit="100/hour",
    example_usage='code_execute(code="print(sum(range(100)))", timeout=10)',
))

# ---------------------------------------------------------------------------
# Catalog operations
# ---------------------------------------------------------------------------

def get_tool(name: str) -> Optional[CatalogTool]:
    """Get a tool from the catalog by name."""
    return TOOL_CATALOG.get(name)

def list_tools(category: str = "") -> List[CatalogTool]:
    """List all tools, optionally filtered by category."""
    tools = list(TOOL_CATALOG.values())
    if category:
        tools = [t for t in tools if t.category == category]
    return sorted(tools, key=lambda t: t.name)

def list_available_tools() -> List[CatalogTool]:
    """List tools that are available (no configuration required)."""
    return [t for t in TOOL_CATALOG.values() if t.is_available]

def validate_tool(name: str, schema: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Validate that a tool exists in the catalog and its schema matches.

    Returns {"valid": True/False, "issues": [...]}
    """
    tool = TOOL_CATALOG.get(name)
    if not tool:
        return {"valid": False, "issues": [f"Tool '{name}' does not exist in the catalog. It may be a hallucination."]}

    issues = []
    if tool.requires_configuration and tool.auth_required:
        import os
        if not os.getenv(tool.env_var, ""):
            issues.append(f"Tool '{name}' requires {tool.env_var} to be configured")

    if schema:
        # Basic schema match check
        tool_props = set(tool.json_schema.get("properties", {}).keys())
        gen_props = set(schema.get("properties", {}).keys())
        missing = tool_props - gen_props
        extra = gen_props - tool_props
        if missing:
            issues.append(f"Generated schema missing fields: {missing}")
        if extra:
            issues.append(f"Generated schema has extra fields: {extra}")

    return {"valid": len(issues) == 0, "issues": issues}

def search_catalog(query: str) -> List[CatalogTool]:
    """Search the catalog by name, description, or category."""
    q = query.lower()
    return [
        t for t in TOOL_CATALOG.values()
        if q in t.name.lower() or q in t.description.lower() or q in t.category.lower()
    ]


def suggest_tools(name: str, limit: int = 3) -> List[str]:
    """Suggest the closest real catalog tools for a (possibly hallucinated) name.

    Uses difflib for fuzzy matching plus a category/keyword heuristic so that,
    e.g., a hallucinated ``send_slack_message`` maps to ``notification_send``.
    """
    import difflib

    names = list(TOOL_CATALOG.keys())
    close = difflib.get_close_matches(name, names, n=limit, cutoff=0.4)

    # Keyword overlap fallback — match on shared significant tokens.
    if len(close) < limit:
        tokens = {t for t in name.lower().replace("-", "_").split("_") if len(t) > 2}
        scored: List[tuple] = []
        for tool in TOOL_CATALOG.values():
            haystack = f"{tool.name} {tool.description} {tool.category}".lower()
            overlap = sum(1 for t in tokens if t in haystack)
            if overlap and tool.name not in close:
                scored.append((overlap, tool.name))
        scored.sort(key=lambda x: (-x[0], x[1]))
        for _, tool_name in scored:
            if tool_name not in close:
                close.append(tool_name)
            if len(close) >= limit:
                break

    return close[:limit]


@dataclass
class ToolValidationReport:
    """Result of validating every tool declared across a set of agents."""
    valid: bool
    hallucinated: Dict[str, List[str]] = field(default_factory=dict)
    issues: Dict[str, List[str]] = field(default_factory=dict)
    suggestions: Dict[str, List[str]] = field(default_factory=dict)
    checked: int = 0

    def feedback_text(self) -> str:
        """Human/LLM-readable correction prompt for the BUILD retry loop."""
        if self.valid:
            return ""
        lines: List[str] = ["TOOL VALIDATION FAILED — the following tools are NOT real:"]
        for agent, tools in self.hallucinated.items():
            for tool in tools:
                hint = self.suggestions.get(tool, [])
                hint_text = f" Did you mean: {', '.join(hint)}?" if hint else ""
                lines.append(f"  - [{agent}] '{tool}' does not exist in the catalog.{hint_text}")
        lines.append("")
        lines.append("Regenerate using ONLY these real catalog tools:")
        for tool in list_tools():
            lines.append(f"  - {tool.name}: {tool.description}")
        return "\n".join(lines)


def validate_agent_tools(agents: Any) -> ToolValidationReport:
    """Validate that every tool declared by every agent exists in the catalog.

    Accepts a list of ``AgentDefinition`` (tools are ``ToolConfig`` objects) or
    raw dicts. Hallucinated tools (not in the catalog) make the report invalid
    and are mapped to suggested real tools for the BUILD retry loop.
    """
    report = ToolValidationReport(valid=True)

    for agent in agents or []:
        agent_name = getattr(agent, "name", None)
        raw_tools = getattr(agent, "tools", None)
        if agent_name is None and isinstance(agent, dict):
            agent_name = agent.get("name", "unnamed")
            raw_tools = agent.get("tools", [])
        agent_name = agent_name or "unnamed"

        for tool in raw_tools or []:
            tool_name = getattr(tool, "name", None)
            if tool_name is None and isinstance(tool, dict):
                tool_name = tool.get("name")
            elif tool_name is None and isinstance(tool, str):
                tool_name = tool
            if not tool_name:
                continue

            report.checked += 1
            if get_tool(tool_name) is None:
                report.valid = False
                report.hallucinated.setdefault(agent_name, []).append(tool_name)
                report.suggestions[tool_name] = suggest_tools(tool_name)
                report.issues.setdefault(agent_name, []).append(
                    f"'{tool_name}' is not a real catalog tool (possible hallucination)"
                )

    return report


__all__ = [
    "CatalogTool", "TOOL_CATALOG", "ToolValidationReport",
    "get_tool", "list_tools", "list_available_tools",
    "validate_tool", "validate_agent_tools", "search_catalog", "suggest_tools",
]
