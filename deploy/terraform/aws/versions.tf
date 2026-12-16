# The console as a service on AWS (section 4 of docs/design/service.md): an S3 bucket for the store, RDS PostgreSQL for
# the index and the replicas' coordination, EFS for the store root the replicas share, and an ECS service on Fargate.
# Validated in CI (deploy-check.yml); applied by the deployer, in their own account.
terraform {
  required_version = ">= 1.6"
  # The state is kept remote and encrypted, never in a local file (an S3 bucket; docs/design/service.md, 4.1). Left
  # empty: `terraform init -backend-config=<the deployer's file>` fills it (README.md). CI's deploy check initialises
  # with -backend=false.
  backend "s3" {}
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }
}
