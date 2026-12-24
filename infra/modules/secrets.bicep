targetScope = 'resourceGroup'

param name string
param location string = resourceGroup().location
param tags object = {}
@secure()
param postgresConnectionString string
@secure()
param genesisApiKeys string
@secure()
param genesisSecretKey string
param llmAuthMode string
@secure()
param llmApiKey string

var secretTags = union(tags, { deploymentLocation: location })

resource keyVault 'Microsoft.KeyVault/vaults@2023-07-01' existing = {
  name: name
}

resource postgresSecret 'Microsoft.KeyVault/vaults/secrets@2023-07-01' = {
  parent: keyVault
  name: 'genesis-postgres-connection'
  tags: secretTags
  properties: {
    value: postgresConnectionString
  }
}

resource apiKeysSecret 'Microsoft.KeyVault/vaults/secrets@2023-07-01' = {
  parent: keyVault
  name: 'genesis-api-keys'
  tags: secretTags
  properties: {
    value: genesisApiKeys
  }
}

resource genesisSecret 'Microsoft.KeyVault/vaults/secrets@2023-07-01' = {
  parent: keyVault
  name: 'genesis-secret-key'
  tags: secretTags
  properties: {
    value: genesisSecretKey
  }
}

resource llmSecret 'Microsoft.KeyVault/vaults/secrets@2023-07-01' = if (llmAuthMode == 'api_key') {
  parent: keyVault
  name: 'genesis-llm-api-key'
  tags: secretTags
  properties: {
    value: llmApiKey
  }
}

output postgresSecretName string = postgresSecret.name
output apiKeysSecretName string = apiKeysSecret.name
output genesisSecretName string = genesisSecret.name
output llmSecretName string = llmAuthMode == 'api_key' ? llmSecret.name : ''
