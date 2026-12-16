// One Entra admin of the console's PostgreSQL server, named by its object id. A module of its own because the
// administrator is named by the object id, which for an identity made in the same deployment is known only once it is
// made: a module's parameters may be values the deployment works out, a resource's name in main.bicep may not.

@description('The flexible server, by name, in this resource group.')
param serverName string

@description('The admin\'s object id (for a managed identity, its principal id).')
param principalId string

@description('The admin\'s name as Entra ID knows it (for a managed identity, the identity\'s name).')
param principalName string

@description('Group, ServicePrincipal or User.')
param principalType string

resource db 'Microsoft.DBforPostgreSQL/flexibleServers@2024-08-01' existing = {
  name: serverName
}

resource admin 'Microsoft.DBforPostgreSQL/flexibleServers/administrators@2024-08-01' = {
  parent: db
  name: principalId
  properties: {
    principalType: principalType
    principalName: principalName
    tenantId: subscription().tenantId
  }
}
