targetScope = 'resourceGroup'

param name string
param location string = resourceGroup().location
param tags object = {}
param containerAppsEnvironmentName string
param containerRegistryName string
param keyVaultName string
param managedIdentityName string
@minLength(36)
param acrPullRoleAssignmentName string
@minLength(36)
param keyVaultRoleAssignmentName string
@minLength(1)
param existingContainerImage string
@minLength(1)
param productionRevisionName string
param llmProvider string
param llmModel string
param llmAuthMode string
param preserveLegacyLlmSecret bool = false
param legacyLlmSecretName string = 'genesis-llm-api-key'
param azureOpenAIEndpoint string
param azureOpenAITokenScope string
param applicationInsightsConnectionString string
param postgresSecretName string
param apiKeysSecretName string
param genesisSecretName string
param llmSecretName string = ''

resource environment 'Microsoft.App/managedEnvironments@2024-03-01' existing = {
  name: containerAppsEnvironmentName
}

resource registry 'Microsoft.ContainerRegistry/registries@2023-07-01' existing = {
  name: containerRegistryName
}

resource keyVault 'Microsoft.KeyVault/vaults@2023-07-01' existing = {
  name: keyVaultName
}

resource identity 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' existing = {
  name: managedIdentityName
}

resource acrPull 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: acrPullRoleAssignmentName
  scope: registry
  properties: {
    roleDefinitionId: subscriptionResourceId(
      'Microsoft.Authorization/roleDefinitions',
      '7f951dda-4ed3-4680-a7ca-43fe172d538d'
    )
    principalId: identity.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

resource keyVaultSecretsUser 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: keyVaultRoleAssignmentName
  scope: keyVault
  properties: {
    roleDefinitionId: subscriptionResourceId(
      'Microsoft.Authorization/roleDefinitions',
      '4633458b-17de-408a-b874-0445c86b69e6'
    )
    principalId: identity.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

var baseSecrets = [
  {
    name: 'database-url'
    keyVaultUrl: '${keyVault.properties.vaultUri}secrets/${postgresSecretName}'
    identity: identity.id
  }
  {
    name: 'api-keys'
    keyVaultUrl: '${keyVault.properties.vaultUri}secrets/${apiKeysSecretName}'
    identity: identity.id
  }
  {
    name: 'genesis-secret'
    keyVaultUrl: '${keyVault.properties.vaultUri}secrets/${genesisSecretName}'
    identity: identity.id
  }
]

var activeLlmSecretName = llmAuthMode == 'api_key'
  ? llmSecretName
  : preserveLegacyLlmSecret
    ? legacyLlmSecretName
    : ''

var llmSecrets = !empty(activeLlmSecretName) ? [
  {
    name: 'llm-key'
    keyVaultUrl: '${keyVault.properties.vaultUri}secrets/${activeLlmSecretName}'
    identity: identity.id
  }
] : []

var baseEnvironment = [
  { name: 'GENESIS_ENV', value: 'production' }
  { name: 'GENESIS_DB', secretRef: 'database-url' }
  { name: 'GENESIS_API_KEYS', secretRef: 'api-keys' }
  { name: 'GENESIS_SECRET_KEY', secretRef: 'genesis-secret' }
  { name: 'GENESIS_CORS_ORIGINS', value: 'https://${name}.${environment.properties.defaultDomain}' }
  { name: 'GENESIS_MAX_CONCURRENT_BUILDS', value: '2' }
  { name: 'GENESIS_MAX_QUEUED_BUILDS', value: '20' }
  { name: 'GENESIS_LLM_PROVIDER', value: llmProvider }
  { name: 'GENESIS_LLM_MODEL', value: llmModel }
  { name: 'GENESIS_LLM_AUTH_MODE', value: llmAuthMode }
  { name: 'AZURE_OPENAI_ENDPOINT', value: azureOpenAIEndpoint }
  { name: 'AZURE_OPENAI_TOKEN_SCOPE', value: azureOpenAITokenScope }
  { name: 'AZURE_CLIENT_ID', value: identity.properties.clientId }
  { name: 'APPLICATIONINSIGHTS_CONNECTION_STRING', value: applicationInsightsConnectionString }
]

var llmEnvironment = llmAuthMode == 'api_key' && !empty(llmSecretName) ? [
  { name: 'GENESIS_LLM_API_KEY', secretRef: 'llm-key' }
] : []

resource app 'Microsoft.App/containerApps@2024-03-01' = {
  name: name
  location: location
  tags: tags
  identity: {
    type: 'UserAssigned'
    userAssignedIdentities: {
      '${identity.id}': {}
    }
  }
  properties: {
    environmentId: environment.id
    configuration: {
      activeRevisionsMode: 'Multiple'
      ingress: {
        external: true
        targetPort: 8000
        transport: 'auto'
        allowInsecure: false
        traffic: [
          {
            revisionName: productionRevisionName
            weight: 100
          }
        ]
      }
      registries: [
        {
          server: registry.properties.loginServer
          identity: identity.id
        }
      ]
      secrets: concat(baseSecrets, llmSecrets)
    }
    template: {
      containers: [
        {
          name: 'api'
          // Provisioning must retain the serving image; azd deploy creates the candidate revision.
          image: existingContainerImage
          env: concat(baseEnvironment, llmEnvironment)
          resources: {
            cpu: json('0.5')
            memory: '1Gi'
          }
          probes: [
            {
              type: 'Startup'
              httpGet: { path: '/health', port: 8000 }
              periodSeconds: 5
              failureThreshold: 30
            }
            {
              type: 'Liveness'
              httpGet: { path: '/health', port: 8000 }
              initialDelaySeconds: 10
              periodSeconds: 30
              failureThreshold: 3
            }
            {
              type: 'Readiness'
              httpGet: { path: '/ready', port: 8000 }
              initialDelaySeconds: 5
              periodSeconds: 10
              failureThreshold: 3
            }
          ]
        }
      ]
      scale: {
        minReplicas: 1
        maxReplicas: 5
        rules: [
          {
            name: 'http-requests'
            http: {
              metadata: {
                concurrentRequests: '20'
              }
            }
          }
        ]
      }
    }
  }
  dependsOn: [
    acrPull
    keyVaultSecretsUser
  ]
}

output apiUrl string = 'https://${app.properties.configuration.ingress.fqdn}'
output registryEndpoint string = registry.properties.loginServer
output principalId string = identity.properties.principalId
