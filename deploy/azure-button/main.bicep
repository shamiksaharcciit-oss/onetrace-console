// The Deploy-to-Azure button: one console in the user's subscription, from the release's own template, with what Azure
// run 1 did by hand before the template held it. Compiled to mainTemplate.json by tools/build_azure_button.py with the
// pinned Bicep; the button links that file at the release's tag.
//
// In order: the region's check first (PostgreSQL Flexible's B1ms offered here, else nothing is made); run 1's Step 1
// (the network with both delegations, the private DNS zone and its link, the log workspace, the Key Vault (RBAC), the
// registry); the two connection strings written to the Key Vault; the release's images copied by digest into the
// registry (or built there from the release's source), each through the fingerprint gate; and then the console
// itself (deploy/bicep/main.bicep), whose first revision reads the secrets already there.

@description('The name every resource is named by: lower-case letters and digits, 3 to 18.')
@minLength(3)
@maxLength(18)
param name string = 'onetraceconsole'

@description('The region: one the button offers (createUiDefinition.json), where PostgreSQL Flexible offers Burstable B1ms.')
param location string = resourceGroup().location

@description('The existing Microsoft Entra ID group of people who administer the database, by its display name.')
param postgresEntraAdminName string

@description('That group\'s object id.')
param postgresEntraAdminObjectId string

@description('The https origin people open the console at, where a custom domain is pointed at it; empty for the app\'s own address.')
param publicUrl string = ''

@description('Build the images in your registry from the release\'s source at its tag, instead of copying the release\'s images by digest. Slower (10 to 20 minutes); the same fingerprint check.')
param buildFromSource bool = false

@description('Where these scripts run on Azure: the Azure CLI version of the deployment scripts.')
param azCliVersion string = '2.67.0'

//  The release's images, by digest and fingerprint, and its source: compiled in, so the button copies only these.
var release = loadJsonContent('release.json')
var unique = uniqueString(resourceGroup().id, name)
var vaultName = take('${name}kv${unique}', 24)
var registryName = take('${name}acr${unique}', 50)
var postgresSuffix = 'postgres.database.azure.com'
var dsn = 'host=${name}-db.${postgresSuffix} dbname=onetrace user=${name}-console sslmode=verify-full sslrootcert=system'
var contributor = 'b24988ac-6180-42a0-ab88-20f7382dd24c'
var reader = 'acdd72a7-3385-48ef-bd42-f606fba81ae7'

//  The scripts' own identity: reads the region's offers, and imports or builds into the registry.
resource scripts 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' = {
  name: '${name}-scripts'
  location: location
}

resource scriptsRead 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(resourceGroup().id, scripts.id, reader)
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', reader)
    principalId: scripts.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

//  First: the region's check. Nothing below is made until it passes.
resource skuCheck 'Microsoft.Resources/deploymentScripts@2023-08-01' = {
  name: '${name}-sku-check'
  location: location
  kind: 'AzureCLI'
  identity: { type: 'UserAssigned', userAssignedIdentities: { '${scripts.id}': {} } }
  properties: {
    azCliVersion: azCliVersion
    retentionInterval: 'PT1H'
    environmentVariables: [
      { name: 'LOCATION', value: location }
      { name: 'SKU', value: 'Standard_B1ms' }
    ]
    scriptContent: loadTextContent('sku_check.sh')
  }
  dependsOn: [scriptsRead]
}

resource logs 'Microsoft.OperationalInsights/workspaces@2023-09-01' = {
  name: '${name}-logs'
  location: location
  properties: { sku: { name: 'PerGB2018' }, retentionInDays: 30 }
  dependsOn: [skuCheck]
}

resource network 'Microsoft.Network/virtualNetworks@2024-05-01' = {
  name: '${name}-net'
  location: location
  properties: {
    addressSpace: { addressPrefixes: ['10.40.0.0/16'] }
    subnets: [
      {
        name: 'apps'
        properties: {
          addressPrefix: '10.40.0.0/23'
          delegations: [{ name: 'apps', properties: { serviceName: 'Microsoft.App/environments' } }]
        }
      }
      {
        name: 'postgres'
        properties: {
          addressPrefix: '10.40.2.0/24'
          delegations: [{ name: 'postgres', properties: { serviceName: 'Microsoft.DBforPostgreSQL/flexibleServers' } }]
        }
      }
    ]
  }
  dependsOn: [skuCheck]
}

resource zone 'Microsoft.Network/privateDnsZones@2024-06-01' = {
  name: 'privatelink.${postgresSuffix}'
  location: 'global'
  dependsOn: [skuCheck]
}

resource zoneLink 'Microsoft.Network/privateDnsZones/virtualNetworkLinks@2024-06-01' = {
  parent: zone
  name: '${name}-net'
  location: 'global'
  properties: { registrationEnabled: false, virtualNetwork: { id: network.id } }
}

resource vault 'Microsoft.KeyVault/vaults@2023-07-01' = {
  name: vaultName
  location: location
  properties: {
    tenantId: subscription().tenantId
    sku: { family: 'A', name: 'standard' }
    enableRbacAuthorization: true
    enableSoftDelete: true
  }
  dependsOn: [skuCheck]
}

//  The connection strings, before the console exists: its first revision reads them, never a placeholder.
resource indexDsn 'Microsoft.KeyVault/vaults/secrets@2023-07-01' = {
  parent: vault
  name: '${name}-index-dsn'
  properties: { value: dsn }
}

resource replicasDsn 'Microsoft.KeyVault/vaults/secrets@2023-07-01' = {
  parent: vault
  name: '${name}-replicas-dsn'
  properties: { value: dsn }
}

resource registry 'Microsoft.ContainerRegistry/registries@2023-07-01' = {
  name: registryName
  location: location
  sku: { name: 'Basic' }
  properties: { adminUserEnabled: false }
  dependsOn: [skuCheck]
}

resource scriptsRegistry 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: registry
  name: guid(registry.id, scripts.id, contributor)
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', contributor)
    principalId: scripts.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

//  The release's images into the user's registry, each through the fingerprint gate: a mismatch stops here.
resource images 'Microsoft.Resources/deploymentScripts@2023-08-01' = {
  name: '${name}-images'
  location: location
  kind: 'AzureCLI'
  identity: { type: 'UserAssigned', userAssignedIdentities: { '${scripts.id}': {} } }
  properties: {
    azCliVersion: azCliVersion
    retentionInterval: 'PT1H'
    timeout: 'PT45M'
    environmentVariables: [
      { name: 'REGISTRY', value: registry.name }
      { name: 'MODE', value: buildFromSource ? 'build' : 'copy' }
      { name: 'VERSION', value: release.version }
      { name: 'GHCR', value: release.ghcr }
      { name: 'SOURCE', value: release.source }
      { name: 'SOURCE_DATE_EPOCH', value: release.sourceDateEpoch }
      { name: 'CONSOLE_REPOSITORY', value: release.images.console.repository }
      { name: 'CONSOLE_DIGEST', value: release.images.console.digest }
      { name: 'CONSOLE_FINGERPRINT', value: release.images.console.fingerprint }
      { name: 'CONSOLE_DOCKERFILE', value: release.images.console.dockerfile }
      { name: 'DBROLE_REPOSITORY', value: release.images.dbRole.repository }
      { name: 'DBROLE_DIGEST', value: release.images.dbRole.digest }
      { name: 'DBROLE_FINGERPRINT', value: release.images.dbRole.fingerprint }
      { name: 'DBROLE_DOCKERFILE', value: release.images.dbRole.dockerfile }
      { name: 'GATE_SH', value: loadTextContent('fingerprint_gate.sh') }
    ]
    scriptContent: loadTextContent('images.sh')
  }
  dependsOn: [scriptsRegistry]
}

//  The console: deploy/bicep/main.bicep, from the images in the user's registry and the secrets already in the vault.
module console '../bicep/main.bicep' = {
  name: '${name}-console'
  params: {
    name: name
    location: location
    logAnalyticsWorkspaceName: logs.name
    infrastructureSubnetId: network.properties.subnets[0].id
    postgresSubnetId: network.properties.subnets[1].id
    postgresPrivateDnsZoneId: zone.id
    postgresEntraAdminObjectId: postgresEntraAdminObjectId
    postgresEntraAdminName: postgresEntraAdminName
    publicUrl: publicUrl
    image: images.properties.outputs.console
    dbRoleJobImage: images.properties.outputs.dbRole
    registryName: registry.name
    keyVaultName: vault.name
    indexDsnSecretUri: indexDsn.properties.secretUri
    replicasDsnSecretUri: replicasDsn.properties.secretUri
    startJobs: true
    azCliVersion: azCliVersion
  }
  dependsOn: [zoneLink]
}

output appUrl string = console.outputs.appUrl
output registry string = registry.name
output images object = images.properties.outputs
