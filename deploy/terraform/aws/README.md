# The console on AWS

This Terraform runs the console as a service on AWS (`docs/design/service.md`, section 4):

- an S3 bucket for the store;
- RDS PostgreSQL for the index and the replicas' coordination;
- EFS for the store root the replicas share;
- an ECS service on Fargate in private subnets;
- an Application Load Balancer in front of it, serving HTTPS.

CI's deploy check validates it. Nothing here has been applied to an AWS account.

## HTTPS

The load balancer is in the public subnets named by `public_subnet_ids`.

- **Port 443** serves HTTPS with the ACM certificate named by `certificate_arn`, allowing TLS 1.2 and 1.3 alone.
- **Port 80** only redirects to 443.
- **Who reaches it.** It takes both from `allowed_cidrs`, by default `0.0.0.0/0`; narrow it to your own IPv4 ranges.
- **The tasks** take 8080 from the load balancer alone.
- **The console trusts the load balancer as its TLS proxy:** `tls_proxy.trusted` is the public subnets' ranges, read
  from `public_subnet_ids`, and no wider. It serves only requests from there that say `X-Forwarded-Proto: https`, and
  its redirects go to `public_url` (`docs/design/service.md`, 4.3).

## The state

Terraform keeps its state in an S3 bucket of yours, encrypted and locked: never a local file, and never committed
anywhere. `versions.tf` names `backend "s3" {}` and nothing more. Keep a backend file outside the repository (the
repository ignores `*.tfbackend`), such as `console.tfbackend`:

```
bucket       = "<state bucket>"
key          = "<name>/terraform.tfstate"
region       = "<region>"
encrypt      = true
use_lockfile = true
```

- `encrypt = true` keeps the state encrypted at rest; the bucket blocks public access and keeps versions.
- `use_lockfile = true` locks the state with S3's own lock file (Terraform 1.10 or later). On an older Terraform, name
  a DynamoDB lock table with `dynamodb_table = "<lock table>"` instead.
- Access is by IAM: the role or user that runs Terraform, with access to that bucket (and the table, if any). No key
  goes in the file.

Then `terraform init -backend-config=console.tfbackend`.

## What you bring

- **An ACM certificate** for your console's name, in the same region. Name it with `certificate_arn`. The Terraform
  creates no certificate.
- **The DNS record.** After applying, point your console's name at the output `load_balancer_dns_name`, with a CNAME
  record or a Route 53 alias. The Terraform names no domain. `public_url` is that name, as an https origin.
- **The network:** `vpc_id`, `private_subnet_ids` for the tasks, the database and the file system, and
  `public_subnet_ids` for the load balancer.
- **The image**, by digest, and the two connection strings' secrets (`variables.tf`).

## The runbook: from nothing to a run delivered and checked, and back

The order a person follows. Every name, region, account and secret is a placeholder in `<angle brackets>`; nothing
here names a real one. Two steps can't be done as the deploy stands, and are marked **Gap**.

### 0. What you need first

- An AWS account and a role that may create what this Terraform creates, signed in with the AWS CLI v2
  (`aws sts get-caller-identity` answers).
- Terraform 1.10 or later (`terraform version`).
- A VPC with private subnets for the tasks, the database and the file system, and public subnets for the load
  balancer. The tasks pull their image and reach S3 and Secrets Manager, so the private subnets need a NAT gateway or
  VPC endpoints for ECR, S3, Secrets Manager and CloudWatch Logs.
- The console's image in ECR, by digest: built from `deploy/service/Dockerfile` and pushed, then named as
  `<account>.dkr.ecr.<region>.amazonaws.com/<repository>@sha256:<digest>`.
- An ACM certificate for `<console name>`, issued and in the same region.
- An S3 bucket for the Terraform state, with versioning on and public access blocked ("The state", above).

### 1. The two connection strings' secrets

The task definition names both secrets, so they must exist before `apply`; their values are set in step 4, once the
database is there.

```
aws secretsmanager create-secret --name <name>/index-dsn --secret-string unset
aws secretsmanager create-secret --name <name>/replicas-dsn --secret-string unset
```

Keep both ARNs for step 2.

### 2. The inputs

In a file outside the repository, `<name>.tfvars`:

```
name                    = "<name>"
region                  = "<region>"
vpc_id                  = "<vpc id>"
private_subnet_ids      = ["<private subnet id>", "<private subnet id>"]
public_subnet_ids       = ["<public subnet id>", "<public subnet id>"]
certificate_arn         = "<ACM certificate ARN>"
public_url              = "https://<console name>"
allowed_cidrs           = ["<your IPv4 range>"]
image                   = "<repository>@sha256:<digest>"
index_dsn_secret_arn    = "<ARN from step 1>"
replicas_dsn_secret_arn = "<ARN from step 1>"
```

### 3. Apply

```
cd deploy/terraform/aws
terraform init -backend-config=<path to console.tfbackend>
terraform plan -var-file=<name>.tfvars -out=<name>.plan
terraform apply <name>.plan
```

The service starts its tasks now; they fail their start until steps 4 and 5 are done, and ECS restarts them.

### 4. The connection strings

Read the database's address and its master credentials (RDS keeps them in Secrets Manager):

```
terraform output -raw database_endpoint
aws secretsmanager get-secret-value --secret-id "$(terraform output -raw database_master_secret_arn)" \
  --query SecretString --output text
```

Put the same connection string in both secrets, in this form, with the endpoint's host and port:

```
host=<endpoint host> port=<port> dbname=onetrace user=<master user> password=<master password> sslmode=verify-full
```

**Gap (verify-full on RDS).** `sslmode=verify-full` needs RDS's CA certificate, and the image doesn't hold it; libpq
looks for `~/.postgresql/root.crt` and refuses without it. Until the image carries AWS's RDS bundle and the string names
it (`sslrootcert=<its path in the image>`), the console can't reach the database. Don't lower `sslmode` to get past it.

```
aws secretsmanager put-secret-value --secret-id <name>/index-dsn --secret-string '<connection string>'
aws secretsmanager put-secret-value --secret-id <name>/replicas-dsn --secret-string '<connection string>'
aws ecs update-service --cluster "$(terraform output -raw cluster_name)" \
  --service "$(terraform output -raw service_name)" --force-new-deployment
```

### 5. The device key, the first account and an ingester token

**The device key**, once, right after the apply: a console refuses a store with no key, so the service's tasks
restart until it is there. The init-store task writes it into the store root and exits; it runs on the service's own
subnets and security group, which reach the file system:

```
aws ecs run-task --cluster <cluster> --launch-type FARGATE \
  --task-definition "$(terraform output -raw init_store_task_definition_arn)" \
  --network-configuration "$(aws ecs describe-services --cluster <cluster> --services <service> \
    --query 'services[0].networkConfiguration' --output json)"
```

It exits 0, or 1 where the store already holds a key, which it keeps. Run it once per store, never again.

**Gap (no shell in the container).** The first account is made with `onetrace-console admin create <account>`, its
password read from standard input only, and an ingester token with `onetrace-console token create <principal>`,
printed once. Each needs a shell in a container that has the store mounted, and this deploy has none: ECS Exec isn't
turned on. Until it is, these two can't be done here. Once it is, each is:

```
aws ecs execute-command --cluster <cluster> --task <task id> --container console --interactive \
  --command "onetrace-console <command>"
```

Never pass a password or a token on a command line, and never write a token into a log.

### 6. DNS and the first look

Point `<console name>` at the load balancer, with a CNAME record or a Route 53 alias:

```
terraform output -raw load_balancer_dns_name
```

Then, from a machine in `allowed_cidrs`:

```
curl -sS -o /dev/null -w '%{http_code}\n' https://<console name>/healthz
curl -sS -o /dev/null -w '%{http_code} %{redirect_url}\n' http://<console name>/
```

The first answers 200; the second 301 to `https://<console name>/`. Then sign in at `https://<console name>/` with the
account from step 5.

### 7. A run delivered and checked

Send one finished run folder with the ingester token, as `docs/intake.md` says ("Examples"), with
`CONSOLE_URL=https://<console name>` and the token in `CONSOLE_TOKEN`. It answers 200 with `accepted` true, for a run
stored now or already held with the same files. Then open the run's page from Runs, and check that its Proof page shows
the verifier's rows for it.

### 8. Teardown

Everything this Terraform made goes; the state bucket, the image, the certificate and the two secrets are yours, and
stay until you remove them.

```
terraform destroy -var-file=<name>.tfvars
```

Two things stop `destroy` until you choose to clear them, both on purpose:

- **The database has deletion protection.** Turn it off first, naming the instance Terraform made
  (`terraform state show aws_db_instance.db` gives its `identifier`):

  ```
  aws rds modify-db-instance --db-instance-identifier <identifier> --no-deletion-protection --apply-immediately
  ```

  `destroy` then keeps a final snapshot, `<name>-final`. Delete it from RDS when it's no longer wanted.
- **The store's bucket is versioned and must be empty.** `aws s3 rm --recursive` leaves every earlier version, so empty
  it with the S3 console's Empty action on the bucket `terraform output -raw store_bucket` names. This deletes every
  stored run for good.
