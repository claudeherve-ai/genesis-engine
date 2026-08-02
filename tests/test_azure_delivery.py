from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_bicep_preserves_the_serving_revision_during_provisioning() -> None:
    main = (ROOT / "infra" / "main.bicep").read_text()
    module = (ROOT / "infra" / "modules" / "container-app.bicep").read_text()

    assert "param postgresLocation string = location" in main
    assert "environmentName, postgresLocation" in main
    assert "name: 'psql-genesis-${postgresSuffix}'" in main
    assert "location: postgresLocation" in main
    assert "acrPullRoleAssignmentName: existingAcrPullRoleAssignmentName" in main
    assert (
        "keyVaultRoleAssignmentName: "
        "existingKeyVaultRoleAssignmentName"
    ) in main
    assert "mcr.microsoft.com/azuredocs/containerapps-helloworld" not in module
    assert "name: acrPullRoleAssignmentName" in module
    assert "name: keyVaultRoleAssignmentName" in module
    assert "image: existingContainerImage" in module
    assert "revisionName: productionRevisionName" in module
    assert "weight: 100" in module
    assert "activeRevisionsMode: 'Multiple'" in module


def test_workflow_separates_provisioning_deployment_and_traffic_shift() -> None:
    workflow = (ROOT / ".github" / "workflows" / "azure-deploy.yml").read_text()

    assert "azd up" not in workflow
    assert "azd provision --no-prompt" in workflow
    assert "azd deploy api --no-prompt" in workflow
    assert "GENESIS_SMOKE_API_KEY" in workflow
    assert "candidate_weight in 10 50 100" in workflow
    assert 'if [ "$candidate_weight" -eq 100 ]' in workflow
    assert "seq 1 20" in workflow
    assert "trap rollback ERR" in workflow
