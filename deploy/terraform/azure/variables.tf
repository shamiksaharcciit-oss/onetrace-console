variable "name" {
  description = "The name every resource is named by: lower-case letters and digits, 3 to 18."
  type        = string
  default     = "onetraceconsole"
  validation {
    condition     = can(regex("^[a-z0-9]{3,18}$", var.name))
    error_message = "name must be 3 to 18 lower-case letters and digits (a storage account's name is built from it)."
  }
}

variable "resource_group_name" {
  description = "The resource group everything is made in."
  type        = string
}

variable "location" {
  description = "The Azure region."
  type        = string
}

variable "log_analytics_workspace_id" {
  description = "The Log Analytics workspace the Container Apps environment logs to."
  type        = string
}

variable "infrastructure_subnet_id" {
  description = "The Container Apps environment's own subnet (a /23 or larger, empty, delegated to Microsoft.App/environments), in the network the database's subnet is in. The console doesn't trust it as its TLS proxy: its other workloads are clients (tls_proxy_trusted)."
  type        = string
  validation {
    condition     = can(regex("^/subscriptions/[^/]+/resourceGroups/[^/]+/providers/Microsoft.Network/virtualNetworks/[^/]+/subnets/[^/]+$", var.infrastructure_subnet_id))
    error_message = "infrastructure_subnet_id must be a subnet's resource id: /subscriptions/<id>/resourceGroups/<group>/providers/Microsoft.Network/virtualNetworks/<network>/subnets/<subnet>."
  }
}

variable "public_url" {
  description = "The https origin people open the console at: the app's own name or the custom domain the deployer points at it."
  type        = string
  validation {
    condition     = startswith(var.public_url, "https://")
    error_message = "public_url must be the console's https origin, such as https://onetrace.example.org."
  }
}

variable "postgres_subnet_id" {
  description = "A subnet delegated to Microsoft.DBforPostgreSQL/flexibleServers: the server has no public address."
  type        = string
}

variable "postgres_private_dns_zone_id" {
  description = "The private DNS zone (privatelink.postgres.database.azure.com) the server's name resolves in."
  type        = string
}

variable "postgres_entra_admin_object_id" {
  description = "The object id of the Entra ID group of people who administer the server: sign-in by Entra ID, no password. Always an admin, beside the bootstrap identity: the way in when the role job fails, and the one that runs app_role.sql by hand where create_db_role is false."
  type        = string
}

variable "create_db_role" {
  description = "Whether the template makes the console's PostgreSQL role itself: a bootstrap identity, made an Entra admin of the server, and a job that runs as it (db_role_job_image). False keeps 1.1's step: the admin group runs app_role.sql by hand (README.md)."
  type        = bool
  default     = true
}

variable "db_role_job_image" {
  description = "The role job's image (deploy/db-role-job), by digest alone: <registry>/<repository>@sha256:<64 hex>. Needed where create_db_role is true."
  type        = string
  default     = ""
  validation {
    condition     = var.db_role_job_image == "" || can(regex("^[^@:]+(:[0-9]+)?(/[^@:]+)*@sha256:[0-9a-f]{64}$", var.db_role_job_image))
    error_message = "db_role_job_image must name the image by its sha256 digest, never by a tag."
  }
}

variable "image" {
  description = "The console's image, by digest alone: <registry>/<repository>@sha256:<64 hex>."
  type        = string
  validation {
    condition     = can(regex("^[^@:]+(:[0-9]+)?(/[^@:]+)*@sha256:[0-9a-f]{64}$", var.image))
    error_message = "image must name the image by its sha256 digest, never by a tag."
  }
}

variable "registry_name" {
  description = "A private Azure Container Registry the image is in, by name, in this resource group: the app and the init-store job pull from it through an identity that may only pull. Empty: the image is pulled without credentials."
  type        = string
  default     = ""
}

variable "replicas" {
  description = "How many replicas of the console serve."
  type        = number
  default     = 2
}

variable "key_vault_id" {
  description = "The Key Vault holding the connection strings, which the app's identity reads."
  type        = string
}

variable "index_dsn_secret_id" {
  description = "The Key Vault secret holding the index's connection string, by its versionless id: exactly host=<server fqdn> dbname=onetrace user=<name>-console sslmode=verify-full sslrootcert=system, with no password (the console signs in with its identity's Entra ID token)."
  type        = string
}

variable "replicas_dsn_secret_id" {
  description = "The Key Vault secret holding the replicas' connection string, by its versionless id: exactly host=<server fqdn> dbname=onetrace user=<name>-console sslmode=verify-full sslrootcert=system, with no password (the console signs in with its identity's Entra ID token)."
  type        = string
}

variable "explain_key_secret_id" {
  description = "Optional: the Key Vault secret holding Explain's model key, by its versionless id (https://<vault>.vault.azure.net/secrets/<name>), made by the operator beforehand. Named here, never read: the template takes no key. Empty leaves Explain not set up."
  type        = string
  default     = ""
}

variable "store_prefix" {
  description = "The prefix the store's names begin with in the container, ending in /."
  type        = string
  default     = "console/"
  validation {
    condition     = endswith(var.store_prefix, "/")
    error_message = "store_prefix must end in /."
  }
}

variable "postgres_sku" {
  description = "The database server's size, as Terraform names it (B_Standard_B1ms: burstable, 1 vCore, 2 GiB). Some regions refuse a size to a subscription (SkuNotAvailable): `az postgres flexible-server list-skus --location <region>` lists those offered."
  type        = string
  default     = "B_Standard_B1ms"
}

variable "postgres_entra_admin_name" {
  description = "The display name of the Entra ID group postgres_entra_admin_object_id names: the PostgreSQL role its members sign in as. Azure acts on the object id; set this to the group's display name."
  type        = string
  default     = "onetrace-console-admins"
}

variable "postgres_major_version" {
  description = "PostgreSQL's major version (docs/design/service.md, section 2)."
  type        = string
  default     = "18"
}

# The console's TLS proxy (tls_proxy.trusted): Container Apps' ingress alone. The default is the range the ingress
# reached the app from, observed on Container Apps (run 1c: a deployment's log read "refused a request from
# 100.100.0.15, outside tls_proxy.trusted"), not documented by Microsoft: "Configure Virtual Networks in Azure Container
# Apps Environments" (https://learn.microsoft.com/en-us/azure/container-apps/custom-virtual-networks) lists
# 100.100.0.0/17 among the addresses a workload profiles environment reserves, and doesn't say which the ingress uses.
variable "tls_proxy_trusted" {
  description = "The CIDR ranges the console trusts as its TLS proxy: Container Apps' ingress alone, never the environment's subnet."
  type        = list(string)
  default     = ["100.100.0.0/17"]
}

variable "start_jobs" {
  description = "Whether the template starts the role job (where create_db_role), then the init-store job, then the index job itself, and waits for each to succeed before the app is made, as the Deploy to Azure button does. False: start them by hand, as README.md says."
  type        = bool
  default     = false
}

variable "az_cli_version" {
  description = "The Azure CLI version the jobs step runs with (start_jobs)."
  type        = string
  default     = "2.67.0"
}

variable "mount_with_key" {
  description = "Which of each storage account's two keys the shares are mounted with: key1 (the default) or key2. Switching to the other key, then renewing the one no longer used, rotates a key without stopping a mount (README.md)."
  type        = string
  default     = "key1"
  validation {
    condition     = contains(["key1", "key2"], var.mount_with_key)
    error_message = "mount_with_key must be key1 or key2."
  }
}
