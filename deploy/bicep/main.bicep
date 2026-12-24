// The console as a service on Azure, in Bicep: the same as deploy/terraform/azure (section 4 of docs/design/service.md).
// Built in CI (deploy-check.yml, `bicep build`); deployed by the deployer, into their own subscription.

@minLength(3)
@maxLength(18)
@description('The name every resource is named by: lower-case letters and digits.')
param name string = 'onetraceconsole'

param location string = resourceGroup().location

@description('The Log Analytics workspace the Container Apps environment logs to: its customer id and key are read from it.')
param logAnalyticsWorkspaceName string

@description('The Container Apps environment\'s own subnet (a /23 or larger, empty, delegated to Microsoft.App/environments), in the network the database\'s subnet is in. The console doesn\'t trust it as its TLS proxy: its other workloads are clients (tlsProxyTrusted).')
param infrastructureSubnetId string

// The console's TLS proxy (tls_proxy.trusted): Container Apps' ingress alone. The default is the range the ingress
// reached the app from, observed on Container Apps (run 1c: a deployment's log read "refused a request from
// 100.100.0.15, outside tls_proxy.trusted"), not documented by Microsoft: "Configure Virtual Networks in Azure Container
// Apps Environments" (https://learn.microsoft.com/en-us/azure/container-apps/custom-virtual-networks) lists
// 100.100.0.0/17 among the addresses a workload profiles environment reserves, and doesn't say which the ingress uses.
@description('The CIDR ranges the console trusts as its TLS proxy: Container Apps\' ingress alone, never the environment\'s subnet.')
param tlsProxyTrusted array = ['100.100.0.0/17']

@description('The https origin people open the console at: the custom domain the deployer points at it, or empty for the app\'s own address (https://<name>-app.<the environment\'s default domain>).')
param publicUrl string = ''

@description('A subnet delegated to Microsoft.DBforPostgreSQL/flexibleServers: the server has no public address.')
param postgresSubnetId string

@description('The private DNS zone (privatelink.postgres.database.azure.com) the server resolves in.')
param postgresPrivateDnsZoneId string

@description('The object id of the Entra ID group of people who administer the server: sign-in by Entra ID, no password. Always an admin, beside the bootstrap identity: the way in when the role job fails, and the one that runs app_role.sql by hand where createDbRole is false.')
param postgresEntraAdminObjectId string

@description('Whether the template makes the console\'s PostgreSQL role itself: a bootstrap identity, made an Entra admin of the server, and a job that runs as it (dbRoleJobImage). False keeps 1.1\'s step: the admin group runs app_role.sql by hand.')
param createDbRole bool = true

@description('Whether the template starts the role job (where createDbRole), then the init-store job, then the index job itself, and waits for each to succeed before the app is made: the Deploy to Azure button\'s. False: start them by hand, as the Azure guide says.')
param startJobs bool = false

@description('Which of each storage account\'s two keys the shares are mounted with: key1 (the default) or key2. Switching to the other key, then renewing the one no longer used, rotates a key without stopping a mount.')
@allowed([
  'key1'
  'key2'
])
param mountWithKey string = 'key1'

@description('The Azure CLI version the jobs step runs with (startJobs).')
param azCliVersion string = '2.67.0'

@description('The role job\'s image (deploy/db-role-job), by digest alone: <registry>/<repository>@sha256:<64 hex>. Needed where createDbRole is true.')
param dbRoleJobImage string = ''

// createDbRole needs the job's image: the deployment fails, saying so, where it is missing (as the Terraform's
// precondition does).
var dbRoleJobImageChecked = createDbRole && empty(dbRoleJobImage) ? fail('createDbRole is true: dbRoleJobImage must name the role job\'s image by its digest.') : dbRoleJobImage

@description('The console\'s image, by digest alone: <registry>/<repository>@sha256:<64 hex>. Bicep reads no pattern, so the deploy names it so; the Terraform refuses a tag.')
param image string

@description('A private Azure Container Registry the image is in, by name, in this resource group: the app and the init-store job pull from it through an identity that may only pull. Empty: the image is pulled without credentials.')
param registryName string = ''

@minValue(1)
param replicas int = 2

@description('The database server\'s size (Standard_B1ms: burstable, 1 vCore, 2 GiB), with its tier below. Some regions refuse a size to a subscription (SkuNotAvailable): az postgres flexible-server list-skus --location <region> lists those offered.')
param postgresSku string = 'Standard_B1ms'

@description('The tier of postgresSku: Burstable (B...), GeneralPurpose (D...) or MemoryOptimized (E...).')
@allowed(['Burstable', 'GeneralPurpose', 'MemoryOptimized'])
param postgresSkuTier string = 'Burstable'

@description('The display name of the Entra ID group postgresEntraAdminObjectId names: the PostgreSQL role its members sign in as. Azure acts on the object id; set this to the group\'s display name.')
param postgresEntraAdminName string = 'onetrace-console-admins'

@description('PostgreSQL\'s major version (docs/design/service.md, section 2).')
param postgresMajorVersion string = '18'

@description('The Key Vault holding the connection strings, which the app\'s identity reads.')
param keyVaultName string

@description('The Key Vault secret holding the index\'s connection string, by its versionless URI: exactly host=<server fqdn> dbname=onetrace user=<name>-console sslmode=verify-full sslrootcert=system, with no password (the console signs in with its identity\'s Entra ID token).')
param indexDsnSecretUri string

@description('The Key Vault secret holding the replicas\' connection string, by its versionless URI: exactly host=<server fqdn> dbname=onetrace user=<name>-console sslmode=verify-full sslrootcert=system, with no password (the console signs in with its identity\'s Entra ID token).')
param replicasDsnSecretUri string

@description('Optional: the Key Vault secret holding Explain\'s model key, by its versionless URI (https://<vault>.vault.azure.net/secrets/<name>), made by the operator beforehand. Named here, never read: the template takes no key. Empty leaves Explain not set up.')
param explainKeySecretUri string = ''

// Explain, where its key's secret is named: the secret by its URI alone, the key in the variable explain.toml's
// key_env names, and explain.toml itself on the data share.
var explainSecrets = empty(explainKeySecretUri) ? [] : [ { name: 'explain-key', keyVaultUrl: explainKeySecretUri, identity: identity.id } ]
var explainEnv = empty(explainKeySecretUri) ? [] : [
  { name: 'ONETRACE_EXPLAIN_KEY', secretRef: 'explain-key' }
  { name: 'ONETRACE_EXPLAIN_CONFIG', value: '/data/explain/explain.toml' }
]

@description('The prefix the store\'s names begin with in the container, ending in /.')
param storePrefix string = 'console/'

// Built-in roles, by their fixed ids.
var storageBlobDataContributor = 'ba92f5b4-2d11-453d-a403-e96b0029c9fe'
var keyVaultSecretsUser = '4633458b-17de-408a-b874-0445c86b69e6'
var acrPull = '7f951dda-4ed3-4680-a7ca-43fe172d538d'
// The private registry's one condition: its resources are deployed under it, and each use of them reads it.
var usePrivateRegistry = !empty(registryName)

// ------------------------------------------------------------------------------------------------------ the store

resource store 'Microsoft.Storage/storageAccounts@2023-05-01' = {
  name: '${name}store'
  location: location
  sku: { name: 'Standard_ZRS' }
  kind: 'StorageV2'
  properties: {
    minimumTlsVersion: 'TLS1_2'
    supportsHttpsTrafficOnly: true
    allowBlobPublicAccess: false
    allowSharedKeyAccess: false
    encryption: {
      requireInfrastructureEncryption: true
      keySource: 'Microsoft.Storage'
      services: { blob: { enabled: true } }
    }
  }
}

resource blobs 'Microsoft.Storage/storageAccounts/blobServices@2023-05-01' = {
  parent: store
  name: 'default'
  properties: { isVersioningEnabled: true }
}

resource container 'Microsoft.Storage/storageAccounts/blobServices/containers@2023-05-01' = {
  parent: blobs
  name: 'store'
  properties: { publicAccess: 'None' }
}

// ---------------------------------------------------------------------------------------- the store root, shared

// Container Apps mounts an Azure Files share by its account's key alone, so the share is in an account of its own.
resource data 'Microsoft.Storage/storageAccounts@2023-05-01' = {
  name: '${name}data'
  location: location
  sku: { name: 'Standard_ZRS' }
  kind: 'StorageV2'
  properties: {
    minimumTlsVersion: 'TLS1_2'
    supportsHttpsTrafficOnly: true
    allowBlobPublicAccess: false
  }
}

resource files 'Microsoft.Storage/storageAccounts/fileServices@2023-05-01' = {
  parent: data
  name: 'default'
}

resource share 'Microsoft.Storage/storageAccounts/fileServices/shares@2023-05-01' = {
  parent: files
  name: 'data'
  properties: { shareQuota: 100 }
}

// The audit log's heads (audit.head_location), on a share of their own in an account of their own: never on the
// store's volume, and under other write rights than the data share's. Mounted at /audit-heads wherever a console
// command runs. Like the data share's, its account takes a key and holds that one share.
resource auditHeads 'Microsoft.Storage/storageAccounts@2023-05-01' = {
  name: '${name}heads'
  location: location
  sku: { name: 'Standard_ZRS' }
  kind: 'StorageV2'
  properties: {
    minimumTlsVersion: 'TLS1_2'
    supportsHttpsTrafficOnly: true
    allowBlobPublicAccess: false
  }
}

resource auditHeadsFiles 'Microsoft.Storage/storageAccounts/fileServices@2023-05-01' = {
  parent: auditHeads
  name: 'default'
}

resource auditHeadsShare 'Microsoft.Storage/storageAccounts/fileServices/shares@2023-05-01' = {
  parent: auditHeadsFiles
  name: 'audit-heads'
  properties: { shareQuota: 1 }
}

// --------------------------------------------------------------------------------------------------- the database

resource db 'Microsoft.DBforPostgreSQL/flexibleServers@2024-08-01' = {
  name: '${name}-db'
  location: location
  sku: { name: postgresSku, tier: postgresSkuTier }
  properties: {
    version: postgresMajorVersion
    storage: { storageSizeGB: 32 }
    network: {
      delegatedSubnetResourceId: postgresSubnetId
      privateDnsZoneArmResourceId: postgresPrivateDnsZoneId
      publicNetworkAccess: 'Disabled'
    }
    authConfig: {
      activeDirectoryAuth: 'Enabled'
      passwordAuth: 'Disabled'
      tenantId: subscription().tenantId
    }
  }
}

// The server takes one operation at a time: its children are written one after another, the setting, then the
// database, then each Entra admin, each admin after every setting and database (run 2, 17 Dec: four started at once and
// the server refused one, "not in an accessible state"). tests/test_bicep_serial_writes.py holds the order.
resource requireTls 'Microsoft.DBforPostgreSQL/flexibleServers/configurations@2024-08-01' = {
  parent: db
  name: 'require_secure_transport'
  properties: { value: 'on', source: 'user-override' }
}

resource dbAdmin 'Microsoft.DBforPostgreSQL/flexibleServers/administrators@2024-08-01' = {
  parent: db
  name: postgresEntraAdminObjectId
  properties: {
    principalType: 'Group'
    principalName: postgresEntraAdminName
    tenantId: subscription().tenantId
  }
  dependsOn: [requireTls, database]
}

// The identity that makes the console's role (createDbRole): an Entra admin of the server beside the people's group.
// The console's own identity is never an admin.
resource dbBootstrap 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' = if (createDbRole) {
  name: '${name}-db-bootstrap'
  location: location
}

module dbBootstrapAdmin 'db-admin.bicep' = if (createDbRole) {
  name: '${name}-db-bootstrap-admin'
  params: {
    serverName: db.name
    principalId: dbBootstrap!.properties.principalId
    principalName: dbBootstrap!.name
    principalType: 'ServicePrincipal'
  }
  dependsOn: [dbAdmin]
}

resource database 'Microsoft.DBforPostgreSQL/flexibleServers/databases@2024-08-01' = {
  parent: db
  name: 'onetrace'
  dependsOn: [requireTls]
}

// ------------------------------------------------------------------------------------------------ the service

// The app's identity: the store's container and the two secrets, and nothing else.
resource identity 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' = {
  name: '${name}-console'
  location: location
}

resource storeRole 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: container
  name: guid(container.id, identity.id, storageBlobDataContributor)
  properties: {
    principalId: identity.properties.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', storageBlobDataContributor)
  }
}

// Where the image is in a private registry: an identity that may only pull, from that registry alone (AcrPull). The app
// and the init-store job pull through it; neither pulls with the console's own identity. The Terraform's is the same.
resource pullIdentity 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' = if (usePrivateRegistry) {
  name: '${name}-pull'
  location: location
}

resource registry 'Microsoft.ContainerRegistry/registries@2023-07-01' existing = if (usePrivateRegistry) {
  name: registryName
}

resource pullRole 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (usePrivateRegistry) {
  scope: registry
  name: guid(registry.id, pullIdentity.id, acrPull)
  properties: {
    principalId: pullIdentity!.properties.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', acrPull)
  }
}

resource vault 'Microsoft.KeyVault/vaults@2023-07-01' existing = {
  name: keyVaultName
}

resource secretsRole 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: vault
  name: guid(vault.id, identity.id, keyVaultSecretsUser)
  properties: {
    principalId: identity.properties.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', keyVaultSecretsUser)
  }
}

resource logs 'Microsoft.OperationalInsights/workspaces@2023-09-01' existing = {
  name: logAnalyticsWorkspaceName
}

resource environment 'Microsoft.App/managedEnvironments@2024-03-01' = {
  name: '${name}-env'
  location: location
  properties: {
    vnetConfiguration: {
      infrastructureSubnetId: infrastructureSubnetId
    }
    // A workload-profiles environment, its app and jobs on the Consumption profile: the environment's subnet is
    // delegated to Microsoft.App/environments, as this kind of environment requires.
    workloadProfiles: [{ name: 'Consumption', workloadProfileType: 'Consumption' }]
    appLogsConfiguration: {
      destination: 'log-analytics'
      logAnalyticsConfiguration: {
        customerId: logs.properties.customerId
        sharedKey: logs.listKeys().primarySharedKey
      }
    }
  }
}

resource auditHeadsStorage 'Microsoft.App/managedEnvironments/storages@2024-03-01' = {
  parent: environment
  name: 'audit-heads'
  properties: {
    azureFile: {
      accountName: auditHeads.name
      accountKey: auditHeads.listKeys().keys[mountWithKey == 'key2' ? 1 : 0].value
      shareName: auditHeadsShare.name
      accessMode: 'ReadWrite'
    }
  }
}

resource environmentStorage 'Microsoft.App/managedEnvironments/storages@2024-03-01' = {
  parent: environment
  name: 'data'
  properties: {
    azureFile: {
      accountName: data.name
      // Read from the account when this is deployed, never written in a file or an output (service.md, 4.1).
      accountKey: data.listKeys().keys[mountWithKey == 'key2' ? 1 : 0].value
      shareName: share.name
      accessMode: 'ReadWrite'
    }
  }
  // The environment takes one operation at a time: its storages one after another.
  dependsOn: [auditHeadsStorage]
}

//  The origin sign-in redirects to: the deployer's custom domain, or the app's own address, known once the environment is.
var publicOrigin = empty(publicUrl) ? 'https://${name}-app.${environment.properties.defaultDomain}' : publicUrl

// The jobs step (startJobs, the button's): an identity of its own, holding the built-in Container Apps Jobs Operator
// role on each of the three jobs and nothing else, starts the role job, then init-store, then the index job, and waits
// for each to succeed; the app waits for it. tests/test_start_jobs.py holds it.
var jobsOperator = 'b9a307c4-5aa3-4b52-ba60-2b17c136cd7b'

resource jobsStarter 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' = if (startJobs) {
  name: '${name}-jobs-starter'
  location: location
}

resource startDbRole 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (startJobs && createDbRole) {
  scope: dbRole
  name: guid(dbRole.id, jobsStarter.id, jobsOperator)
  properties: {
    // null never reaches Azure: this assignment is made only where startJobs (and createDbRole) holds.
    #disable-next-line BCP321
    principalId: startJobs ? jobsStarter!.properties.principalId : null
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', jobsOperator)
  }
}

resource startInitStore 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (startJobs) {
  scope: initStore
  name: guid(initStore.id, jobsStarter.id, jobsOperator)
  properties: {
    principalId: jobsStarter!.properties.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', jobsOperator)
  }
}

resource startIndex 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (startJobs) {
  scope: indexJob
  name: guid(indexJob.id, jobsStarter.id, jobsOperator)
  properties: {
    principalId: jobsStarter!.properties.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', jobsOperator)
  }
}

resource startJobsStep 'Microsoft.Resources/deploymentScripts@2023-08-01' = if (startJobs) {
  name: '${name}-start-jobs'
  location: location
  kind: 'AzureCLI'
  identity: { type: 'UserAssigned', userAssignedIdentities: { '${jobsStarter.id}': {} } }
  properties: {
    azCliVersion: azCliVersion
    retentionInterval: 'PT1H'
    timeout: 'PT40M'
    environmentVariables: [
      { name: 'RESOURCE_GROUP', value: resourceGroup().name }
      { name: 'JOBS', value: createDbRole ? '${dbRole.name} ${initStore.name} ${indexJob.name}' : '${initStore.name} ${indexJob.name}' }
    ]
    scriptContent: loadTextContent('start_jobs.sh')
  }
  // The jobs themselves are waited for through JOBS. The role job signs in as the bootstrap identity, an Entra admin of
  // the server, and grants on the database: both made before it is started.
  dependsOn: [startDbRole, startInitStore, startIndex, dbBootstrapAdmin, database]
}

resource app 'Microsoft.App/containerApps@2024-03-01' = {
  name: '${name}-app'
  location: location
  identity: {
    type: 'UserAssigned'
    userAssignedIdentities: union({ '${identity.id}': {} }, usePrivateRegistry ? { '${pullIdentity.id}': {} } : {})
  }
  properties: {
    managedEnvironmentId: environment.id
    workloadProfileName: 'Consumption'
    configuration: {
      activeRevisionsMode: 'Single'
      registries: usePrivateRegistry ? [ { server: registry!.properties.loginServer, identity: pullIdentity.id } ] : []
      ingress: { external: true, targetPort: 8080, transport: 'http' }
      secrets: concat([
        { name: 'index-dsn', keyVaultUrl: indexDsnSecretUri, identity: identity.id }
        { name: 'replicas-dsn', keyVaultUrl: replicasDsnSecretUri, identity: identity.id }
      ], explainSecrets)
    }
    template: {
      scale: { minReplicas: replicas, maxReplicas: replicas }
      volumes: [
        // SMB takes no chmod: files come out 0600 and folders 0700, owned by the image's user (10001).
        { name: 'data', storageType: 'AzureFile', storageName: environmentStorage.name, mountOptions: 'file_mode=0600,dir_mode=0700,uid=10001,gid=10001' }
        // The heads are tamper evidence: only the image's user (10001) may write them.
        { name: 'audit-heads', storageType: 'AzureFile', storageName: auditHeadsStorage.name, mountOptions: 'file_mode=0600,dir_mode=0700,uid=10001,gid=10001' }
      ]
      containers: [
        {
          name: 'console'
          image: image
          resources: { cpu: json('0.5'), memory: '1Gi' }
          env: concat([
            { name: 'ONETRACE_CONSOLE_HOST', value: '0.0.0.0' }
            { name: 'ONETRACE_CONSOLE_AUDIT__ENABLED', value: 'true' }
            { name: 'ONETRACE_CONSOLE_AUDIT__HEAD_LOCATION', value: '"/audit-heads/heads.jsonl"' }
            { name: 'ONETRACE_CONSOLE_STORAGE__BACKEND', value: 'azure' }
            { name: 'ONETRACE_CONSOLE_STORAGE__ACCOUNT_URL', value: store.properties.primaryEndpoints.blob }
            { name: 'ONETRACE_CONSOLE_STORAGE__CONTAINER', value: container.name }
            { name: 'ONETRACE_CONSOLE_STORAGE__PREFIX', value: storePrefix }
            // The console's TLS proxy is Container Apps' ingress alone (tlsProxyTrusted), and no wider: never the
            // environment's subnet, whose other workloads are clients, keyed and audited by their own address.
            { name: 'ONETRACE_CONSOLE_TLS_PROXY__TRUSTED', value: string(tlsProxyTrusted) }
            { name: 'ONETRACE_CONSOLE_SIGN_IN__PUBLIC_URL', value: publicOrigin }
            { name: 'ONETRACE_CONSOLE_INDEX__AUTH', value: 'entra' }
            { name: 'ONETRACE_CONSOLE_REPLICAS__AUTH', value: 'entra' }
            { name: 'ONETRACE_CONSOLE_REPLICAS__ENABLED', value: 'true' }
            { name: 'AZURE_CLIENT_ID', value: identity.properties.clientId }
            { name: 'ONETRACE_CONSOLE_INDEX__DSN', secretRef: 'index-dsn' }
            { name: 'ONETRACE_CONSOLE_REPLICAS__DSN', secretRef: 'replicas-dsn' }
          ], explainEnv)
          volumeMounts: [
            { volumeName: 'data', mountPath: '/data' }
            { volumeName: 'audit-heads', mountPath: '/audit-heads' }
          ]
          probes: [
            { type: 'Liveness', httpGet: { path: '/healthz', port: 8080 } }
            { type: 'Readiness', httpGet: { path: '/readyz', port: 8080 } }
          ]
        }
      ]
    }
  }
  dependsOn: [storeRole, secretsRole, startJobsStep]
}

// The store's device key, written once before the first replica: `onetrace-console init-store /data`, started once by
// hand (the runbook's step) with the console's image and the store root's share, and nothing else: no secret, no
// ingress, and no identity but the pull identity where a private registry is named. Never retried: a refusal is
// final. The Azure Terraform's init_store job is the same.
resource initStore 'Microsoft.App/jobs@2024-03-01' = {
  name: '${name}-init-store'
  location: location
  identity: usePrivateRegistry ? { type: 'UserAssigned', userAssignedIdentities: { '${pullIdentity.id}': {} } } : null
  properties: {
    environmentId: environment.id
    workloadProfileName: 'Consumption'
    configuration: {
      triggerType: 'Manual'
      registries: usePrivateRegistry ? [ { server: registry!.properties.loginServer, identity: pullIdentity.id } ] : []
      replicaTimeout: 300
      replicaRetryLimit: 0
      manualTriggerConfig: { parallelism: 1, replicaCompletionCount: 1 }
    }
    template: {
      volumes: [
        // SMB takes no chmod: files come out 0600 and folders 0700, owned by the image's user (10001).
        { name: 'data', storageType: 'AzureFile', storageName: environmentStorage.name, mountOptions: 'file_mode=0600,dir_mode=0700,uid=10001,gid=10001' }
        // The heads are tamper evidence: only the image's user (10001) may write them.
        { name: 'audit-heads', storageType: 'AzureFile', storageName: auditHeadsStorage.name, mountOptions: 'file_mode=0600,dir_mode=0700,uid=10001,gid=10001' }
      ]
      containers: [
        {
          name: 'init-store'
          image: image
          resources: { cpu: json('0.25'), memory: '0.5Gi' }
          command: [ 'python', '-m', 'onetrace_console', 'init-store', '/data' ]
          env: [
            { name: 'ONETRACE_CONSOLE_AUDIT__ENABLED', value: 'true' }
            { name: 'ONETRACE_CONSOLE_AUDIT__HEAD_LOCATION', value: '"/audit-heads/heads.jsonl"' }
          ]
          volumeMounts: [
            { volumeName: 'data', mountPath: '/data' }
            { volumeName: 'audit-heads', mountPath: '/audit-heads' }
          ]
        }
      ]
    }
  }
}

// The index job (startJobs, the button's): `onetrace-console index rebuild` run once as the console's own identity, with
// the app's own settings, so the console's /readyz finds a live index (run 2, 17 Dec: never built, the app never ready).
// The Azure guide builds it by hand instead, once a replica runs.
resource indexJob 'Microsoft.App/jobs@2024-03-01' = if (startJobs) {
  name: '${name}-index'
  location: location
  identity: {
    type: 'UserAssigned'
    userAssignedIdentities: union({ '${identity.id}': {} }, usePrivateRegistry ? { '${pullIdentity.id}': {} } : {})
  }
  properties: {
    environmentId: environment.id
    workloadProfileName: 'Consumption'
    configuration: {
      triggerType: 'Manual'
      registries: usePrivateRegistry ? [ { server: registry!.properties.loginServer, identity: pullIdentity.id } ] : []
      replicaTimeout: 600
      replicaRetryLimit: 0
      manualTriggerConfig: { parallelism: 1, replicaCompletionCount: 1 }
      secrets: [
        { name: 'index-dsn', keyVaultUrl: indexDsnSecretUri, identity: identity.id }
        { name: 'replicas-dsn', keyVaultUrl: replicasDsnSecretUri, identity: identity.id }
      ]
    }
    template: {
      volumes: [
        { name: 'data', storageType: 'AzureFile', storageName: environmentStorage.name, mountOptions: 'file_mode=0600,dir_mode=0700,uid=10001,gid=10001' }
        { name: 'audit-heads', storageType: 'AzureFile', storageName: auditHeadsStorage.name, mountOptions: 'file_mode=0600,dir_mode=0700,uid=10001,gid=10001' }
      ]
      containers: [
        {
          name: 'index'
          image: image
          resources: { cpu: json('0.5'), memory: '1Gi' }
          command: [ 'python', '-m', 'onetrace_console', 'index', 'rebuild' ]
          env: [
            { name: 'ONETRACE_CONSOLE_AUDIT__ENABLED', value: 'true' }
            { name: 'ONETRACE_CONSOLE_AUDIT__HEAD_LOCATION', value: '"/audit-heads/heads.jsonl"' }
            { name: 'ONETRACE_CONSOLE_STORAGE__BACKEND', value: 'azure' }
            { name: 'ONETRACE_CONSOLE_STORAGE__ACCOUNT_URL', value: store.properties.primaryEndpoints.blob }
            { name: 'ONETRACE_CONSOLE_STORAGE__CONTAINER', value: container.name }
            { name: 'ONETRACE_CONSOLE_STORAGE__PREFIX', value: storePrefix }
            { name: 'ONETRACE_CONSOLE_INDEX__AUTH', value: 'entra' }
            { name: 'ONETRACE_CONSOLE_REPLICAS__AUTH', value: 'entra' }
            { name: 'ONETRACE_CONSOLE_REPLICAS__ENABLED', value: 'true' }
            { name: 'AZURE_CLIENT_ID', value: identity.properties.clientId }
            { name: 'ONETRACE_CONSOLE_INDEX__DSN', secretRef: 'index-dsn' }
            { name: 'ONETRACE_CONSOLE_REPLICAS__DSN', secretRef: 'replicas-dsn' }
          ]
          volumeMounts: [
            { volumeName: 'data', mountPath: '/data' }
            { volumeName: 'audit-heads', mountPath: '/audit-heads' }
          ]
        }
      ]
    }
  }
  dependsOn: [storeRole, secretsRole]
}

// The role job (createDbRole): run as the bootstrap identity, it makes the console's role for the console's identity by
// its object id and applies app_role_grants.sql, app_role.sql's grant lines (deploy/db-role-job). Started by hand, once after the
// deployment; safe to start again. It stops, changing nothing, where the role is another identity's.
resource dbRole 'Microsoft.App/jobs@2024-03-01' = if (createDbRole) {
  name: '${name}-db-role'
  location: location
  identity: {
    type: 'UserAssigned'
    userAssignedIdentities: union({ '${dbBootstrap!.id}': {} }, usePrivateRegistry ? { '${pullIdentity.id}': {} } : {})
  }
  properties: {
    environmentId: environment.id
    workloadProfileName: 'Consumption'
    configuration: {
      triggerType: 'Manual'
      registries: usePrivateRegistry ? [ { server: registry!.properties.loginServer, identity: pullIdentity.id } ] : []
      replicaTimeout: 300
      replicaRetryLimit: 0
      manualTriggerConfig: { parallelism: 1, replicaCompletionCount: 1 }
    }
    template: {
      containers: [
        {
          name: 'db-role'
          image: dbRoleJobImageChecked
          resources: { cpu: json('0.25'), memory: '0.5Gi' }
          env: [
            { name: 'PGHOST', value: db.properties.fullyQualifiedDomainName }
            { name: 'PGUSER', value: dbBootstrap!.name }
            { name: 'ROLE', value: identity.name }
            { name: 'CONSOLE_OID', value: identity.properties.principalId }
            { name: 'AZURE_CLIENT_ID', value: dbBootstrap!.properties.clientId }
          ]
        }
      ]
    }
  }
}

// The names the deploy test reads.
output storeAccountUrl string = store.properties.primaryEndpoints.blob
output storeContainer string = container.name
output storePrefix string = storePrefix
output databaseHost string = db.properties.fullyQualifiedDomainName
output appName string = app.name
output appUrl string = 'https://${app.properties.configuration.ingress.fqdn}'
output identityClientId string = identity.properties.clientId
// The identity's PostgreSQL role, which app_role.sql makes once after the deployment (deploy/terraform/azure/README.md).
output postgresRole string = identity.name
output initStoreJobName string = initStore.name
output dbRoleJobName string = createDbRole ? dbRole.name : ''
