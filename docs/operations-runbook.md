# Genesis Engine Operations Runbook

This runbook covers the production Azure Container Apps deployment prepared by this
repository. Replace every `<placeholder>` before running a command. Production changes
require an approved change window and a tested rollback owner.

## Release gates

1. Confirm `.azure/deployment-plan.md` is `Validated`.
2. Confirm CI passes tests, Bicep compilation, and image build.
3. Confirm production inference uses managed identity and has no dependency on
   the exposed legacy Azure AI credential. Revoke exposed keys through a
   separately approved credential-change procedure.
4. Confirm PostgreSQL backup retention and restore access.
5. Capture the current serving image and healthy revision in
   `AZURE_EXISTING_CONTAINER_IMAGE` and `AZURE_PRODUCTION_REVISION_NAME`.
6. Run `azd provision --no-prompt`, verify `AcrPull` propagation, then run
   `azd deploy api --no-prompt`; never use `azd up` for this release.
7. Confirm the new revision has 0% traffic before probing it.
8. Probe `/health`, `/ready`, and authenticated `/v1/session` on the revision FQDN.
9. Run a representative end-to-end build and require both the TEST and independent
   verification gates to pass. Failed or unparseable verification fails closed.
10. Shift traffic 10%, 50%, then 100% while watching errors, latency, queue depth,
    and LLM cost.
11. After a successful cutover, deactivate obsolete revisions, set
    `GENESIS_PRESERVE_LEGACY_LLM_SECRET=false`, remove the `llm-key` Container App
    secret, unset `GENESIS_LLM_API_KEY` from AZD, and re-run provisioning.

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
| `GENESIS_LLM_AUTH_MODE` | `managed_identity` |
| `AZURE_OPENAI_ENDPOINT` | Foundry v1 endpoint ending in `/openai/v1/` |
| `AZURE_OPENAI_TOKEN_SCOPE` | `https://ai.azure.com/.default` |
| `AZURE_CLIENT_ID` | User-assigned Container App identity client ID |
| `AZURE_FOUNDRY_RESOURCE_GROUP` | Resource group containing the Foundry account |
| `AZURE_FOUNDRY_ACCOUNT_NAME` | Foundry account used for inference |
| `AZURE_FOUNDRY_ROLE_ASSIGNMENT_NAME` | `Cognitive Services OpenAI User` assignment GUID |
| `AZURE_POSTGRES_LOCATION` | `centralus`; app resources remain in East US 2 |
| `AZURE_ACR_PULL_ROLE_ASSIGNMENT_NAME` | Existing managed-identity `AcrPull` assignment GUID |
| `AZURE_KEY_VAULT_ROLE_ASSIGNMENT_NAME` | Existing Key Vault assignment GUID |

## Foundry managed-identity verification

1. Resolve the Container App user-assigned identity principal ID.
2. Confirm it has `Cognitive Services OpenAI User` at the Foundry account scope.
3. Confirm the revision has `GENESIS_LLM_AUTH_MODE=managed_identity`,
   `AZURE_CLIENT_ID`, and the Foundry v1 endpoint.
4. Probe the revision-specific `/ready` endpoint and run an authenticated build.
5. Shift traffic only after successful verification.
6. Confirm no `GENESIS_LLM_API_KEY` environment variable or `llm-key` secret is
   attached to the new revision.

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

After 100% cutover, persist the candidate image and revision as the new AZD production
state. Deactivate rollback revisions before removing `llm-key`; Azure rejects secret
removal while any active revision still references it. Re-provision with
`GENESIS_PRESERVE_LEGACY_LLM_SECRET=false`, then verify that the only active revision is
healthy at 100% traffic and that neither the secret nor `GENESIS_LLM_API_KEY` exists.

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
