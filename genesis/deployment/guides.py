"""Real deployment guide generator.

Generates step-by-step deployment instructions, Dockerfiles,
docker-compose files, Kubernetes manifests, and cloud deployment
configs for generated multi-agent systems.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from genesis.models.agent import AgentDefinition

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Types
# ---------------------------------------------------------------------------

@dataclass
class DeploymentOption:
    name: str  # "docker", "azure", "aws", "kubernetes", "local"
    description: str
    complexity: str  # "simple", "moderate", "advanced"
    files: Dict[str, str] = field(default_factory=dict)  # filename → content
    steps: List[str] = field(default_factory=list)
    estimated_time: str = "10 minutes"

@dataclass
class DeploymentPackage:
    project_name: str
    agents: List[AgentDefinition]
    options: List[DeploymentOption] = field(default_factory=list)
    recommended: str = "docker"  # which option is recommended
    generated_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    summary: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "project_name": self.project_name,
            "agent_count": len(self.agents),
            "agents": [a.model_dump() for a in self.agents],
            "options": [
                {
                    "name": o.name,
                    "description": o.description,
                    "complexity": o.complexity,
                    "files": o.files,
                    "steps": o.steps,
                    "estimated_time": o.estimated_time,
                }
                for o in self.options
            ],
            "recommended": self.recommended,
            "generated_at": self.generated_at.isoformat(),
            "summary": self.summary,
        }


# ---------------------------------------------------------------------------
# Guide generator
# ---------------------------------------------------------------------------

class DeploymentGuideGenerator:
    """Generates deployment packages for multi-agent systems."""

    def generate(
        self,
        agents: List[AgentDefinition],
        project_name: str = "multi-agent-system",
        topology: str = "router",
    ) -> DeploymentPackage:
        """Generate a full deployment package with all options."""
        logger.info("Generating deployment package for '%s' (%d agents)...",
                    project_name, len(agents))

        package = DeploymentPackage(
            project_name=project_name,
            agents=agents,
            summary=f"Multi-agent system with {len(agents)} agents using {topology} topology.",
        )

        # Generate all deployment options
        package.options.append(self._docker_deployment(agents, project_name))
        package.options.append(self._azure_deployment(agents, project_name))
        package.options.append(self._kubernetes_deployment(agents, project_name))
        package.options.append(self._local_deployment(agents, project_name))
        package.options.append(self._agentsystem_deployment(agents, project_name))

        # Recommend based on agent count
        if len(agents) <= 3:
            package.recommended = "docker"
        elif len(agents) <= 8:
            package.recommended = "azure"
        else:
            package.recommended = "kubernetes"

        return package

    # ---- Deployment options ----

    def _docker_deployment(self, agents: List[AgentDefinition], name: str) -> DeploymentOption:
        agent_names = [a.name for a in agents]
        agent_services = "\n".join(
            f"  {agent_name}:\n"
            f"    build: ./agents/{agent_name}\n"
            "    depends_on: [router]"
            for agent_name in agent_names
        )

        dockerfile = f"""FROM python:3.11-slim
WORKDIR /app
RUN pip install fastapi uvicorn httpx pydantic
COPY agents/ /app/agents/
COPY main.py /app/
EXPOSE 8000
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
HEALTHCHECK --interval=30s --timeout=10s CMD curl -f http://localhost:8000/health || exit 1
"""

        compose = f"""version: '3.8'
services:
  router:
    build: .
    ports: ["8000:8000"]
    environment:
      - AGENTS={','.join(agent_names)}
      - OPENAI_API_KEY=${{OPENAI_API_KEY}}
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:8000/health"]
      interval: 30s
{agent_services}
"""

        return DeploymentOption(
            name="docker",
            description="Single-machine deployment using Docker Compose. Best for development and small-scale production.",
            complexity="simple",
            files={
                "Dockerfile": dockerfile,
                "docker-compose.yml": compose,
                ".env.example": "# Copy to .env and fill in:\nOPENAI_API_KEY=your-key-here\n",
            },
            steps=[
                "1. Install Docker and Docker Compose",
                "2. Copy .env.example to .env and fill in your API keys",
                "3. Run: docker-compose up --build -d",
                "4. Verify: curl http://localhost:8000/health",
                "5. Test: curl -X POST http://localhost:8000/chat -H 'Content-Type: application/json' -d '{\"message\":\"hello\"}'",
            ],
            estimated_time="5 minutes",
        )

    def _azure_deployment(self, agents: List[AgentDefinition], name: str) -> DeploymentOption:
        agent_names = [a.name for a in agents]

        return DeploymentOption(
            name="azure",
            description="Azure Container Apps deployment with managed scaling, HTTPS, and monitoring.",
            complexity="moderate",
            files={
                "Dockerfile": f"FROM python:3.11-slim\nWORKDIR /app\nCOPY . /app/\nRUN pip install -r requirements.txt\nEXPOSE 8000\nCMD [\"uvicorn\", \"main:app\", \"--host\", \"0.0.0.0\", \"--port\", \"8000\"]",
                "deploy.sh": f"""#!/bin/bash
# Azure Container Apps Deployment
RESOURCE_GROUP="rg-{name}"
ACR_NAME="acr{name.replace('-','')}"
APP_NAME="{name}"

az group create --name $RESOURCE_GROUP --location eastus2
az acr create --name $ACR_NAME --resource-group $RESOURCE_GROUP --sku Basic
az acr build --registry $ACR_NAME --image {name}:latest .
az containerapp create \\
  --name $APP_NAME \\
  --resource-group $RESOURCE_GROUP \\
  --image $ACR_NAME.azurecr.io/{name}:latest \\
  --registry-server $ACR_NAME.azurecr.io \\
  --target-port 8000 \\
  --ingress external \\
  --env-vars AGENTS='{','.join(agent_names)}' OPENAI_API_KEY=secretref:openai-key
echo "Deployed to: https://$APP_NAME.$(az containerapp show --name $APP_NAME -g $RESOURCE_GROUP --query properties.configuration.ingress.fqdn -o tsv)"
""",
            },
            steps=[
                "1. Install Azure CLI: az login",
                "2. Make deploy.sh executable: chmod +x deploy.sh",
                "3. Run: ./deploy.sh",
                "4. Set secrets: az containerapp secret set --name APP_NAME -g rg-name --secrets openai-key=YOUR_KEY",
                "5. Verify the HTTPS endpoint returned by the script",
            ],
            estimated_time="10 minutes",
        )

    def _kubernetes_deployment(self, agents: List[AgentDefinition], name: str) -> DeploymentOption:
        return DeploymentOption(
            name="kubernetes",
            description="Kubernetes deployment with horizontal pod autoscaling, ingress, and persistent storage.",
            complexity="advanced",
            files={
                "k8s/deployment.yaml": f"""apiVersion: apps/v1
kind: Deployment
metadata:
  name: {name}-router
spec:
  replicas: 2
  selector:
    matchLabels:
      app: {name}-router
  template:
    metadata:
      labels:
        app: {name}-router
    spec:
      containers:
      - name: router
        image: {name}:latest
        ports:
        - containerPort: 8000
        env:
        - name: OPENAI_API_KEY
          valueFrom:
            secretKeyRef:
              name: {name}-secrets
              key: openai-api-key
        resources:
          requests:
            memory: "256Mi"
            cpu: "250m"
          limits:
            memory: "512Mi"
            cpu: "500m"
---
apiVersion: v1
kind: Service
metadata:
  name: {name}-router
spec:
  selector:
    app: {name}-router
  ports:
  - port: 80
    targetPort: 8000
  type: ClusterIP
---
apiVersion: networking.k8s.io/v1
kind: Ingress
metadata:
  name: {name}-ingress
spec:
  rules:
  - host: {name}.example.com
    http:
      paths:
      - path: /
        pathType: Prefix
        backend:
          service:
            name: {name}-router
            port:
              number: 80
""",
                "k8s/hpa.yaml": f"""apiVersion: autoscaling/v2
kind: HorizontalPodAutoscaler
metadata:
  name: {name}-hpa
spec:
  scaleTargetRef:
    apiVersion: apps/v1
    kind: Deployment
    name: {name}-router
  minReplicas: 2
  maxReplicas: 10
  metrics:
  - type: Resource
    resource:
      name: cpu
      target:
        type: Utilization
        averageUtilization: 70
""",
            },
            steps=[
                "1. Build image: docker build -t {name}:latest .",
                "2. Push to registry: docker tag {name}:latest your-registry/{name}:latest && docker push",
                "3. Create secrets: kubectl create secret generic {name}-secrets --from-literal=openai-api-key=YOUR_KEY",
                "4. Apply: kubectl apply -f k8s/",
                "5. Verify: kubectl get pods, kubectl get ingress",
            ],
            estimated_time="20 minutes",
        )

    def _local_deployment(self, agents: List[AgentDefinition], name: str) -> DeploymentOption:
        agent_list = "\n".join(
            f"  - {a.name}: {a.role}" for a in agents
        )
        main_py = '''"""Portable runtime generated by Genesis Engine."""
from __future__ import annotations

import asyncio
import os
import re
from functools import lru_cache

from anthropic import AsyncAnthropic
from azure.identity import (
    DefaultAzureCredential,
    ManagedIdentityCredential,
    get_bearer_token_provider,
)
from fastapi import FastAPI, HTTPException
from openai import AsyncOpenAI
from pydantic import BaseModel

app = FastAPI(title=__TITLE__, version="1.0.0")

AGENTS = __AGENTS__
PROVIDER = os.getenv("GENESIS_LLM_PROVIDER", "azure_openai").strip().lower()
PROVIDER = {"azure": "azure_openai", "openai": "azure_openai",
            "claude": "anthropic"}.get(PROVIDER, PROVIDER)
AUTH_MODE = os.getenv("GENESIS_LLM_AUTH_MODE", "default_credential").strip().lower()
MODEL = (
    os.getenv("GENESIS_LLM_MODEL")
    or (
        os.getenv("ANTHROPIC_MODEL", "claude-sonnet-4-20250514")
        if PROVIDER == "anthropic"
        else os.getenv("AZURE_OPENAI_DEPLOYMENT", "gpt-6.3-astra")
    )
)
STOPWORDS = {"the", "a", "an", "is", "are", "to", "for", "of", "and", "or",
             "my", "i", "me", "you", "it", "this", "that", "with", "on", "in"}

class ChatRequest(BaseModel):
    message: str
    agent: str | None = None

def tokens(text: str) -> set[str]:
    return {word for word in re.findall(r"[a-z0-9]+", text.lower())
            if word not in STOPWORDS and len(word) > 1}

def select_agent(message: str, requested: str | None) -> dict:
    if requested:
        match = next((agent for agent in AGENTS if agent["name"] == requested), None)
        if match is None:
            raise HTTPException(status_code=404, detail=f"Unknown agent: {requested}")
        return match
    message_tokens = tokens(message)
    return max(
        AGENTS,
        key=lambda agent: len(
            message_tokens & tokens(f'{agent["name"]} {agent["role"]}')
        ),
    )

@lru_cache(maxsize=1)
def get_client():
    api_key = (
        os.getenv("GENESIS_LLM_API_KEY", "").strip()
        or os.getenv(
            "ANTHROPIC_API_KEY" if PROVIDER == "anthropic"
            else "AZURE_OPENAI_API_KEY",
            "",
        ).strip()
    )
    if PROVIDER == "anthropic":
        if not api_key:
            raise RuntimeError("An Anthropic API key must be configured")
        return AsyncAnthropic(api_key=api_key)
    if PROVIDER != "azure_openai":
        raise RuntimeError(f"Unsupported LLM provider: {PROVIDER}")
    endpoint = os.getenv("AZURE_OPENAI_ENDPOINT", "").strip()
    if not endpoint:
        raise RuntimeError("AZURE_OPENAI_ENDPOINT must be configured")
    base_url = endpoint.rstrip("/")
    if not base_url.endswith("/openai/v1"):
        base_url += "/openai/v1"
    if AUTH_MODE == "api_key":
        if not api_key:
            raise RuntimeError("An Azure OpenAI API key must be configured")
        credential = api_key
    elif AUTH_MODE == "managed_identity":
        client_id = os.getenv("AZURE_CLIENT_ID", "").strip()
        if not client_id:
            raise RuntimeError("AZURE_CLIENT_ID must be configured")
        sync_token_provider = get_bearer_token_provider(
            ManagedIdentityCredential(client_id=client_id),
            os.getenv("AZURE_OPENAI_TOKEN_SCOPE", "https://ai.azure.com/.default"),
        )
    else:
        sync_token_provider = get_bearer_token_provider(
            DefaultAzureCredential(),
            os.getenv("AZURE_OPENAI_TOKEN_SCOPE", "https://ai.azure.com/.default"),
        )

    async def credential():
        return await asyncio.to_thread(sync_token_provider)

    return AsyncOpenAI(base_url=base_url + "/", api_key=credential)

def is_configured() -> bool:
    if PROVIDER == "anthropic":
        return bool(os.getenv("GENESIS_LLM_API_KEY") or os.getenv("ANTHROPIC_API_KEY"))
    if PROVIDER != "azure_openai" or not os.getenv("AZURE_OPENAI_ENDPOINT"):
        return False
    if AUTH_MODE == "api_key":
        return bool(
            os.getenv("GENESIS_LLM_API_KEY") or os.getenv("AZURE_OPENAI_API_KEY")
        )
    return AUTH_MODE != "managed_identity" or bool(os.getenv("AZURE_CLIENT_ID"))

async def complete(system_prompt: str, user_prompt: str) -> tuple[str, str]:
    client = get_client()
    if PROVIDER == "anthropic":
        response = await client.messages.create(
            model=MODEL,
            max_tokens=4096,
            system=system_prompt,
            messages=[{"role": "user", "content": user_prompt}],
        )
        content = response.content[0].text if response.content else ""
        return content, response.model
    response = await client.responses.create(
        model=MODEL,
        instructions=system_prompt,
        input=user_prompt,
    )
    return response.output_text or "", response.model

@app.get("/health")
async def health():
    return {"status": "alive", "agents": len(AGENTS)}

@app.get("/ready")
async def ready():
    if not is_configured():
        raise HTTPException(status_code=503, detail="The LLM provider is not configured")
    return {"status": "ready", "provider": PROVIDER, "model": MODEL}

@app.post("/chat")
async def chat(req: ChatRequest):
    agent = select_agent(req.message, req.agent)
    tools = [tool["name"] for tool in agent.get("tools", [])]
    tool_notice = (
        "\\n\\nThis portable runtime has no external tool handlers. Do not claim "
        "to have called tools; explain when a configured tool is required."
        if tools else ""
    )
    try:
        content, model = await complete(
            agent["system_prompt"] + tool_notice,
            req.message,
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=f"LLM request failed: {type(exc).__name__}",
        ) from exc
    return {
        "response": content,
        "agent": agent["name"],
        "provider": PROVIDER,
        "model": model,
        "configured_tools": tools,
        "tool_execution_mode": "unavailable" if tools else "none",
    }

@app.get("/agents")
async def list_agents():
    return {
        "agents": [
            {
                "name": agent["name"],
                "role": agent["role"],
                "tools": [tool["name"] for tool in agent.get("tools", [])],
            }
            for agent in AGENTS
        ]
    }

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
'''
        main_py = (
            main_py
            .replace("__TITLE__", repr(name))
            .replace(
                "__AGENTS__",
                repr([a.model_dump() for a in agents]),
            )
        )

        return DeploymentOption(
            name="local",
            description="Run locally with Python + uvicorn. Best for development and testing.",
            complexity="simple",
            files={
                "main.py": main_py,
                "requirements.txt": (
                    "fastapi>=0.115.0\nuvicorn[standard]>=0.30.0\n"
                    "openai>=1.106.0\nanthropic>=0.30.0\n"
                    "azure-identity>=1.25.0\npydantic>=2.0\n"
                ),
                ".env.example": (
                    "# Select azure_openai or anthropic.\n"
                    "GENESIS_LLM_PROVIDER=azure_openai\n"
                    "GENESIS_LLM_MODEL=gpt-6.3-astra\n"
                    "GENESIS_LLM_AUTH_MODE=default_credential\n"
                    "\n# Required for Microsoft Foundry / Azure OpenAI v1.\n"
                    "AZURE_OPENAI_ENDPOINT=https://<resource>.services.ai.azure.com/openai/v1/\n"
                    "AZURE_OPENAI_TOKEN_SCOPE=https://ai.azure.com/.default\n"
                    "\n# Only required when GENESIS_LLM_AUTH_MODE=api_key.\n"
                    "GENESIS_LLM_API_KEY=\n"
                ),
                "README.md": f"""# {name}

Auto-generated multi-agent system with {len(agents)} agents:

{agent_list}

## Quick Start

```bash
pip install -r requirements.txt
# Local Azure development uses DefaultAzureCredential after `az login`.
# Azure hosting should use managed identity and set AZURE_CLIENT_ID.
python main.py
# Visit http://localhost:8000/docs for API documentation
```

The portable runtime executes generated system prompts and deterministic
routing. Configured external tools are listed but intentionally unavailable
until you register real handlers for your environment.
""",
            },
            steps=[
                "1. pip install -r requirements.txt",
                "2. python main.py",
                "3. Open http://localhost:8000/docs",
                "4. Test: curl -X POST http://localhost:8000/chat -H 'Content-Type: application/json' -d '{\"message\":\"hello\"}'",
            ],
            estimated_time="2 minutes",
        )

    def _agentsystem_deployment(self, agents: List[AgentDefinition], name: str) -> DeploymentOption:
        return DeploymentOption(
            name="agentsystem",
            description="Deploy directly to AgentSystem — your enterprise multi-agent platform running on Azure Container Apps.",
            complexity="simple",
            files={
                "agents.json": json.dumps([a.model_dump() for a in agents], indent=2),
                "deploy.sh": f"""#!/bin/bash
# Deploy to AgentSystem
ENDPOINT="${{AGENTSYSTEM_ENDPOINT:-http://localhost:8080}}"
API_KEY="${{AGENTSYSTEM_API_KEY}}"

if [ -z "$API_KEY" ]; then
  echo "Set AGENTSYSTEM_API_KEY environment variable"
  exit 1
fi

# Import agents
for agent_file in agents/*.json; do
  echo "Deploying $agent_file..."
  curl -X POST "$ENDPOINT/v1/agents/import" \\
    -H "Authorization: Bearer $API_KEY" \\
    -H "Content-Type: application/json" \\
    -d @"$agent_file"
done

echo "Deployment complete! Visit $ENDPOINT/dashboard"
""",
            },
            steps=[
                "1. Set AGENTSYSTEM_API_KEY environment variable",
                "2. Set AGENTSYSTEM_ENDPOINT (default: your Azure Container Apps URL)",
                "3. Run: bash deploy.sh",
                "4. Visit the AgentSystem dashboard to see your agents",
            ],
            estimated_time="3 minutes",
        )


__all__ = ["DeploymentGuideGenerator", "DeploymentPackage", "DeploymentOption"]
