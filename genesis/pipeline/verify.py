"""Verification layer — double-check all outputs before returning.

Runs a secondary LLM call to verify and refine generated content.
This is the "trust but verify" step that eliminates hallucinations.
"""

from __future__ import annotations

import json
import logging
from typing import List, Dict, Any

from genesis.llm.provider import LLMProvider

logger = logging.getLogger(__name__)

VERIFY_AGENTS_PROMPT = """You are a quality assurance engineer reviewing generated AI agents.
Your job is to verify each agent is complete, coherent, and trustworthy.

For each agent, check:
1. System prompt is detailed and clear (not generic or vague)
2. Tools are correctly specified with proper schemas
3. Skills cover relevant procedures
4. Coordination rules make sense for the topology

Pass/fail policy:
- Set passed=false only for a BLOCKING defect that makes the system unsafe,
  materially incorrect, nonfunctional, or impossible to implement reliably.
- Blocking examples include a missing required agent, fake or unauthorized
  tools, contradictory routing with no safe fallback, absent high-risk
  escalation, instructions to invent facts, or no usable input/output contract.
- Non-blocking hardening, optimization, richer schemas, or optional operational
  enhancements should remain in issues/recommendations but must not force
  passed=false when the system is safe, coherent, implementable, and testable.
- A score of 0.80 or greater means production-ready with possible non-blocking
  improvements. Keep passed and score consistent with this policy.

Return valid JSON:
{
  "passed": true,
  "score": 0.85,
  "issues": ["specific issue 1", "specific issue 2"],
  "agents": [
    {
      "name": "agent_name",
      "verdict": "pass|needs_improvement",
      "feedback": "specific feedback",
      "fixed_system_prompt": "improved version if needed, or original"
    }
  ]
}"""


async def verify_agents(
    llm: LLMProvider,
    agents: List[Dict[str, Any]],
    architecture: Dict[str, Any],
) -> Dict[str, Any]:
    """Verify and improve generated agent definitions.

    Runs a secondary LLM pass to quality-check every agent.
    Returns verification results with improvements.
    """
    if not agents:
        return {"passed": True, "score": 1.0, "issues": [], "agents": []}

    user_prompt = json.dumps({
        "topology": architecture.get("topology", "unknown"),
        "agent_count": len(agents),
        "agents": [
            {
                "name": a.get("name"),
                "role": a.get("role"),
                "system_prompt": (a.get("system_prompt", ""))[:4000],
                "tools": a.get("tools", []),
                "skills": a.get("skills", []),
                "coordination_rules": a.get("coordination_rules", {}),
            }
            for a in agents
        ],
    })

    try:
        response = await llm.complete(
            system_prompt=VERIFY_AGENTS_PROMPT,
            user_prompt=user_prompt,
            temperature=0.2,
            max_tokens=4096,
        )
        result = json.loads(_extract_json(response.content))
        if not isinstance(result, dict):
            raise ValueError("Verification response must be a JSON object")
        if not isinstance(result.get("passed"), bool):
            raise ValueError("Verification response must include boolean 'passed'")
        score = result.get("score")
        if not isinstance(score, (int, float)) or isinstance(score, bool):
            raise ValueError("Verification response must include numeric 'score'")
        if not 0 <= float(score) <= 1:
            raise ValueError("Verification score must be between 0 and 1")
        logger.info("Verification: score=%.2f, passed=%s, issues=%d",
                    result.get("score", 0), result.get("passed"), len(result.get("issues", [])))
        return result
    except Exception as e:
        logger.exception("Verification failed: %s", e)
        raise RuntimeError(f"Agent verification failed: {e}") from e


def _extract_json(content: str) -> str:
    """Extract JSON from potentially markdown-wrapped content."""
    text = content.strip()
    if "```" in text:
        parts = text.split("```")
        for p in parts:
            p = p.strip()
            if p.startswith("json"):
                return p[4:].strip()
            if p.startswith("{") or p.startswith("["):
                return p
    return text
