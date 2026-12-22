# The names the deploy test reads.
output "store_account_url" {
  value = azurerm_storage_account.store.primary_blob_endpoint
}

output "store_container" {
  value = azurerm_storage_container.store.name
}

output "store_prefix" {
  value = var.store_prefix
}

output "database_host" {
  value = azurerm_postgresql_flexible_server.db.fqdn
}

output "app_name" {
  value = azurerm_container_app.console.name
}

output "app_url" {
  value = "https://${azurerm_container_app.console.ingress[0].fqdn}"
}

output "identity_client_id" {
  value = azurerm_user_assigned_identity.console.client_id
}

# The identity's PostgreSQL role, which app_role.sql makes once after `terraform apply` (README.md).
output "postgres_role" {
  value = azurerm_user_assigned_identity.console.name
}

output "init_store_job_name" {
  value = azurerm_container_app_job.init_store.name
}

# The role job, where the template makes the role (create_db_role): started once after `terraform apply`, and again
# whenever the console's identity changes (README.md); "" where it doesn't.
output "db_role_job_name" {
  value = var.create_db_role ? azurerm_container_app_job.db_role[0].name : ""
}
