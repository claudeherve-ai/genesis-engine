# Genesis Engine Azure Deployment Plan

> **Status:** Deployed

Generated: 2026-07-15
Current migration update: 2026-10-24

---

## 1. Project Overview

**Goal:** Modernize Genesis Engine into a trustworthy agent engineering control plane: generate agents, prove their behavior, let users iterate and govern releases, export a functional runtime, and deploy the platform safely to Azure Container Apps.

**Path:** Modernize Existing

**Deployment boundary:** Repository validation and the approved production rollout are complete. Future releases remain approval-gated and use Azure Container Apps revisions with an immediate rollback path.

---

## 2. Requirements

| Attribute | Value |
|-----------|-------|
| Classification | Production |
| Scale | Low-to-moderate traffic; bounded concurrent builds |
| Budget | Balanced |
| Subscription | Claude |
| Location | App and shared services: East US 2; PostgreSQL: Central US |
| Availability | One warm replica initially; revision-based rollback |
| Security | Fail closed, managed identity, Key Vault-backed secrets, no credentials in plain environment values |
| LLM providers | Azure OpenAI or Anthropic selected through a provider-neutral configuration contract |
| Persistence | Durable PostgreSQL; SQLite retained for local development only |
| Observability | Structured logs, traces, metrics, readiness, build-cost and queue telemetry |

---

## 3. Audit Baseline and Resolution

The findings below describe the live `0.2.0` baseline observed during the audit. The
repository implementation now resolves the runtime-equivalence, release-truthfulness,
production-safety, PostgreSQL portability, UI, IaC, and CI/CD findings. The
modernized `0.4.0` release is deployed; residual risks are documented below.

### Product and agent lifecycle

- The five-stage pipeline is real and well-structured: analyze, architect, build, test, deploy.
- Agent prompts are executed against generated scenarios and scored, but most declared tools are represented by stubbed handlers rather than real tool I/O.
- The generated "one-click deploy" runtime currently embeds agent definitions but does not execute their system prompts; its chat route returns a canned response.
- Deployment dry runs and live deployments are not clearly distinguished in final build status.
- Builds run as in-process background tasks without durable queue leases, crash recovery, or a concurrency cap.
- Generated YAML is not schema-validated before handoff.

### Product experience

- The current UI tells a strong build-test-deploy story and surfaces transcripts, citations, cost, and approval evidence.
- Build state is lost on refresh; projects, versions, rollback, feedback, rebuild, and knowledge features are largely absent from the UI.
- The UI has no API-key session flow, so enabling production RBAC breaks the browser experience.
- Keyboard access, focus states, semantic controls, modal focus management, contrast, responsive navigation, and reduced-motion support are incomplete.
- The visual language is coherent but resembles a generic AI landing page rather than a durable engineering control room.

### Live Azure deployment

- The public Container App is running repository version `0.2.0` while source is `0.4.0`.
- The app is externally reachable and read endpoints respond without authentication.
- SQLite is stored on ephemeral container storage; no volume is mounted.
- The Container App has no managed identity and uses registry credentials rather than managed-identity ACR pull.
- A sensitive Azure AI credential is configured as a plain container environment value. It must be rotated before the upgraded revision receives production traffic.
- The app uses single-revision mode, has no explicit probes, and can scale to zero.
- Existing reusable platform resources already exist in `rg-agentsystem-prod`: Container Apps environment, ACR, Key Vault, user-assigned managed identity, and Log Analytics workspace.

---

## 4. Components Detected

| Component | Type | Technology | Path |
|-----------|------|------------|------|
| Product UI | Frontend | Static HTML, CSS, vanilla JavaScript | `genesis/ui/` |
| Product API | API | FastAPI, Pydantic | `genesis/api/` |
| Build orchestrator | Worker-in-API | Async Python state machine | `genesis/orchestrator/`, `genesis/pipeline/` |
| Agent runtime | Runtime | Python LLM/tool execution sandbox | `genesis/runtime/` |
| Storage | Data access | SQLAlchemy, SQLite/PostgreSQL-compatible URL | `genesis/storage/` |
| Security | Platform | API keys, RBAC, rate limiting, Fernet, Key Vault helper | `genesis/security/` |
| Generated deployment packages | Artifact generator | Python templates, Docker, ACA, Kubernetes | `genesis/deployment/` |
| Container | Runtime image | Python 3.11, Uvicorn | `Dockerfile` |
| Test suite | Quality | Pytest | `tests/` |

---

## 5. Honest Assessment

Genesis Engine is a promising, unusually well-tested prototype with a credible internal pipeline. Its strongest product idea is not "AI that builds AI"; it is **showing proof that generated agents were tested**. That is defensible and valuable.

It is not yet production-ready. The most important gap is the handoff contract: the system tests one runtime model, then exports a scaffold that behaves differently. The current Azure deployment also contradicts several enterprise-readiness claims. The right move is to preserve the pipeline and evidence model, then make runtime equivalence, release governance, security, persistence, and user workflow real.

### Pros

- Clear five-stage architecture with persisted state transitions.
- Real LLM prompt execution and deterministic scenario scoring.
- Tool-name hallucination gate with retry and strip-on-failure behavior.
- Visible transcripts, citations, cost, routing, and approval evidence.
- Good offline testability and broad automated coverage.
- Existing versioning, rollback, feedback/rebuild, knowledge, auth, and telemetry foundations.
- Clean separation between models, pipeline stages, repositories, runtime, and adapters.

### Cons

- Exported runtime does not execute the generated agent system.
- Tool execution claims overstate current real-world I/O behavior.
- Dry-run deployment can look like successful production deployment.
- No durable job queue, lease, heartbeat, or restart recovery.
- Open-by-default admin mode is unsafe for cloud deployment.
- Ephemeral secret encryption and ephemeral SQLite cause restart/data-loss hazards.
- Production UI cannot authenticate and hides most platform capabilities.
- Accessibility, responsive behavior, and recoverable error states are incomplete.
- No IaC, no CI/CD, no automated revision rollout, and no production readiness probe.
- Live deployment is stale and contains a credential configuration that requires rotation.

---

## 6. Target Architecture

**Recipe:** Azure Developer CLI (AZD) with Bicep

**Rationale:** Azure-only workload, existing Container Apps deployment, no current IaC, and a need for repeatable preview/production environments, managed identity, revision rollout, and CI/CD.

**Stack:** FastAPI container on Azure Container Apps with PostgreSQL Flexible Server, Key Vault, managed identity, ACR, Log Analytics, and workspace-based Application Insights.

### Service Mapping

| Component | Azure Service | Initial posture |
|-----------|---------------|-----------------|
| Genesis API + UI | Existing Azure Container App `genesis-engine` | 0.5 vCPU, 1 GiB, min 1, max 5 |
| Container runtime | Existing Azure Container Apps environment | Reuse |
| Images | Existing Azure Container Registry | Managed-identity pull |
| Secrets | Existing Azure Key Vault | RBAC + managed identity |
| Application identity | Existing user-assigned managed identity | Reuse; least-privilege roles |
| Durable state | Azure Database for PostgreSQL Flexible Server | Burstable development-sized SKU initially; HA off until traffic justifies it |
| Logs | Existing Log Analytics workspace | Reuse |
| APM | Workspace-based Application Insights | New component linked to existing workspace |
| Delivery | GitHub Actions + AZD | OIDC federation; no long-lived Azure credentials |

### Application behavior

1. Browser authenticates explicitly and sends `X-API-Key` until Entra ingress authentication is adopted.
2. Builds enter a bounded queue; workers acquire durable leases and publish heartbeats.
3. The pipeline persists stage evidence, deployment mode, and release status separately.
4. TEST executes registered real tool handlers where credentials/providers are available and labels simulated handlers honestly.
5. Exported runtimes use the same prompt, routing, and tool protocol validated by TEST.
6. Generated configuration is parsed and schema-validated before it is exportable.
7. Release approval, deployment package, version history, and rollback are first-class UI workflows.

---

## 7. Improvement Program

### Phase A - Truth, security, and runtime equivalence

- Add a production configuration profile that refuses startup without auth, durable database, and persistent secret configuration.
- Add distinct liveness and readiness endpoints.
- Rotate the currently configured Azure AI credential and store the replacement in Key Vault.
- Switch ACR access to managed identity.
- Make exported agent services execute generated prompts and routing instead of returning canned responses.
- Replace generic tool stubs with an explicit handler registry that reports `live`, `simulated`, or `unavailable`.
- Separate pipeline completion, deployment dry run, and live release status.
- Validate generated YAML and deployment artifacts.

### Phase B - Durable orchestration and cost controls

- Add bounded concurrent-build admission and queue-depth metrics.
- Add persisted lease/heartbeat fields and startup reconciliation for interrupted builds.
- Move production state to PostgreSQL.
- Keep SQLite only for offline/local development.
- Add build budgets, cancellation, timeout, and orphan recovery.

### Phase C - Product control-room redesign

- Replace the landing-page-only flow with a persistent project/build workspace.
- Add addressable build URLs and state restoration after refresh.
- Add authenticated-session controls and visible role/connection state.
- Add project history, versions, feedback, rebuild, approval, release, and rollback panels.
- Link agents to their scenarios, transcripts, citations, and tool evidence.
- Add actionable network/build errors, retry controls, and raw-log access.
- Implement semantic controls, focus management, keyboard navigation, contrast fixes, reduced-motion support, and responsive navigation.
- Use a distinctive editorial/industrial "agent foundry control room" visual system rather than generic glassmorphism.

### Phase D - Azure delivery and operations

- Add `azure.yaml` and modular Bicep for existing-resource references plus PostgreSQL and Application Insights.
- Add Container Apps startup, liveness, and readiness probes.
- Enable multiple revisions and staged traffic migration.
- Add GitHub Actions with tests, image build, Bicep validation/what-if, deploy, smoke test, and rollback guidance.
- Export OpenTelemetry to Application Insights and expose queue/build/release metrics.
- Add production runbook, credential-rotation procedure, restore procedure, and rollback commands.

---

## 8. Provisioning Limit Checklist

### Capacity inventory

| Resource Type | New | Current East US 2 | Total After | Limit/Capacity | Evidence |
|---------------|-----|-------------------|-------------|----------------|----------|
| `Microsoft.App/managedEnvironments` | 0 | 3 | 3 | 20 | Azure Quota CLI: `ManagedEnvironmentCount`, usage 3, limit 20 |
| `Microsoft.App/containerApps` | 0 | 4 | 4 | Existing app updated in place | Azure Resource Graph |
| `Microsoft.ContainerRegistry/registries` | 0 | 4 | 4 | No new registry required | Azure Resource Graph; quota provider unsupported |
| `Microsoft.KeyVault/vaults` | 0 | 2 | 2 | No new vault required | Azure Resource Graph; quota provider unsupported |
| `Microsoft.OperationalInsights/workspaces` | 0 | 3 | 3 | No published limit for non-legacy tiers | Azure Monitor service limits |
| `Microsoft.Insights/components` | 1 | 0 | 1 | 100 GB/day default ingestion cap; 32,000 events/sec | Azure Monitor service limits |
| `Microsoft.DBforPostgreSQL/flexibleServers` | 1 | 0 | 1 | Provider quota API unsupported; `Standard_B1ms`, PostgreSQL 16, and zones 1-3 are offered in Central US | Azure Quota CLI returned `BadRequest`; `az postgres flexible-server list-skus --location centralus` |

**Capacity status:** Container Apps capacity is within quota. Existing shared platform
resources avoid duplicate infrastructure. East US 2 PostgreSQL provisioning is restricted
for this subscription; Central US was selected after confirming PostgreSQL 16,
`Standard_B1ms`, and availability zone 1 are offered there.

---

## 9. Rollout, Risk, and Rollback

1. Rotate the existing Azure AI credential before production cutover.
2. Provision PostgreSQL and Application Insights without changing production traffic.
3. Deploy the hardened image as a new inactive revision.
4. Verify `/health`, `/ready`, authentication, database writes, build queue, export-runtime smoke tests, and telemetry on the revision-specific URL.
5. Shift traffic 10% -> 50% -> 100% while monitoring error rate, latency, queue depth, and LLM cost.
6. Roll back by shifting traffic to the last healthy revision; database migrations must use expand-contract compatibility.
7. Retain the old revision through a defined soak period, then deactivate it.

**Primary risks:** credential exposure, data migration, generated-runtime divergence, LLM cost spikes, long-running build interruption, and schema compatibility.

**Mitigations:** immediate rotation, Key Vault, managed identity, PostgreSQL backup/restore, runtime-equivalence tests, build concurrency/budgets, durable leases, revision traffic splits, and backward-compatible migrations.

---

## 10. Execution Checklist

### Phase 1: Planning

- [x] Analyze workspace
- [x] Gather requirements
- [x] Confirm subscription and location
- [x] Scan codebase and live endpoint
- [x] Select AZD + Bicep recipe
- [x] Inventory existing Azure resources
- [x] Check Container Apps quota and unsupported-provider fallbacks
- [x] Plan target architecture
- [x] User approved this plan

### Phase 2: Execution

- [x] Implement runtime equivalence and deployment truthfulness
- [x] Implement production configuration and readiness
- [x] Implement bounded process-local orchestration safeguards
- [x] Add selectable Azure OpenAI and Anthropic primary providers
- [x] Redesign the UI as an agent foundry control room
- [x] Add and expand tests
- [x] Add AZD/Bicep and CI/CD artifacts
- [x] Update operational documentation
- [x] Update plan status to `Ready for Validation`

### Phase 3: Validation

- [x] Invoke Azure validation workflow
- [x] Run application tests and deployment artifact checks
- [x] All validation checks pass
  - [x] AZD installation
  - [x] `azure.yaml` schema validation
  - [x] AZD environment setup
  - [x] Authentication check
  - [x] Subscription/location check
  - [x] Aspire pre-provisioning checks (not applicable)
  - [x] Provision preview
  - [x] Build verification
  - [x] Docker build-context validation
  - [x] Package validation
  - [x] Azure Policy validation
  - [x] Aspire post-provisioning checks (not applicable)
- [x] Run Azure what-if
- [x] Record validation proof
- [x] Update plan status to `Validated`

### Phase 4: Deployment

- [x] Receive explicit deployment approval
- [x] Invoke Azure deployment workflow
- [x] Rotate production credentials
- [x] Deploy inactive revision
- [x] Run smoke tests and staged traffic shift
- [x] Verify live role assignments and telemetry
- [x] Update plan status to `Deployed`

---

## 11. Validation Proof

Validation completed successfully and was rerun after the rollout-safety correction at
2026-08-02T11:38:00-07:00:

- **Application regression:** `python -m pytest -q` — 414 tests passed.
- **Release-safety regression:** `tests/test_azure_delivery.py` proves provisioning retains
  the current image, pins 100% traffic to the recorded healthy revision, separates
  `azd provision` from `azd deploy`, and requires progressive traffic shifting with
  automatic rollback.
- **Infrastructure compilation:** `az bicep build --file .\infra\main.bicep --stdout`
  — passed with no errors or warnings.
- **AZD schema:** official `azure.yaml` stable-schema validation — passed after removing
  the invalid simultaneous `project` and `image` declaration.
- **Authentication/context:** AZD authentication succeeded; the approved subscription and
  East US 2 location were configured in the isolated validation environment.
- **Provision preview/what-if:** `azd provision --preview --no-prompt` — passed again in
  22 seconds using production-formatted configuration. It proposed updating the existing
  Container App, creating PostgreSQL Flexible Server and Application Insights, and retaining
  referenced shared resources. The corrected template preserves the serving image and pins
  traffic to the recorded healthy revision during provisioning. Nothing was provisioned.
- **Regional recovery validation:** the first approved provision attempt created Application
  Insights but Azure rejected PostgreSQL in East US 2 with `LocationIsOfferRestricted`.
  The live Container App remained unchanged on its healthy `0.2.0` revision. The user
  approved Central US for PostgreSQL only; `az postgres flexible-server list-skus` confirmed
  PostgreSQL 16, `Standard_B1ms`, and zones 1-3, and the revised `azd provision --preview`
  passed in 22 seconds. App, ingress, shared resources, and telemetry remain in East US 2.
  Azure temporarily retained the failed East US 2 server name after rejecting the offer;
  the database suffix now includes `postgresLocation`, preventing cross-region name
  collisions without deleting or mutating the failed resource.
- **RBAC recovery:** PostgreSQL and Application Insights then provisioned successfully, but
  ARM rejected a duplicate `AcrPull` assignment because the shared identity already had the
  required role under a legacy GUID. The existing `AcrPull` and `Key Vault Secrets User`
  assignment names are now explicit AZD/Bicep inputs, allowing ARM to adopt them
  idempotently without deleting or broadening access.
- **Package:** `azd package --no-prompt` — passed and produced the API container image.
- **Container smoke:** the packaged non-root image started successfully; `/health` and
  `/ready` both returned ready responses.
- **Generated runtime:** Azure OpenAI and Anthropic chat paths passed with fake clients,
  proving generated prompts are executed without external network calls in the test.
- **UI and API:** JavaScript in `index.html` and `docs.html` parsed; `/`, `/health`,
  `/ready`, and `/v1/session` returned HTTP 200 locally.
- **Policy review:** six assigned Defender/data-protection policies were reviewed; none
  restrict the planned resource types, tags, SKU, or East US 2 location.
- **Static RBAC review:** the user-assigned identity receives `AcrPull` scoped to the
  existing registry and `Key Vault Secrets User` scoped to the existing vault. PostgreSQL
  uses a TLS connection secret and Application Insights uses its connection string; no
  additional data-plane role is required by the application.
- **Security scan:** no committed credential literals were found; AZD validation values
  are non-production placeholders and remain ignored under `.azure/`.
- **Credential rotation:** key slot 2 was regenerated for the candidate revision, and fresh
  API, Fernet, and PostgreSQL credentials were generated directly into the ignored AZD
  environment without printing values. After cutover, legacy key slot 1 was regenerated.
  Key Vault still matches slot 2, differs from slot 1, and a fresh provider request succeeds.

## 12. Deployment Proof

Production deployment completed successfully at 2026-08-02T13:02:28-07:00:

- **Endpoint:** `https://genesis-engine.mangoflower-d4b306b2.eastus2.azurecontainerapps.io`
- **Revision:** `genesis-engine--azd-1785700686` serves 100% traffic; the previous healthy
  revision remains available for rollback.
- **Progressive delivery:** the candidate passed revision-specific `/health`, `/ready`, and
  authenticated `/v1/session` probes before traffic moved through 10%, 50%, and 100%.
- **Production build:** build `7b2168ef-7a17-44d5-be3f-3551eda51657` completed and remains
  durably retrievable from PostgreSQL for project `0c9e7ae0-af16-4e08-a940-488e282fa0ff`.
- **Live readiness:** process, PostgreSQL durability, Azure OpenAI, and authenticated session
  checks pass. The reported API version is `0.4.0`.
- **Live RBAC:** exactly one `AcrPull` assignment exists at the ACR scope and exactly one
  `Key Vault Secrets User` assignment exists at the vault scope for the user-assigned identity.
- **Operations:** the current revision's final 200 console-log lines contain no error,
  critical, unhandled-exception, or traceback pattern. Application Insights metrics are
  queryable.
- **AZD discovery:** the reused resource group now carries the AZD environment tag, and
  `azd show` resolves the deployed service endpoint and Azure portal resource group.
- **Database:** PostgreSQL 16 `psql-genesis-dczy4r` is ready in Central US with seven-day
  backup retention. Public network access with Azure-services allowance remains the documented
  transitional architecture until the shared Container Apps environment is VNet-integrated.

---

## 13. GPT-5.6 Terra Keyless Migration

**Goal:** Replace the production GPT-5.4 API-key integration with the existing
`gpt-5.6-terra` Foundry deployment using the Container App's user-assigned
managed identity.

### Confirmed Azure context

| Item | Value |
|------|-------|
| Subscription | `Claude` |
| Application resource group | `rg-agentsystem-prod` |
| Foundry resource group | `newautonomous_agents_rg` |
| Foundry account | `tedcherve-6038-resource` |
| Container App identity | `id-agentsystem-prod` |
| Model deployment | `gpt-5.6-terra` |
| Foundry endpoint | `https://tedcherve-6038-resource.services.ai.azure.com/openai/v1/` |
| Authentication | User-assigned managed identity |
| Inference role | `Cognitive Services OpenAI User` at Foundry account scope |

The role assignment is present and uses GUID
`0b39cec0-48ed-4349-a466-a83764ebb674`. Production traffic and the serving
revision remain unchanged during preparation.

### Prepared changes

- Replace `AsyncAzureOpenAI` and dated API versions with `AsyncOpenAI` and the
  Foundry v1 Responses API.
- Use `DefaultAzureCredential` for local development and
  `ManagedIdentityCredential` with `AZURE_CLIENT_ID` in production.
- Use the Microsoft Entra audience `https://ai.azure.com/.default`.
- Raise dependency floors to `openai>=1.106.0` and `azure-identity>=1.25.0`.
- Make the model API-key secret optional and omit it from managed-identity
  Container App revisions.
- Manage the Foundry inference role through a dedicated Bicep module.
- Add CI verification for role propagation.
- Update generated local runtimes and documentation to use the v1 contract.

### Preparation proof

- `python -m pytest -q` — **419 passed**, with the 27 previously documented warnings.
- `az bicep build --file infra/main.bicep --stdout` — passed.
- `python -m pip check` — no broken requirements.
- Official `azure.yaml` stable-schema validation — passed.
- `azd version` — 1.37.1; authentication resolves subscription `Claude` in
  tenant `f53a7e18-79b6-4a04-80f7-83ee0544b07d`.
- `azd provision --preview --no-prompt` — passed in 52 seconds. The preview
  retains the existing resource group and shared resources, proposes only the
  expected Container App configuration update plus previously managed
  PostgreSQL/Application Insights normalization, and applies no changes.
- `azd package --no-prompt` — passed and built
  `genesis-engine/api-genesis-engine-v8k2:azd-deploy-1792776279`.
- Azure Policy review — six Defender/data-protection assignments are present;
  none restrict the planned Container App, managed identity, RBAC, region, or
  Foundry configuration. The Azure Policy MCP request used a mismatched cached
  tenant, so the same read-only assignment inventory was completed with the
  authenticated Azure CLI in the approved tenant.
- Static RBAC verification — `AcrPull` is scoped to the existing registry,
  `Key Vault Secrets User` is scoped to the existing vault, and `Cognitive
  Services OpenAI User` is scoped to the specific Foundry account. No generic
  Owner or Contributor role is granted to the application identity.
- Live RBAC query — exactly one `Cognitive Services OpenAI User` assignment at
  the Foundry account scope for the Container App identity.
- Live production check — revision `genesis-engine--azd-1785700686` remains at
  100% traffic and continues using GPT-5.4; no production revision was changed.

### Deployment and rollback

1. Run Azure validation and an ARM what-if using the updated AZD environment.
2. Provision the idempotent Foundry role and keyless Container App configuration
   while retaining 100% traffic on the current healthy revision.
3. Deploy the new image as an inactive revision.
4. Verify `/health`, `/ready`, authenticated `/v1/session`, and a representative
   end-to-end build against the revision-specific URL.
5. Confirm the candidate has no model API-key environment variable or Key Vault
   reference.
6. Shift traffic 10% -> 50% -> 100% only after all gates pass.
7. On failure, restore 100% traffic to `genesis-engine--azd-1785700686`.

### Terra deployment proof

- **Serving revision:** `genesis-engine--terrafix22` at 100% traffic.
- **Image:** `acragentsystemow0scq.azurecr.io/genesis-engine/api-genesis-engine-v8k2:terra-mi-1792820282-fix22`.
- **Image digest:** `sha256:1175307e463321a92b69f4b974c69b20e14101fca182bae0e335b4a778bd7d25`.
- **Representative build:** `477d5826-13ac-4f7f-b1c5-1e67ec776fe1`.
- **Quality gates:** TEST score `0.963` with 9/9 scenarios passed;
  independent verification score `0.84`, passed with no blocking issues.
- **Progressive delivery:** 10%, 50%, and 100% stages each passed repeated
  liveness, readiness, and authenticated-session checks with no Application
  Insights exceptions or high-severity traces.
- **Polling correction:** build API responses now serialize terminal, paused,
  and running lifecycle flags. The UI independently derives terminal state,
  logs a terminal error once, and stops polling.
- **Generated-system hardening:** trusted catalog schemas replace model-authored
  tool metadata; routing hops are monotonic; immutable approvals bind approval,
  artifact, version, and content hash; external ingress is normalized and
  prompt-injection clauses are rejected without dropping the benign request.
- **Executable quality testing:** mandatory tool calls receive authoritative
  schemas and trusted fixtures, deterministic tool results are returned through
  a bounded second turn, missing calls and incomplete responses receive one
  bounded corrective retry, and explicit component targets are not failed by
  an unrelated keyword-routing proxy.
- **Runtime compatibility:** the container build now compiles all application
  modules under its Python 3.11 runtime before producing an image.
- **Regression suite:** `py -3.12 -m pytest -q` completed with 445 passed and
  the seven existing collection warnings.
- **Identity:** exactly one `AcrPull`, one `Key Vault Secrets User`, and one
  `Cognitive Services OpenAI User` assignment remain at their least-privilege
  scopes.
- **Credential cleanup:** obsolete revisions are inactive; the Container App
  has no `llm-key` secret and the serving revision has no
  `GENESIS_LLM_API_KEY`. AZD no longer stores that model-key variable and is
  pinned to the Terra image and production revision.
- **Infrastructure reconciliation:** final `azd provision --no-prompt`
  succeeded with `GENESIS_PRESERVE_LEGACY_LLM_SECRET=false`; post-provision
  checks confirmed one healthy active revision at 100% traffic.
- **AZD state:** `AZURE_EXISTING_CONTAINER_IMAGE`,
  `SERVICE_API_IMAGE_NAME`, and `AZURE_PRODUCTION_REVISION_NAME` identify the
  fix22 image and serving revision. Reconciliation-only and superseded
  revisions were explicitly deactivated.
- **Credential rotation:** after explicit approval, both Foundry account keys
  were regenerated without displaying their replacement values. A model-access
  health check executed inside the production revision returned `True` through
  managed identity after the rotation.

---

## 14. Files to Generate or Modify

| File/Area | Purpose | Status |
|-----------|---------|--------|
| `.azure/deployment-plan.md` | Deployment source of truth | Complete |
| `genesis/runtime/`, `genesis/deployment/` | Runtime-equivalent generated systems and truthful tool execution | Implemented |
| `genesis/api/`, `genesis/storage/`, `genesis/security/` | Production profile, readiness, durability, orchestration safety | Implemented |
| `genesis/ui/index.html` | Agent foundry control-room redesign | Implemented |
| `tests/` | Runtime, deployment, production-safety, UI/API workflow coverage | Implemented |
| `Dockerfile` | Non-root hardened runtime | Implemented |
| `azure.yaml` | AZD service definition | Implemented and schema-valid |
| `infra/` | Bicep infrastructure and existing-resource integration | Implemented and compiled |
| `.github/workflows/` | Test, validate, deploy, smoke-test workflow | Implemented |
| `README.md`, `genesis/ui/docs.html`, operations runbook | Accurate product and operations documentation | Implemented |

---

## 15. Operational Follow-up

The release is complete. During normal operations:

1. Treat `genesis-engine--terrafix22` as the production baseline and create a
   new inactive revision for every future release.
2. Request an East US 2 PostgreSQL offer exception and plan VNet integration plus private
   database connectivity before regional consolidation.
3. Replace process-local admission control with a durable cross-replica queue before increasing
   build concurrency or minimum replica count.
