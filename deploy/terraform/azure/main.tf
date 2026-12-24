provider "azurerm" {
  features {}
  storage_use_azuread = true
}

# ---------------------------------------------------------------------------------------------------- the store

resource "azurerm_storage_account" "store" {
  name                              = "${var.name}store"
  resource_group_name               = var.resource_group_name
  location                          = var.location
  account_tier                      = "Standard"
  account_replication_type          = "ZRS"
  min_tls_version                   = "TLS1_2"
  https_traffic_only_enabled        = true
  allow_nested_items_to_be_public   = false
  shared_access_key_enabled         = false
  infrastructure_encryption_enabled = true
  blob_properties {
    versioning_enabled = true
  }
}

resource "azurerm_storage_container" "store" {
  name                  = "store"
  storage_account_id    = azurerm_storage_account.store.id
  container_access_type = "private"
}

# -------------------------------------------------------------------------------------- the store root, shared

# Container Apps mounts an Azure Files share by its account's key alone, so the share is in an account of its own,
# apart from the store's, which takes no key.
resource "azurerm_storage_account" "data" {
  name                            = "${var.name}data"
  resource_group_name             = var.resource_group_name
  location                        = var.location
  account_tier                    = "Standard"
  account_replication_type        = "ZRS"
  min_tls_version                 = "TLS1_2"
  https_traffic_only_enabled      = true
  allow_nested_items_to_be_public = false
}

resource "azurerm_storage_share" "data" {
  name               = "data"
  storage_account_id = azurerm_storage_account.data.id
  quota              = 100
}

# The audit log's heads (audit.head_location), on a share of their own in an account of their own: never on the
# store's volume, and under other write rights than the data share's, so the log and its heads can't be changed
# together by one account's rights. Mounted at /audit-heads wherever a console command runs. Like the data share's,
# its account takes a key (Container Apps mounts a share by its account's key) and holds that one share.
resource "azurerm_storage_account" "audit_heads" {
  name                            = "${var.name}heads"
  resource_group_name             = var.resource_group_name
  location                        = var.location
  account_tier                    = "Standard"
  account_replication_type        = "ZRS"
  min_tls_version                 = "TLS1_2"
  https_traffic_only_enabled      = true
  allow_nested_items_to_be_public = false
}

resource "azurerm_storage_share" "audit_heads" {
  name               = "audit-heads"
  storage_account_id = azurerm_storage_account.audit_heads.id
  quota              = 1
}

# ------------------------------------------------------------------------------------------------- the database

resource "azurerm_postgresql_flexible_server" "db" {
  name                          = "${var.name}-db"
  resource_group_name           = var.resource_group_name
  location                      = var.location
  version                       = var.postgres_major_version
  sku_name                      = var.postgres_sku
  storage_mb                    = 32768
  delegated_subnet_id           = var.postgres_subnet_id
  private_dns_zone_id           = var.postgres_private_dns_zone_id
  public_network_access_enabled = false
  authentication {
    active_directory_auth_enabled = true
    password_auth_enabled         = false
    tenant_id                     = data.azurerm_client_config.this.tenant_id
  }
  # A test deployment planned again with the same inputs showed two changes to the server it had just made: the
  # authentication block's tenant, which Azure sets (named above, as the Entra admin's resources name it), and the
  # availability zone, which Azure chooses where none is given. The zone stays Azure's choice: a change to it would
  # move the server.
  lifecycle {
    ignore_changes = [zone]
  }
}

# The server takes one operation at a time: its children are written one after another, the setting, then the database,
# then each Entra admin, each admin after every setting and database (the button's run 2, 17 Dec: four started at once
# and the server refused one). tests/test_terraform_serial_writes.py holds the order.
resource "azurerm_postgresql_flexible_server_configuration" "tls" {
  name      = "require_secure_transport"
  server_id = azurerm_postgresql_flexible_server.db.id
  value     = "on"
}

resource "azurerm_postgresql_flexible_server_active_directory_administrator" "admin" {
  server_name         = azurerm_postgresql_flexible_server.db.name
  resource_group_name = var.resource_group_name
  tenant_id           = data.azurerm_client_config.this.tenant_id
  object_id           = var.postgres_entra_admin_object_id
  principal_name      = var.postgres_entra_admin_name
  principal_type      = "Group"
  depends_on          = [azurerm_postgresql_flexible_server_configuration.tls, azurerm_postgresql_flexible_server_database.console]
}

resource "azurerm_postgresql_flexible_server_database" "console" {
  name       = "onetrace"
  server_id  = azurerm_postgresql_flexible_server.db.id
  depends_on = [azurerm_postgresql_flexible_server_configuration.tls]
}

data "azurerm_client_config" "this" {}

# ---------------------------------------------------------------------------------------------- the database's role

# The identity that makes the console's role (create_db_role): an Entra admin of the server beside the people's group.
# The console's own identity is never an admin.
resource "azurerm_user_assigned_identity" "db_bootstrap" {
  count               = var.create_db_role ? 1 : 0
  name                = "${var.name}-db-bootstrap"
  resource_group_name = var.resource_group_name
  location            = var.location
}

resource "azurerm_postgresql_flexible_server_active_directory_administrator" "bootstrap" {
  count               = var.create_db_role ? 1 : 0
  server_name         = azurerm_postgresql_flexible_server.db.name
  resource_group_name = var.resource_group_name
  tenant_id           = data.azurerm_client_config.this.tenant_id
  object_id           = azurerm_user_assigned_identity.db_bootstrap[0].principal_id
  principal_name      = azurerm_user_assigned_identity.db_bootstrap[0].name
  principal_type      = "ServicePrincipal"
  depends_on          = [azurerm_postgresql_flexible_server_active_directory_administrator.admin]
}

# ---------------------------------------------------------------------------------------------- the service

# The app's identity: the store's container, and the two secrets, and nothing else.
resource "azurerm_user_assigned_identity" "console" {
  name                = "${var.name}-console"
  resource_group_name = var.resource_group_name
  location            = var.location
}

# Where the image is in a private registry: an identity that may only pull, from that registry alone (AcrPull). The app
# and the init-store job pull through it; neither pulls with the console's own identity.
resource "azurerm_user_assigned_identity" "pull" {
  count               = var.registry_name == "" ? 0 : 1
  name                = "${var.name}-pull"
  resource_group_name = var.resource_group_name
  location            = var.location
}

data "azurerm_container_registry" "image" {
  count               = var.registry_name == "" ? 0 : 1
  name                = var.registry_name
  resource_group_name = var.resource_group_name
}

resource "azurerm_role_assignment" "pull" {
  count                = var.registry_name == "" ? 0 : 1
  role_definition_name = "AcrPull"
  scope                = data.azurerm_container_registry.image[0].id
  principal_id         = azurerm_user_assigned_identity.pull[0].principal_id
}

resource "azurerm_role_assignment" "store" {
  scope                = azurerm_storage_container.store.id
  role_definition_name = "Storage Blob Data Contributor"
  principal_id         = azurerm_user_assigned_identity.console.principal_id
}

resource "azurerm_role_assignment" "secrets" {
  scope                = var.key_vault_id
  role_definition_name = "Key Vault Secrets User"
  principal_id         = azurerm_user_assigned_identity.console.principal_id
}

# The environment in its own subnet of the network the database is in: its ingress, the console's TLS proxy, reaches
# the console from that subnet's range (tls_proxy.trusted), and the console reaches the database's private address.
resource "azurerm_container_app_environment" "console" {
  name                       = "${var.name}-env"
  resource_group_name        = var.resource_group_name
  location                   = var.location
  log_analytics_workspace_id = var.log_analytics_workspace_id
  infrastructure_subnet_id   = var.infrastructure_subnet_id
  # A workload-profiles environment, its app and jobs on the Consumption profile: the environment's subnet is
  # delegated to Microsoft.App/environments, as this kind of environment requires.
  workload_profile {
    name                  = "Consumption"
    workload_profile_type = "Consumption"
  }
}

resource "azurerm_container_app_environment_storage" "audit_heads" {
  name                         = "audit-heads"
  container_app_environment_id = azurerm_container_app_environment.console.id
  account_name                 = azurerm_storage_account.audit_heads.name
  share_name                   = azurerm_storage_share.audit_heads.name
  access_key                   = sensitive(var.mount_with_key == "key2" ? azurerm_storage_account.audit_heads.secondary_access_key : azurerm_storage_account.audit_heads.primary_access_key)
  access_mode                  = "ReadWrite"
}

resource "azurerm_container_app_environment_storage" "data" {
  name                         = "data"
  container_app_environment_id = azurerm_container_app_environment.console.id
  account_name                 = azurerm_storage_account.data.name
  share_name                   = azurerm_storage_share.data.name
  # Read from the account when this is applied, never written in a file here; the state holds it (service.md, 4.1).
  access_key  = sensitive(var.mount_with_key == "key2" ? azurerm_storage_account.data.secondary_access_key : azurerm_storage_account.data.primary_access_key)
  access_mode = "ReadWrite"
  # The environment takes one operation at a time: its storages one after another.
  depends_on = [azurerm_container_app_environment_storage.audit_heads]
}

# The store's device key, written once before the first replica: `onetrace-console init-store /data`, started once by
# hand (the runbook's step) with the console's image and the store root's share, and nothing else: no secret, no
# ingress, and no identity but the pull identity where a private registry is named. Never retried: a refusal is final.
resource "azurerm_container_app_job" "init_store" {
  name                         = "${var.name}-init-store"
  location                     = var.location
  resource_group_name          = var.resource_group_name
  container_app_environment_id = azurerm_container_app_environment.console.id
  workload_profile_name        = "Consumption"
  replica_timeout_in_seconds   = 300
  replica_retry_limit          = 0
  # Its one identity, where the image is in a private registry, is the pull identity, to pull and nothing else.
  dynamic "identity" {
    for_each = azurerm_user_assigned_identity.pull
    content {
      type         = "UserAssigned"
      identity_ids = [identity.value.id]
    }
  }
  dynamic "registry" {
    for_each = data.azurerm_container_registry.image
    content {
      server   = registry.value.login_server
      identity = azurerm_user_assigned_identity.pull[0].id
    }
  }
  manual_trigger_config {
    parallelism              = 1
    replica_completion_count = 1
  }
  template {
    volume {
      name         = "data"
      storage_type = "AzureFile"
      storage_name = azurerm_container_app_environment_storage.data.name
      # SMB takes no chmod: files come out 0600 and folders 0700, owned by the image's user (10001), so the
      # device key is private to the console.
      mount_options = "file_mode=0600,dir_mode=0700,uid=10001,gid=10001"
    }
    volume {
      name         = "audit-heads"
      storage_type = "AzureFile"
      storage_name = azurerm_container_app_environment_storage.audit_heads.name
      # The heads are tamper evidence: only the image's user (10001) may write them.
      mount_options = "file_mode=0600,dir_mode=0700,uid=10001,gid=10001"
    }
    container {
      name    = "init-store"
      image   = var.image
      cpu     = 0.25
      memory  = "0.5Gi"
      command = ["python", "-m", "onetrace_console", "init-store", "/data"]
      env {
        name  = "ONETRACE_CONSOLE_AUDIT__ENABLED"
        value = "true"
      }
      env {
        name  = "ONETRACE_CONSOLE_AUDIT__HEAD_LOCATION"
        value = jsonencode("/audit-heads/heads.jsonl")
      }
      volume_mounts {
        name = "data"
        path = "/data"
      }
      volume_mounts {
        name = "audit-heads"
        path = "/audit-heads"
      }
    }
  }
}

# The role job (create_db_role): run as the bootstrap identity, it makes the console's role for the console's identity
# by its object id and applies app_role_grants.sql, app_role.sql's grant lines (deploy/db-role-job). Started by hand, once after
# `terraform apply`; safe to start again. It stops, changing nothing, where the role is another identity's.
resource "azurerm_container_app_job" "db_role" {
  count                        = var.create_db_role ? 1 : 0
  name                         = "${var.name}-db-role"
  location                     = var.location
  resource_group_name          = var.resource_group_name
  container_app_environment_id = azurerm_container_app_environment.console.id
  workload_profile_name        = "Consumption"
  replica_timeout_in_seconds   = 300
  replica_retry_limit          = 0
  identity {
    type         = "UserAssigned"
    identity_ids = concat([azurerm_user_assigned_identity.db_bootstrap[0].id], azurerm_user_assigned_identity.pull[*].id)
  }
  dynamic "registry" {
    for_each = data.azurerm_container_registry.image
    content {
      server   = registry.value.login_server
      identity = azurerm_user_assigned_identity.pull[0].id
    }
  }
  manual_trigger_config {
    parallelism              = 1
    replica_completion_count = 1
  }
  template {
    container {
      name   = "db-role"
      image  = var.db_role_job_image
      cpu    = 0.25
      memory = "0.5Gi"
      env {
        name  = "PGHOST"
        value = azurerm_postgresql_flexible_server.db.fqdn
      }
      env {
        name  = "PGUSER"
        value = azurerm_user_assigned_identity.db_bootstrap[0].name
      }
      env {
        name  = "ROLE"
        value = azurerm_user_assigned_identity.console.name
      }
      env {
        name  = "CONSOLE_OID"
        value = azurerm_user_assigned_identity.console.principal_id
      }
      env {
        name  = "AZURE_CLIENT_ID"
        value = azurerm_user_assigned_identity.db_bootstrap[0].client_id
      }
    }
  }
  lifecycle {
    precondition {
      condition     = var.db_role_job_image != ""
      error_message = "create_db_role is true: db_role_job_image must name the role job's image by its digest."
    }
  }
}

# The jobs step (start_jobs), as the Bicep's startJobs (the Deploy to Azure button's): an identity of its own, holding the
# built-in Container Apps Jobs Operator role (b9a307c4-5aa3-4b52-ba60-2b17c136cd7b) on each of the three jobs and nothing else, starts the role job, then
# init-store, then the index job, through the Bicep's own script (deploy/bicep/start_jobs.sh), and waits for each to
# succeed; the app waits for it. Off by default: README.md starts the jobs by hand. tests/test_terraform_start_jobs.py.
resource "azurerm_user_assigned_identity" "jobs_starter" {
  count               = var.start_jobs ? 1 : 0
  name                = "${var.name}-jobs-starter"
  resource_group_name = var.resource_group_name
  location            = var.location
}

# The index job (start_jobs): `onetrace-console index rebuild`, once, as the console's own identity with the app's own
# settings, so the console's /readyz finds a live index. README.md builds it by hand instead, once a replica runs.
resource "azurerm_container_app_job" "index" {
  count                        = var.start_jobs ? 1 : 0
  name                         = "${var.name}-index"
  location                     = var.location
  resource_group_name          = var.resource_group_name
  container_app_environment_id = azurerm_container_app_environment.console.id
  workload_profile_name        = "Consumption"
  replica_timeout_in_seconds   = 600
  replica_retry_limit          = 0
  identity {
    type         = "UserAssigned"
    identity_ids = concat([azurerm_user_assigned_identity.console.id], azurerm_user_assigned_identity.pull[*].id)
  }
  dynamic "registry" {
    for_each = data.azurerm_container_registry.image
    content {
      server   = registry.value.login_server
      identity = azurerm_user_assigned_identity.pull[0].id
    }
  }
  secret {
    name                = "index-dsn"
    key_vault_secret_id = var.index_dsn_secret_id
    identity            = azurerm_user_assigned_identity.console.id
  }
  secret {
    name                = "replicas-dsn"
    key_vault_secret_id = var.replicas_dsn_secret_id
    identity            = azurerm_user_assigned_identity.console.id
  }
  manual_trigger_config {
    parallelism              = 1
    replica_completion_count = 1
  }
  template {
    volume {
      name          = "data"
      storage_type  = "AzureFile"
      storage_name  = azurerm_container_app_environment_storage.data.name
      mount_options = "file_mode=0600,dir_mode=0700,uid=10001,gid=10001"
    }
    volume {
      name          = "audit-heads"
      storage_type  = "AzureFile"
      storage_name  = azurerm_container_app_environment_storage.audit_heads.name
      mount_options = "file_mode=0600,dir_mode=0700,uid=10001,gid=10001"
    }
    container {
      name    = "index"
      image   = var.image
      cpu     = 0.5
      memory  = "1Gi"
      command = ["python", "-m", "onetrace_console", "index", "rebuild"]
      env {
        name  = "ONETRACE_CONSOLE_AUDIT__ENABLED"
        value = "true"
      }
      env {
        name  = "ONETRACE_CONSOLE_AUDIT__HEAD_LOCATION"
        value = jsonencode("/audit-heads/heads.jsonl")
      }
      env {
        name  = "ONETRACE_CONSOLE_STORAGE__BACKEND"
        value = "azure"
      }
      env {
        name  = "ONETRACE_CONSOLE_STORAGE__ACCOUNT_URL"
        value = azurerm_storage_account.store.primary_blob_endpoint
      }
      env {
        name  = "ONETRACE_CONSOLE_STORAGE__CONTAINER"
        value = azurerm_storage_container.store.name
      }
      env {
        name  = "ONETRACE_CONSOLE_STORAGE__PREFIX"
        value = var.store_prefix
      }
      env {
        name  = "ONETRACE_CONSOLE_INDEX__AUTH"
        value = "entra"
      }
      env {
        name  = "ONETRACE_CONSOLE_REPLICAS__AUTH"
        value = "entra"
      }
      env {
        name  = "ONETRACE_CONSOLE_REPLICAS__ENABLED"
        value = "true"
      }
      env {
        name  = "AZURE_CLIENT_ID"
        value = azurerm_user_assigned_identity.console.client_id
      }
      env {
        name        = "ONETRACE_CONSOLE_INDEX__DSN"
        secret_name = "index-dsn"
      }
      env {
        name        = "ONETRACE_CONSOLE_REPLICAS__DSN"
        secret_name = "replicas-dsn"
      }
      volume_mounts {
        name = "data"
        path = "/data"
      }
      volume_mounts {
        name = "audit-heads"
        path = "/audit-heads"
      }
    }
  }
  depends_on = [azurerm_role_assignment.store, azurerm_role_assignment.secrets]
}

resource "azurerm_role_assignment" "start_db_role" {
  count                = var.start_jobs && var.create_db_role ? 1 : 0
  scope                = azurerm_container_app_job.db_role[0].id
  role_definition_name = "Container Apps Jobs Operator"
  principal_id         = azurerm_user_assigned_identity.jobs_starter[0].principal_id
  principal_type       = "ServicePrincipal"
}

resource "azurerm_role_assignment" "start_init_store" {
  count                = var.start_jobs ? 1 : 0
  scope                = azurerm_container_app_job.init_store.id
  role_definition_name = "Container Apps Jobs Operator"
  principal_id         = azurerm_user_assigned_identity.jobs_starter[0].principal_id
  principal_type       = "ServicePrincipal"
}

resource "azurerm_role_assignment" "start_index" {
  count                = var.start_jobs ? 1 : 0
  scope                = azurerm_container_app_job.index[0].id
  role_definition_name = "Container Apps Jobs Operator"
  principal_id         = azurerm_user_assigned_identity.jobs_starter[0].principal_id
  principal_type       = "ServicePrincipal"
}

resource "azurerm_resource_deployment_script_azure_cli" "start_jobs" {
  count               = var.start_jobs ? 1 : 0
  name                = "${var.name}-start-jobs"
  resource_group_name = var.resource_group_name
  location            = var.location
  version             = var.az_cli_version
  retention_interval  = "PT1H"
  timeout             = "PT40M"
  identity {
    type         = "UserAssigned"
    identity_ids = [azurerm_user_assigned_identity.jobs_starter[0].id]
  }
  environment_variable {
    name  = "RESOURCE_GROUP"
    value = var.resource_group_name
  }
  environment_variable {
    name  = "JOBS"
    value = join(" ", concat(azurerm_container_app_job.db_role[*].name, [azurerm_container_app_job.init_store.name], azurerm_container_app_job.index[*].name))
  }
  script_content = file("${path.module}/../../bicep/start_jobs.sh")
  # The role job signs in as the bootstrap identity, an Entra admin of the server, and grants on the database: both
  # made before it is started.
  depends_on = [
    azurerm_role_assignment.start_db_role,
    azurerm_role_assignment.start_init_store,
    azurerm_role_assignment.start_index,
    azurerm_postgresql_flexible_server_active_directory_administrator.bootstrap,
    azurerm_postgresql_flexible_server_database.console,
  ]
}

resource "azurerm_container_app" "console" {
  name                         = "${var.name}-app"
  resource_group_name          = var.resource_group_name
  container_app_environment_id = azurerm_container_app_environment.console.id
  workload_profile_name        = "Consumption"
  revision_mode                = "Single"
  identity {
    type         = "UserAssigned"
    identity_ids = concat([azurerm_user_assigned_identity.console.id], azurerm_user_assigned_identity.pull[*].id)
  }
  dynamic "registry" {
    for_each = data.azurerm_container_registry.image
    content {
      server   = registry.value.login_server
      identity = azurerm_user_assigned_identity.pull[0].id
    }
  }
  secret {
    name                = "index-dsn"
    key_vault_secret_id = var.index_dsn_secret_id
    identity            = azurerm_user_assigned_identity.console.id
  }
  secret {
    name                = "replicas-dsn"
    key_vault_secret_id = var.replicas_dsn_secret_id
    identity            = azurerm_user_assigned_identity.console.id
  }
  # Explain's model key, where the operator names its Key Vault secret: referenced by id, its value never here.
  dynamic "secret" {
    for_each = var.explain_key_secret_id == "" ? [] : [var.explain_key_secret_id]
    content {
      name                = "explain-key"
      key_vault_secret_id = secret.value
      identity            = azurerm_user_assigned_identity.console.id
    }
  }
  ingress {
    external_enabled = true
    target_port      = 8080
    transport        = "http"
    traffic_weight {
      latest_revision = true
      percentage      = 100
    }
  }
  template {
    min_replicas = var.replicas
    max_replicas = var.replicas
    volume {
      name         = "data"
      storage_type = "AzureFile"
      storage_name = azurerm_container_app_environment_storage.data.name
      # SMB takes no chmod: files come out 0600 and folders 0700, owned by the image's user (10001), so the
      # device key is private to the console.
      mount_options = "file_mode=0600,dir_mode=0700,uid=10001,gid=10001"
    }
    volume {
      name         = "audit-heads"
      storage_type = "AzureFile"
      storage_name = azurerm_container_app_environment_storage.audit_heads.name
      # The heads are tamper evidence: only the image's user (10001) may write them.
      mount_options = "file_mode=0600,dir_mode=0700,uid=10001,gid=10001"
    }
    container {
      name   = "console"
      image  = var.image
      cpu    = 0.5
      memory = "1Gi"
      env {
        name  = "ONETRACE_CONSOLE_HOST"
        value = "0.0.0.0"
      }
      env {
        name  = "ONETRACE_CONSOLE_AUDIT__ENABLED"
        value = "true"
      }
      env {
        name  = "ONETRACE_CONSOLE_AUDIT__HEAD_LOCATION"
        value = jsonencode("/audit-heads/heads.jsonl")
      }
      env {
        name  = "ONETRACE_CONSOLE_STORAGE__BACKEND"
        value = "azure"
      }
      env {
        name  = "ONETRACE_CONSOLE_STORAGE__ACCOUNT_URL"
        value = azurerm_storage_account.store.primary_blob_endpoint
      }
      env {
        name  = "ONETRACE_CONSOLE_STORAGE__CONTAINER"
        value = azurerm_storage_container.store.name
      }
      env {
        name  = "ONETRACE_CONSOLE_STORAGE__PREFIX"
        value = var.store_prefix
      }
      env {
        # The console's TLS proxy is Container Apps' ingress alone (var.tls_proxy_trusted), and no wider: never the
        # environment's subnet, whose other workloads are clients, keyed and audited by their own address.
        name  = "ONETRACE_CONSOLE_TLS_PROXY__TRUSTED"
        value = jsonencode(var.tls_proxy_trusted)
      }
      env {
        name  = "ONETRACE_CONSOLE_SIGN_IN__PUBLIC_URL"
        value = var.public_url
      }
      env {
        name  = "ONETRACE_CONSOLE_INDEX__AUTH"
        value = "entra"
      }
      env {
        name  = "ONETRACE_CONSOLE_REPLICAS__AUTH"
        value = "entra"
      }
      # One of several instances sharing the replicas' database: said outright (replicas.enabled).
      env {
        name  = "ONETRACE_CONSOLE_REPLICAS__ENABLED"
        value = "true"
      }
      env {
        name  = "AZURE_CLIENT_ID"
        value = azurerm_user_assigned_identity.console.client_id
      }
      env {
        name        = "ONETRACE_CONSOLE_INDEX__DSN"
        secret_name = "index-dsn"
      }
      env {
        name        = "ONETRACE_CONSOLE_REPLICAS__DSN"
        secret_name = "replicas-dsn"
      }
      # Explain, where its key's secret is named: the key in the variable explain.toml's key_env names, and
      # explain.toml itself on the data share.
      dynamic "env" {
        for_each = var.explain_key_secret_id == "" ? [] : ["explain"]
        content {
          name        = "ONETRACE_EXPLAIN_KEY"
          secret_name = "explain-key"
        }
      }
      dynamic "env" {
        for_each = var.explain_key_secret_id == "" ? [] : ["explain"]
        content {
          name  = "ONETRACE_EXPLAIN_CONFIG"
          value = "/data/explain/explain.toml"
        }
      }
      volume_mounts {
        name = "data"
        path = "/data"
      }
      volume_mounts {
        name = "audit-heads"
        path = "/audit-heads"
      }
      liveness_probe {
        transport = "HTTP"
        port      = 8080
        path      = "/healthz"
      }
      readiness_probe {
        transport = "HTTP"
        port      = 8080
        path      = "/readyz"
      }
    }
  }
  # With start_jobs, the app is made only once its three jobs have succeeded.
  depends_on = [azurerm_resource_deployment_script_azure_cli.start_jobs]
}
