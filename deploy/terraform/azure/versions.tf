# The console as a service on Azure (section 4 of docs/design/service.md): Blob Storage for the store, Azure Database for
# PostgreSQL for the index and the replicas' coordination, Azure Files for the store root the replicas share, and an
# app on Container Apps. Validated in CI (deploy-check.yml); applied by the deployer, in their own subscription.
# deploy/bicep holds the same in Bicep.
terraform {
  required_version = ">= 1.6"
  # The state is kept remote and encrypted, never in a local file (a Blob container; docs/design/service.md, 4.1). Left
  # empty: `terraform init -backend-config=<the deployer's file>` fills it (README.md). CI's deploy check initialises
  # with -backend=false.
  backend "azurerm" {}
  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "~> 4.0"
    }
  }
}
