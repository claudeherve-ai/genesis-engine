# Genesis Engine

> **AI that builds AI.**

Describe a problem in one sentence. Genesis Engine designs, builds, executes, and tests
a multi-agent system, then either deploys it to a configured target or produces a
functional deployment package. Tool calls in the deterministic TEST sandbox are simulated
and labeled as such; a release is only marked active when a target confirms deployment.

**Version 0.4.0** · FastAPI · Async pipeline · Runs green **offline** (no API keys required for tests/UI).

---

## What it does

You give it a sentence. A 5-stage async pipeline does the rest:

```
ANALYZE  →  ARCHITECT  →  BUILD  →  TEST  →  DEPLOY
   ↓            ↓           ↓        ↓         ↓
 Domain      Agent       Agent    Prompt   Deploy or
 Model      Topology +   Defs +   exec +   package +
           Scenarios    Tool      scored   guides
                        validation transcripts
                          ↻ retry on hallucinated tools / low score (max 3x)
```

### What makes it different
- **Prompt execution with explicit evidence.** TEST runs generated system prompts against
  concrete scenarios and persists visible transcripts. Output and routing checks are real;
  catalog tool handlers are deterministic simulations whose execution mode is recorded.
- **Hallucination gate.** BUILD validates every tool an agent claims to use; hallucinated tools
  trigger a retry. Research is grounded against **live Microsoft Learn docs** (MCP) and a real
  search provider, with **citations** surfaced end-to-end.
- **Production-safe profile.** Production startup fails closed without durable PostgreSQL,
  API auth, persistent encryption, explicit CORS, and a configured LLM provider. The API also
  includes rate limiting, readiness checks, security headers, and Azure Monitor telemetry.
- **Smart & sticky.** Multi-model routing, a persistent knowledge store with grounding, a
  feedback → auto-rebuild loop, and an offline eval regression suite with golden datasets.
- **A platform.** Template/recipe gallery, agent versioning + rollback, human-in-the-loop approval
  gate, and a one-click deploy package (Docker / Compose / Azure Container Apps / Kubernetes).
- **Functional handoff.** The portable package routes requests, executes each generated system
  prompt through Azure OpenAI or Anthropic, exposes readiness, and states when external tool
  handlers are unavailable instead of returning a canned success.

---

## 60-second quickstart (local)

```bash
git clone https://github.com/claudedjale/genesis-engine.git
cd genesis-engine
python -m venv .venv

# Activate the venv:
#   Windows (PowerShell):  .\.venv\Scripts\Activate.ps1
#   macOS / Linux:         source .venv/bin/activate

pip install -e ".[dev]"

# Start the server (serves the UI at http://localhost:8000)
genesis server
```

Open **http://localhost:8000** for the UI, or **http://localhost:8000/docs-guide** for the
full build & deploy guide. The interactive API reference (Swagger) is at **/docs**.

> **Offline mode:** With no LLM keys configured, the server, UI, docs, REST API, and the full
> test suite all run. The build *pipeline* needs an LLM provider (see below) to generate agents,
> but everything else — including auth (open by default), templates, metrics, and the deploy
> package endpoints — works keyless.

---

## Build your first system

### CLI

```bash
# Start the server in one terminal
genesis server --host 0.0.0.0 --port 8000

# In another terminal, kick off a build
genesis build "I need a customer support system with triage, tech support, and billing agents"

# Track a build and list projects
genesis status <build_id>
genesis projects
```

### REST API

```bash
# One-shot: problem -> queued build
curl -X POST http://localhost:8000/v1/generate \
  -H "Content-Type: application/json" \
  -d '{"problem":"Build a support system for my SaaS","target":"local"}'

# -> { "build_id": "...", "project_id": "...", "status": "queued",
#      "status_url": "/v1/builds/<id>", "logs_url": "/v1/builds/<id>/logs" }

# Stream build logs (Server-Sent Events)
curl -N http://localhost:8000/v1/builds/<build_id>/logs

# List validated tools
curl http://localhost:8000/v1/tools

# Get the one-click deploy package
curl http://localhost:8000/v1/builds/<build_id>/deploy-package
```

---

## Run it anywhere

### Docker

```bash
docker build -t genesis-engine:0.4.0 .
docker run -p 8000:8000 \
  -e GENESIS_LLM_PROVIDER=azure_openai \
  -e GENESIS_LLM_AUTH_MODE=api_key \
  -e GENESIS_LLM_API_KEY=$GENESIS_LLM_API_KEY \
  -e AZURE_OPENAI_ENDPOINT=$AZURE_OPENAI_ENDPOINT \
  genesis-engine:0.4.0
```

### Docker Compose

```yaml
services:
  genesis:
    build: .
    ports:
      - "8000:8000"
    environment:
      GENESIS_LLM_PROVIDER: ${GENESIS_LLM_PROVIDER:-azure_openai}
      GENESIS_LLM_MODEL: ${GENESIS_LLM_MODEL}
      GENESIS_LLM_AUTH_MODE: ${GENESIS_LLM_AUTH_MODE:-api_key}
      GENESIS_LLM_API_KEY: ${GENESIS_LLM_API_KEY}
      AZURE_OPENAI_ENDPOINT: ${AZURE_OPENAI_ENDPOINT}
      GENESIS_API_KEYS: ${GENESIS_API_KEYS}      # optional: enables auth
      GENESIS_SECRET_KEY: ${GENESIS_SECRET_KEY}  # optional: Fernet secret encryption
```

```bash
docker compose up --build
```

### Azure Container Apps

The repository includes `azure.yaml`, modular Bicep under `infra/`, and an OIDC GitHub
Actions workflow. The production design reuses the existing Container Apps environment,
ACR, Key Vault, managed identity, and Log Analytics workspace, and provisions PostgreSQL
Flexible Server plus workspace-based Application Insights. The app remains in East US 2;
`AZURE_POSTGRES_LOCATION` is independently configurable and currently targets Central US
because this subscription is restricted from provisioning PostgreSQL in East US 2.
The Container App uses its user-assigned managed identity for Foundry inference with the
least-privilege `Cognitive Services OpenAI User` role; no model API key is required.

```bash
# Configure the AZD values described in .azure/deployment-plan.md, including the
# current serving image and production revision discovered from Container Apps.
azd provision --preview
azd provision --no-prompt
# Verify the managed identity has AcrPull before continuing.
azd deploy api --no-prompt
```

Production deployment remains approval-gated. Validate the Bicep what-if and rotate the
credential identified in the deployment plan before sending traffic to a new revision.
Provisioning pins traffic to the previously healthy revision; the candidate must pass
revision-specific health, readiness, and authenticated session probes before a staged
10% -> 50% -> 100% traffic shift.
Operational release, rollback, credential-rotation, and restore procedures are in
[`docs/operations-runbook.md`](docs/operations-runbook.md).

### Kubernetes

```bash
kubectl create deployment genesis --image=<registry>/genesis-engine:0.4.0
kubectl set env deployment/genesis \
  GENESIS_LLM_PROVIDER=anthropic GENESIS_LLM_MODEL=<model> \
  GENESIS_LLM_AUTH_MODE=api_key \
  GENESIS_LLM_API_KEY=<key>
kubectl expose deployment genesis --port=80 --target-port=8000 --type=LoadBalancer
```

> The **/docs-guide** page (and the Docs button in the UI) contains copy-paste tabs for each of
> these environments, plus troubleshooting and an env-var reference.

---

## Configuration

All configuration is via environment variables. Development remains zero-config. Setting
`GENESIS_ENV=production` enables fail-closed validation and rejects development defaults.

| Variable | Default | Purpose |
|----------|---------|---------|
| `GENESIS_HOST` | `0.0.0.0` | Server bind host |
| `GENESIS_PORT` | `8000` | Server port |
| `GENESIS_DB` | `sqlite:///genesis.db` | Database URL |
| `GENESIS_ENV` | `development` | Runtime safety profile |
| `GENESIS_CORS_ORIGINS` | `http://localhost:8000` | Comma-separated allowed origins |
| `GENESIS_MAX_CONCURRENT_BUILDS` | `2` | Concurrent pipelines per API replica |
| `GENESIS_MAX_QUEUED_BUILDS` | `20` | Process-local admission capacity |
| `GENESIS_LLM_PROVIDER` | `auto` | Primary provider: `azure_openai` or `anthropic` |
| `GENESIS_LLM_MODEL` | provider default | Deployment/model name |
| `GENESIS_LLM_AUTH_MODE` | `auto` | Azure authentication: `managed_identity`, `default_credential`, or `api_key` |
| `GENESIS_LLM_API_KEY` | — | Provider-neutral API key when `GENESIS_LLM_AUTH_MODE=api_key` |
| `AZURE_OPENAI_API_KEY` | — | Legacy/provider-specific Azure OpenAI key |
| `AZURE_OPENAI_ENDPOINT` | — | Foundry v1 endpoint ending in `/openai/v1/` |
| `AZURE_OPENAI_TOKEN_SCOPE` | `https://ai.azure.com/.default` | Microsoft Entra token audience |
| `AZURE_CLIENT_ID` | — | User-assigned managed identity client ID in Azure |
| `ANTHROPIC_API_KEY` | — | Legacy/provider-specific Anthropic key |
| `ANTHROPIC_MODEL` | Claude Sonnet | Anthropic model when generic model is unset |
| `GEMINI_API_KEY` | — | Optional model provider (routing) |
| `DEEPSEEK_API_KEY` | — | Optional model provider (routing) |
| `TAVILY_API_KEY` | — | Real web search (DuckDuckGo fallback when unset) |
| `AGENTSYSTEM_ENDPOINT` | `http://localhost:8000` | Deploy target endpoint |
| `AGENTSYSTEM_API_KEY` | — | Deploy target auth |
| `GENESIS_API_KEYS` | — | `KEY:admin,KEY:user` — enables auth + RBAC (open when unset) |
| `GENESIS_SECRET_KEY` | — | Fernet key for secret encryption in deploy configs |
| `AZURE_KEY_VAULT_URL` | — | Optional Key Vault for secret resolution |
| `APPLICATIONINSIGHTS_CONNECTION_STRING` | — | Enables Azure Monitor OpenTelemetry |
| `GENESIS_RATE_LIMIT` | `600` | Requests/min per key or IP |
| `GENESIS_RATE_BURST` | = rate limit | Burst allowance |
| `GENESIS_OTEL_ENABLED` | `false` | Enable OpenTelemetry tracing |
| `OTEL_EXPORTER_OTLP_ENDPOINT` | — | OTLP traces export endpoint |

### Auth & RBAC
Set `GENESIS_API_KEYS="<adminkey>:admin,<userkey>:user"` to require an `X-API-Key` header.
`admin` keys can approve/reject builds and roll back projects; `user` keys can build and read.
When `GENESIS_API_KEYS` is unset, the API is **open** (anonymous admin) for local dev and tests.

### Current execution boundary

Build admission is bounded but process-local. It protects one replica from overload; it is
not a durable cross-replica queue. A process restart can interrupt an in-flight build, so
high-scale operation should move pipeline execution to a durable worker/lease service.

---

## Key API endpoints

| Method | Path | Description |
|--------|------|-------------|
| POST | `/v1/generate` | One-shot: problem → queued build |
| POST | `/v1/projects` | Create project |
| GET | `/v1/projects` | List projects |
| POST | `/v1/projects/{id}/build` | Trigger build pipeline |
| GET | `/v1/builds/{id}` | Build status |
| GET | `/v1/builds/{id}/logs` | Streaming build logs (SSE) |
| GET | `/v1/builds/{id}/artifacts` | Generated artifacts (incl. transcripts) |
| GET | `/v1/builds/{id}/deploy-package` | One-click deploy package (Docker/Compose/ACA/K8s) |
| GET | `/v1/builds/{id}/approval` | Approval state for a paused build |
| POST | `/v1/builds/{id}/approve` · `/reject` | Human-in-the-loop gate (admin) |
| GET | `/v1/projects/{id}/versions` | Agent version history |
| POST | `/v1/projects/{id}/rollback` | Roll back to a previous version (admin) |
| GET | `/v1/templates` | Recipe / template gallery |
| GET | `/v1/tools` | Validated tool catalog |
| GET | `/v1/metrics` | Cost / token / usage metrics |
| GET | `/health` | Liveness probe |
| GET | `/docs` | Interactive API reference (Swagger) |
| GET | `/docs-guide` | Full build & deploy guide |

---

## Development

```bash
pip install -e ".[dev]"

# Run the full test suite (389 tests, runs fully offline)
python -m pytest -q

# Sanity-check the app imports
python -c "import genesis.api.app"
```

The eval regression suite (`genesis/eval/`) runs against golden JSON datasets with a mocked LLM,
so it stays deterministic and green without any API keys.

---

## License

MIT
