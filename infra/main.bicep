targetScope = 'subscription'

@description('AZD environment name used for tags and deterministic resource names.')
param environmentName string
param location string
@description('PostgreSQL region; may differ when subscription offers are restricted.')
param postgresLocation string = location

@description('Existing resource group that contains the shared platform resources.')
param existingResourceGroupName string
param existingContainerAppsEnvironmentName string
param existingContainerRegistryName string
param existingKeyVaultName string
param existingIdentityName string
param existingLogAnalyticsWorkspaceName string
@description('Resource group containing the Microsoft Foundry account.')
param foundryResourceGroupName string
@description('Existing Microsoft Foundry account used for model inference.')
param foundryAccountName string
@description('Name of the Cognitive Services OpenAI User assignment for the app identity.')
param foundryRoleAssignmentName string
@description('Name of the existing AcrPull role assignment for the managed identity.')
param existingAcrPullRoleAssignmentName string
@description('Name of the existing Key Vault Secrets User role assignment.')
param existingKeyVaultRoleAssignmentName string
@minLength(1)
param existingContainerImage string
@minLength(1)
param productionRevisionName string
@allowed([
  'azure_openai'
  'anthropic'
])
param llmProvider string = 'azure_openai'
param llmModel string
@allowed([
  'api_key'
  'default_credential'
  'managed_identity'
])
param llmAuthMode string = 'managed_identity'
@description('Temporarily retain the legacy Container App LLM secret while rollback revisions still reference it.')
param preserveLegacyLlmSecret bool = false
@description('Key Vault secret name used by rollback revisions during a keyless migration.')
param legacyLlmSecretName string = 'genesis-llm-api-key'
param azureOpenAIEndpoint string
param azureOpenAITokenScope string = 'https://ai.azure.com/.default'
param postgresAdminLogin string

@secure()
param postgresAdminPassword string
@secure()
param genesisApiKeys string
@secure()
param genesisSecretKey string
@secure()
param llmApiKey string = ''

var suffix = take(uniqueString(subscription().id, environmentName, location), 6)
var postgresSuffix = take(
  uniqueString(subscription().id, environmentName, postgresLocation),
  6
)
var tags = {
  'azd-env-name': environmentName
  workload: 'genesis-engine'
  managedBy: 'azd'
}

resource existingResourceGroup 'Microsoft.Resources/resourceGroups@2024-03-01' existing = {
  name: existingResourceGroupName
}

module foundryRbac './modules/foundry-rbac.bicep' = {
  name: 'foundry-rbac-${suffix}'
  scope: resourceGroup(foundryResourceGroupName)
  params: {
    foundryAccountName: foundryAccountName
    managedIdentityResourceGroupName: existingResourceGroupName
    managedIdentityName: existingIdentityName
    roleAssignmentName: foundryRoleAssignmentName
  }
}

module postgres './modules/postgres.bicep' = {
  name: 'postgres-${postgresSuffix}'
  scope: existingResourceGroup
  params: {
    name: 'psql-genesis-${postgresSuffix}'
    location: postgresLocation
    tags: tags
    administratorLogin: postgresAdminLogin
    administratorPassword: postgresAdminPassword
  }
}

module monitoring './modules/monitoring.bicep' = {
  name: 'monitoring-${suffix}'
  scope: existingResourceGroup
  params: {
    name: 'appi-genesis-${suffix}'
    location: location
    tags: tags
    logAnalyticsWorkspaceName: existingLogAnalyticsWorkspaceName
  }
}

module secrets './modules/secrets.bicep' = {
  name: 'secrets-${suffix}'
  scope: existingResourceGroup
  params: {
    name: existingKeyVaultName
    location: location
    tags: tags
    postgresConnectionString: 'postgresql+psycopg://${postgresAdminLogin}:${uriComponent(postgresAdminPassword)}@${postgres.outputs.fqdn}:5432/genesis?sslmode=require'
    genesisApiKeys: genesisApiKeys
    genesisSecretKey: genesisSecretKey
    llmAuthMode: llmAuthMode
    llmApiKey: llmApiKey
  }
}

module api './modules/container-app.bicep' = {
  name: 'api-${suffix}'
  scope: existingResourceGroup
  params: {
    name: 'genesis-engine'
    location: location
    tags: union(tags, { 'azd-service-name': 'api' })
    containerAppsEnvironmentName: existingContainerAppsEnvironmentName
    containerRegistryName: existingContainerRegistryName
    keyVaultName: existingKeyVaultName
    managedIdentityName: existingIdentityName
    acrPullRoleAssignmentName: existingAcrPullRoleAssignmentName
    keyVaultRoleAssignmentName: existingKeyVaultRoleAssignmentName
    existingContainerImage: existingContainerImage
    productionRevisionName: productionRevisionName
    llmProvider: llmProvider
    llmModel: llmModel
    llmAuthMode: llmAuthMode
    preserveLegacyLlmSecret: preserveLegacyLlmSecret
    legacyLlmSecretName: legacyLlmSecretName
    azureOpenAIEndpoint: azureOpenAIEndpoint
    azureOpenAITokenScope: azureOpenAITokenScope
    applicationInsightsConnectionString: monitoring.outputs.connectionString
    postgresSecretName: secrets.outputs.postgresSecretName
    apiKeysSecretName: secrets.outputs.apiKeysSecretName
    genesisSecretName: secrets.outputs.genesisSecretName
    llmSecretName: secrets.outputs.llmSecretName
  }
  dependsOn: [
    foundryRbac
  ]
}

output AZURE_RESOURCE_GROUP string = existingResourceGroup.name
output AZURE_CONTAINER_REGISTRY_ENDPOINT string = api.outputs.registryEndpoint
output AZURE_KEY_VAULT_NAME string = existingKeyVaultName
output AZURE_LOG_ANALYTICS_WORKSPACE_ID string = monitoring.outputs.workspaceResourceId
output API_URL string = api.outputs.apiUrl
