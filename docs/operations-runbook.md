# Genesis Engine Operations Runbook

This runbook covers the production Azure Container Apps deployment prepared by this
repository. Replace every `<placeholder>` before running a command. Production changes
require an approved change window and a tested rollback owner.

## Release gates

1. Confirm `.azure/deployment-plan.md` is `Validated`.
2. Confirm CI passes tests, Bicep compilation, and image build.
3. Rotate the exposed legacy Azure AI credential before creating the new revision.
4. Confirm PostgreSQL backup retention and restore access.
5. Capture the current serving image and healthy revision in
   `AZURE_EXISTING_CONTAINER_IMAGE` and `AZURE_PRODUCTION_REVISION_NAME`.
6. Run `azd provision --no-prompt`, verify `AcrPull` propagation, then run
   `azd deploy api --no-prompt`; never use `azd up` for this release.
7. Confirm the new revision has 0% traffic before probing it.
8. Probe `/health`, `/ready`, and authenticated `/v1/session` on the revision FQDN.
9. Shift traffic 10%, 50%, then 100% while watching errors, latency, queue depth, and LLM cost.

## Required deployment configuration

| Setting | Production requirement |
|---|---|
| `GENESIS_ENV` | `production` |
| `GENESIS_DB` | PostgreSQL with TLS |
| `GENESIS_API_KEYS` | Separate admin and user keys |
| `GENESIS_SECRET_KEY` | Stable Fernet key stored in Key Vault |
| `GENESIS_CORS_ORIGINS` | Explicit HTTPS origin |
| `GENESIS_LLM_PROVIDER` | `azure_openai` or `anthropic` |
| `GENESIS_LLM_MODEL` | Valid deployment/model for the selected provider |
| `GENESIS_LLM_API_KEY` | Key Vault-backed secret |
| `AZURE_OPENAI_ENDPOINT` | Required only for Azure OpenAI |
| `AZURE_POSTGRES_LOCATION` | `centralus`; app resources remain in East US 2 |
| `AZURE_ACR_PULL_ROLE_ASSIGNMENT_NAME` | Existing managed-identity `AcrPull` assignment GUID |
| `AZURE_KEY_VAULT_ROLE_ASSIGNMENT_NAME` | Existing Key Vault assignment GUID |

## Credential rotation

1. Create a replacement key in the provider control plane.
2. Update the `genesis-llm-api-key` Key Vault secret as a new version.
3. Create a new Container Apps revision that references the secret.
4. Verify the revision-specific `/ready` endpoint and run an authenticated build.
5. Shift traffic only after successful verification.
6. Revoke the old provider key and confirm requests continue to succeed.

Never print, export, or paste secret values into command history, logs, issues, or pull
requests.

## Safe revision rollout

```bash
azd env set AZURE_EXISTING_CONTAINER_IMAGE <current-image>
azd env set AZURE_PRODUCTION_REVISION_NAME <current-healthy-revision>
azd provision --no-prompt
# Verify AcrPull is present on the registry before deploying.
azd deploy api --no-prompt
```

The Bicep template keeps 100% traffic on `AZURE_PRODUCTION_REVISION_NAME` and uses
`AZURE_EXISTING_CONTAINER_IMAGE` during provisioning. After deployment, explicitly set
the candidate revision to 0% traffic, probe its revision-specific HTTPS endpoint, and
only then move traffic through 10%, 50%, and 100%. Any failed gate restores 100% traffic
to the recorded production revision.

PostgreSQL runs in Central US because the subscription has an offer restriction for
PostgreSQL Flexible Server in East US 2. This introduces cross-region database latency and
egress exposure; keep the workload low-to-moderate, monitor dependency latency, and request
an East US 2 quota exception before consolidating regions later.

The shared identity already has production RBAC assignments. Their GUIDs are explicit AZD
inputs so Bicep adopts the existing assignments rather than attempting duplicate role
creation or deleting security state.

## Health and diagnostics

- `/health`: process liveness only.
- `/ready`: database, LLM configuration, and executor admission readiness.
- `/v1/session`: authenticated role and queue-mode evidence.
- Application Insights: request failures, dependency latency, traces, and exceptions.
- Log Analytics: Container Apps console and system logs.

Treat repeated readiness failures as a dependency incident, not an application restart
loop. Check PostgreSQL connectivity, Key Vault references, provider endpoint/model, and
managed-identity role assignments before recycling replicas.

## Rollback

1. Stop the traffic increase.
2. Move traffic to the last healthy revision.
3. Confirm `/health`, `/ready`, and authenticated reads.
4. Keep the failed revision at 0% traffic for diagnosis.
5. Do not roll back a database migration unless its documented reverse migration is safe.

Use expand-contract migrations so both old and new revisions remain compatible during the
soak period.

## PostgreSQL recovery

1. Identify the required recovery point and business-approved data-loss window.
2. Restore to a new PostgreSQL server; do not overwrite the source server.
3. Validate schema, row counts, and recent build/project records.
4. Point an inactive Container Apps revision at the restored connection secret.
5. Run smoke tests before shifting traffic.

## Incident priorities

1. Protect credentials and stop unauthorized access.
2. Preserve the last healthy revision and database.
3. Restore authenticated read availability.
4. Re-enable builds only after dependency health is stable.
5. Complete a blameless review within 48 hours with owners for permanent fixes.
