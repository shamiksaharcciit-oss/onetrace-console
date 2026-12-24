# The console on Azure

This Terraform runs the console as a service on Azure (`docs/design/service.md`, section 4):

- a Blob container for the store;
- PostgreSQL Flexible Server for the index and the replicas' coordination;
- an Azure Files share for the store root the replicas share;
- a Container App, whose ingress serves HTTPS.

CI's deploy check validates it. It has been applied to an Azure account in a test run, and the fixes that run found
are in this release. `deploy/bicep/main.bicep` builds the same, with the same inputs.

## The network, and HTTPS

- **The environment's subnet.** The Container Apps environment sits in its own subnet, `infrastructure_subnet_id`: a
  /23 or larger, empty, and delegated to `Microsoft.App/environments`, in the network the database's subnet
  (`postgres_subnet_id`) is in. The environment is a workload-profiles one, its app and jobs on the `Consumption`
  profile, and that kind of environment takes only a delegated subnet. The console reaches the database's private
  address from there.
- **The database's subnet.** `postgres_subnet_id` is delegated to `Microsoft.DBforPostgreSQL/flexibleServers`.
- **The region.** The storage accounts are zone-redundant (ZRS), so the region must have availability zones. The
  database's size, Burstable B1ms, can be refused in some regions for some subscriptions (Central India refused it;
  South India and East US 2 accepted it). Try another region before changing the template.
- **TLS ends at the ingress.** The ingress reaches the console on 8080 in plain HTTP, from Container Apps' own range.
  So the console trusts that range alone as its TLS proxy (`tls_proxy_trusted`, default `["100.100.0.0/17"]`,
  observed on Container Apps, not documented by Microsoft), and no wider: never the environment's subnet, whose other
  workloads are clients, keyed and audited by their own address. It serves only
  requests from there that say `X-Forwarded-Proto: https`, and its redirects go to `public_url`
  (`docs/design/service.md`, 4.3).

## The store root's share, and its mount options

The store root is an Azure Files share, mounted over SMB into the app and the init-store job. SMB takes no `chmod`:
a file's mode is the one the mount gives it. The console writes its device key there, and refuses to write a key any
other user could read. So both templates mount the share with `file_mode=0600,dir_mode=0700,uid=10001,gid=10001`
(the volume's `mount_options`, `mountOptions` in the Bicep): files come out 0600 and folders 0700, owned by the user
the image runs as (10001, `deploy/service/Dockerfile`). Without them, the share's files are readable by every user
and `init-store` refuses, naming these options. The audit-heads share is mounted the same way: it holds no secret,
but the heads are tamper evidence, and under SMB's default mount any user in the container could rewrite them. Keep them if you change the image's user, with its id in place of
10001.

## Explain

Explain sends a comparison's suggested explanation request to a model only when a person presses Send. Its key is
never in the template: Terraform and Bicep name the Key Vault secret you made, by its id, and never take or write its
value, so it is in no state, output or log. Without the secret, Explain reads "Explain: not set up".

1. **The model, on the share.** Write `explain.toml`, holding the model and the name of the variable the key is in,
   never a key:

   ```
   [model]
   provider = "<provider>"
   name = "<model>"
   key_env = "ONETRACE_EXPLAIN_KEY"
   ```

   and put it on the data share at `explain/explain.toml`. Azure Files signed in with Entra ID (`--auth-mode login`)
   takes a request only with its backup intent, `--enable-file-backup-request-intent`, and from someone holding a file
   data role on the storage account, such as Storage File Data Privileged Contributor (`az role assignment create
   --role "Storage File Data Privileged Contributor" --assignee <you> --scope <storage account id>`):

   ```
   az storage directory create --account-name <storage account> --share-name <data share> --name explain \
     --auth-mode login --enable-file-backup-request-intent
   az storage file upload --account-name <storage account> --share-name <data share> --source explain.toml \
     --path explain/explain.toml --auth-mode login --enable-file-backup-request-intent
   ```

2. **The key, in Key Vault, never on a command line.** From a file only you can read, deleted afterwards:

   ```
   az keyvault secret set --vault-name <vault> --name <name>-explain-key --file <file holding the key>
   ```

   or from a prompt: `read -rs KEY && printf '%s' "$KEY" | az keyvault secret set --vault-name <vault> --name
   <name>-explain-key --file /dev/stdin && unset KEY`.

3. **Name it to the template:** `explain_key_secret_id = "https://<vault>.vault.azure.net/secrets/<name>-explain-key"`
   (Bicep: `explainKeySecretUri`), versionless, then apply. The app then holds the key in `ONETRACE_EXPLAIN_KEY` and
   reads `ONETRACE_EXPLAIN_CONFIG=/data/explain/explain.toml`. Its identity already reads the vault's secrets.

4. **A new revision** (step 7's command): Key Vault secrets are read when a revision starts.

5. **Check:** the settings menu's Explain row reads "Explain: on, <model> (<provider>)". "Explain: key not found"
   means the secret didn't reach the app; "Explain: not set up" means `explain/explain.toml` isn't on the share.

## Neighbours by input

Off on Azure until an admin turns it on at `/neighbours/setup`. Its model, all-MiniLM-L6-v2, is read from the data
share at `neighbours/models/sentence-transformers_all-MiniLM-L6-v2@1110a243fdf4706b3f48f1d95db1a4f5529b4d41/`.

- **Recommended: place the pinned files first.** On a machine that can reach huggingface.co, fetch these five files
  of `sentence-transformers/all-MiniLM-L6-v2` at revision `1110a243fdf4706b3f48f1d95db1a4f5529b4d41`
  (`https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/resolve/1110a243fdf4706b3f48f1d95db1a4f5529b4d41/<file>`),
  check each by its sha256, keep the paths, and upload the folder:

  | file | sha256 |
  |---|---|
  | `onnx/model.onnx` | `6fd5d72fe4589f189f8ebc006442dbb529bb7ce38f8082112682524616046452` |
  | `tokenizer.json` | `be50c3628f2bf5bb5e3a7f17b1f74611b2561a3a27eeab05e5aa30f411572037` |
  | `sentence_bert_config.json` | `fc1993fde0a95c24ec6c022539d41cf6e2f7c9721e5415d6fb6897472a9cd4b7` |
  | `1_Pooling/config.json` | `4be450dde3b0273bb9787637cfbd28fe04a7ba6ab9d36ac48e92b11e350ffc23` |
  | `modules.json` | `84e40c8e006c9b1d6c122e02cba9b02458120b5fb0c87b746c41e0207cf642cf` |

  ```
  az storage file upload-batch --account-name <storage account> --destination <data share> --source <folder> \
    --destination-path neighbours/models/sentence-transformers_all-MiniLM-L6-v2@1110a243fdf4706b3f48f1d95db1a4f5529b4d41 \
    --auth-mode login --enable-file-backup-request-intent
  ```

  Then turn it on at `/neighbours/setup`: each file there and matching its sha256 is kept as it is, nothing is
  fetched, and the app needs no access to huggingface.co.
- **The other way:** turn it on at `/neighbours/setup` with nothing placed. The app then fetches the five files,
  about 90 MB, from huggingface.co over HTTPS, once. **An environment with restricted outbound traffic must use the
  first way.**

## Signing in to PostgreSQL

The server takes Entra ID tokens alone; it has no password sign-in. The console signs in with its managed identity's
token (`index.auth` and `replicas.auth` are `entra`; `AZURE_CLIENT_ID` names the identity).

- **The two connection strings**, in the Key Vault secrets `index_dsn_secret_id` and `replicas_dsn_secret_id` name,
  are exactly this form, with no password:

  ```
  host=<server fqdn> dbname=onetrace user=<name>-console sslmode=verify-full sslrootcert=system
  ```

  `<server fqdn>` is the output `database_host`; `<name>-console` is the output `postgres_role`.
- **The identity's role, by the role job (`create_db_role`, true by default).** The template makes a second Entra
  admin of the server, the identity `<name>-db-bootstrap`, and a Container Apps job that runs as it, from the role
  job's image (`db_role_job_image`, by digest; built from `deploy/db-role-job`). Start it once after `terraform apply`:

  ```
  az containerapp job start --name <db_role_job_name> --resource-group <resource group>
  ```

  It makes the role `<name>-console` for the console's identity by its object id, then applies
  `app_role_grants.sql` (`app_role.sql`'s own grants). It is safe to start again: a role that is already the
  console's identity's, however it was made (by this job, or by name with `app_role.sql` on 1.1), gets its grants
  again and nothing else; a role of that name for any other identity stops the job, exit 2, changing nothing. The
  console's identity is never an admin. **When the job fails**, the people's group (`postgres_entra_admin_object_id`,
  always an admin) is the way in: a member signs in as below and puts it right by hand.
  The job's exit code says what to do: **0** done; **1** no token for the database (the bootstrap identity);
  **2** refused, the role is another identity's or no Entra role (fix it by hand, as below); **3** the server
  couldn't be reached or a query failed (start the job again).
  **The bootstrap identity stays an Entra admin of the server**, so anyone who can start or change the job
  `<name>-db-role` effectively has admin rights on the database: restrict who can manage it.
- **The identity's role by hand, once after `terraform apply` (`create_db_role = false`, as on 1.1).** A member of the
  server's admin group, signed in with Entra ID, runs `app_role.sql`. It makes the identity's role and grants it what the index and the replicas' tables need, on
  the database `onetrace` alone:

  ```
  export PGPASSWORD="$(az account get-access-token --resource-type oss-rdbms --query accessToken -o tsv)"
  psql "host=<server fqdn> dbname=postgres user=<admin group's name> sslmode=verify-full sslrootcert=system" \
    -v ON_ERROR_STOP=1 -v role=<name>-console -f app_role.sql
  ```

  Until it has run, the console's start-up finds the database refusing its token's role, and says so.

## The state

Terraform keeps its state in a Blob container of yours, in a storage account apart from the console's: never a local
file, and never committed anywhere. The state holds the Azure Files key (`docs/design/service.md`, 4.1).
`versions.tf` names `backend "azurerm" {}` and nothing more. Keep a backend file outside the repository (the
repository ignores `*.tfbackend`), such as `console.tfbackend`:

```
resource_group_name  = "<state resource group>"
storage_account_name = "<state storage account>"
container_name       = "<state container>"
key                  = "<name>.terraform.tfstate"
use_azuread_auth     = true
```

- `use_azuread_auth = true` reaches the account by Entra ID, as whoever runs Terraform, with the Storage Blob Data
  Contributor role on the container; no account key goes in the file. Turn shared keys off on that account.
- Blob Storage keeps the state encrypted at rest, and the backend locks the state with a lease on its blob while
  Terraform runs.

Then `terraform init -backend-config=console.tfbackend`.

## Security: the storage accounts' keys

The data and audit-heads storage accounts keep shared-key access: Container Apps mounts an Azure Files share with its
account's key, so the template gives the environment each account's key. Both keys are then in Terraform's state, and
in the environment's storage definitions. Keep the state where only the people who deploy can read it ("The state",
above). Mounting the shares without keys isn't offered yet.

**Rotating them.** The shares are mounted with the key `mount_with_key` names (`mountWithKey` in the Bicep): key1 by
default, or key2. Rotate by switching to the other key first, so no renewal touches a key in use. With key1 in use:

```
terraform apply -var mount_with_key="key2"
az storage account keys renew --resource-group <resource group> --account-name <storage account> --key key1
```

and at the next rotation, back the other way:

```
terraform apply -var mount_with_key="key1"
az storage account keys renew --resource-group <resource group> --account-name <storage account> --key key2
```

Renew each for the data account and the audit-heads account. The apply mounts new and restarted replicas with the
other key before the renewal, and the running ones keep the mount they have. With the Bicep, deploy it again with
`mountWithKey` set in place of `terraform apply -var`.

## What you bring

- **The network:** the environment's subnet and the database's delegated subnet, in one virtual network, and the
  private DNS zone linked to it.
- **`public_url`:** the https origin people open the console at, the app's own name or a custom domain you point at
  it.
- **The image**, by digest, and the two connection strings' Key Vault secrets (`variables.tf`), and, for Explain, its
  key's secret, optionally ("Explain", above).

The image installs the `[azure]` extra (`requirements-azure.lock`), which is supported on Linux only.

## The runbook: from nothing to a run delivered and checked, and back

The order a person follows. Every name, region, subscription and secret is a placeholder in `<angle brackets>`;
nothing here names a real one. One step needs a change the deploy can't make, and is marked **Gap**. The Bicep has a
short section of its own, after the runbook.

### 0. What you need first

- An Azure subscription and an account that may create what this Terraform creates, signed in with the Azure CLI
  (`az account show` answers).
- Terraform 1.10 or later (`terraform version`).
- A resource group, `<resource group>`, and a Log Analytics workspace for the environment's logs.
- One virtual network holding:
  - the environment's subnet, `infrastructure_subnet_id`: a /23 or larger, empty, delegated to
    `Microsoft.App/environments`;
  - the database's subnet, `postgres_subnet_id`, delegated to `Microsoft.DBforPostgreSQL/flexibleServers`;
  - and a private DNS zone, `<name>.private.postgres.database.azure.com`, linked to the network.
- A Key Vault that uses Azure RBAC for its permissions, `key_vault_id`.
- An Entra ID group that administers the server, `postgres_entra_admin_object_id`, with you in it.
- The console's image, by digest, built from `deploy/service/Dockerfile` and pushed. From a private Azure Container
  Registry in the resource group, give its name as `registry_name`: the app and the init-store job then pull through
  an identity of their own that holds only AcrPull on that registry. Left empty, the image is pulled without
  credentials. The registry must be in the deployment's resource group; a registry elsewhere needs its pull role
  granted separately.
- A storage account and container for the Terraform state ("The state", above).

**Building the images so their digests depend on the commit alone.** Two builds of one commit, on any two hosts with
the same BuildKit release (it compresses the layers), make the same digests when built this way: the commit's own time
for every timestamp, no provenance or SBOM attestation, and the files' modes set by the Dockerfiles themselves (every
`COPY` gives its mode). The console's wheel inside is built by the image's own Python, the same on every host. From a checkout of
the commit, with the folder holding the approvals extra's wheel (`oneloop_verify-0.2.2-py3-none-any.whl`):

```
export SOURCE_DATE_EPOCH="$(git log -1 --format=%ct)"
docker buildx build -f deploy/service/Dockerfile --build-context approvals=<folder with the wheel> \
  --build-arg SOURCE_DATE_EPOCH="$SOURCE_DATE_EPOCH" --provenance=false --sbom=false --no-cache \
  --output "type=image,name=<registry>/onetrace-console:<commit>,rewrite-timestamp=true,push=true" .
docker buildx build -f deploy/db-role-job/Dockerfile \
  --build-arg SOURCE_DATE_EPOCH="$SOURCE_DATE_EPOCH" --provenance=false --sbom=false --no-cache \
  --output "type=image,name=<registry>/onetrace-console-db-role:<commit>,rewrite-timestamp=true,push=true" .
```

Each build starts from no cache (`--no-cache`): a cached layer can keep the times of an earlier build, at another
commit, as `rewrite-timestamp` only lowers a later time. On Docker Desktop, add `unpack=false` to each `--output`. In PowerShell, the commit's time is
`$env:SOURCE_DATE_EPOCH = (git log -1 --format=%ct)`, and each line continues with a backtick.

### 1. The two connection strings' secrets

The app names both secrets, so they must exist before `apply`; their values are set in step 4, once the server's
name is known. Until then the app's first revision holds the placeholder: Container Apps reads a Key Vault secret when
a revision starts, so step 7 starts a new revision once the real values are set.

```
az keyvault secret set --vault-name <vault> --name <name>-index-dsn --value unset
az keyvault secret set --vault-name <vault> --name <name>-replicas-dsn --value unset
```

Each secret's versionless id is `https://<vault>.vault.azure.net/secrets/<secret name>`.

### 2. The inputs

In a file outside the repository, `<name>.tfvars`:

```
name                           = "<name>"
resource_group_name            = "<resource group>"
location                       = "<region>"
log_analytics_workspace_id     = "<workspace resource id>"
infrastructure_subnet_id       = "<environment subnet resource id>"
public_url                     = "https://<console name>"
postgres_subnet_id             = "<database subnet resource id>"
postgres_private_dns_zone_id   = "<private DNS zone resource id>"
postgres_entra_admin_object_id = "<admin group object id>"
postgres_entra_admin_name      = "<admin group's display name>"
image                          = "<registry>/<repository>@sha256:<digest>"
db_role_job_image              = "<registry>/onetrace-console-db-role@sha256:<digest>"
registry_name                  = "<registry name, or empty>"
key_vault_id                   = "<Key Vault resource id>"
index_dsn_secret_id            = "https://<vault>.vault.azure.net/secrets/<name>-index-dsn"
replicas_dsn_secret_id         = "https://<vault>.vault.azure.net/secrets/<name>-replicas-dsn"
# and, for Explain, optionally ("Explain", above):
# explain_key_secret_id        = "https://<vault>.vault.azure.net/secrets/<name>-explain-key"
```

`db_role_job_image` is the role job's image from step 0, by digest; it is needed while `create_db_role` is true, its
default. `postgres_entra_admin_name` is the admin group's display name: Azure acts on the object id, and the name is the
PostgreSQL role the group's members sign in as (`onetrace-console-admins` when not given). `postgres_sku` is the
database's size, `B_Standard_B1ms` when not given. Some regions refuse a size to a subscription, and the apply then
stops at the database with `SkuNotAvailable`: `az postgres flexible-server list-skus --location <region>` lists the
sizes a region offers you; set `postgres_sku` to one of them, or choose another region.

### 3. Apply

```
cd deploy/terraform/azure
terraform init -backend-config=<path to console.tfbackend>
terraform plan -var-file=<name>.tfvars -out=<name>.plan
terraform apply <name>.plan
```

The app starts its replicas now; they fail their start until steps 4 to 6 are done.

### 4. The connection strings

Both secrets hold the same string, with no password:

```
host=<database_host> dbname=onetrace user=<postgres_role> sslmode=verify-full sslrootcert=system
```

`<database_host>` and `<postgres_role>` are `terraform output -raw database_host` and `terraform output -raw
postgres_role`.

**Why `sslrootcert=system`.** With `sslmode=verify-full` and no `sslrootcert`, libpq looks for
`~/.postgresql/root.crt` and refuses without it. `sslrootcert=system` has it check the server's certificate against the
system's trusted roots, which hold Azure's. Every form here, and the inputs' descriptions, carry it.

```
az keyvault secret set --vault-name <vault> --name <name>-index-dsn --value '<connection string>'
az keyvault secret set --vault-name <vault> --name <name>-replicas-dsn --value '<connection string>'
```

### 5. The identity's database role

Or set `start_jobs = true`: the template then starts the role job, init-store and the index job itself and waits
for each to succeed before the app is made, as the Deploy to Azure button does; the steps below are for the
default, `false`.

The role job makes it, by default (`create_db_role`, true): once, right after the apply, start it, and check it ended
with exit 0 ("Signing in to PostgreSQL", above, gives what each exit code means):

```
az containerapp job start --name "$(terraform output -raw db_role_job_name)" --resource-group <resource group>
az containerapp job execution list --name "$(terraform output -raw db_role_job_name)" \
  --resource-group <resource group> --query "max_by([], &properties.startTime).properties.status" -o tsv
```

Wait until it reads `Succeeded` before going on; the app is not ready until both jobs have succeeded.

Its execution reads `Succeeded` when the role is made; one that reads `Failed` names its exit code in its log. Starting
it again is safe. Only where it can't run (`create_db_role = false`, or a failure its exit code says to fix by hand)
does a member of the admin group run `app_role.sql` with `psql`, signed in by an Entra ID token, as that section gives
it. Until the role is there, the console's start-up says the database refuses its token's role.

### 6. The device key, the index, the first account and an ingester token

**The device key**, once, right after the apply: a console refuses a store with no key, so the replicas restart
until it is there. The init-store job writes it into the share and exits:

```
az containerapp job start --name "$(terraform output -raw init_store_job_name)" --resource-group <resource group>
az containerapp job execution list --name "$(terraform output -raw init_store_job_name)" \
  --resource-group <resource group> --query "max_by([], &properties.startTime).properties.status" -o tsv
```

Wait until it reads `Succeeded` before going on; the app is not ready until both jobs have succeeded.

It exits 0, or 1 where the store already holds a key, which it keeps; `az containerapp job execution list --name
<job> --resource-group <resource group>` shows how it ended. Run it once per store, never again.

**The index.** The console is not ready until its index is built. Once a replica is running, build the index, empty on a
new store:

```
az containerapp exec --name "$(terraform output -raw app_name)" --resource-group <resource group> \
  --command "onetrace-console index rebuild"
```

The first account is made with `onetrace-console admin create <account>`, its password read from standard input only,
and an ingester token with `onetrace-console token create <principal>`, printed once. Each runs in a replica, which
starts once the key is there:

```
az containerapp exec --name "$(terraform output -raw app_name)" --resource-group <resource group> \
  --command "onetrace-console <command>"
```

Never pass a password or a token on a command line, and never write a token into a log.

### 7. Restart on a new revision, and the first look

Once steps 4 to 6 are done, start a new revision. Container Apps reads the Key Vault secrets when a revision starts,
so the first revision keeps the placeholder that step 1 set, and a restart of it keeps it too; a new revision reads
the values step 4 set. A connection string the console can't read stops it with one line naming the setting
(`index.dsn` or `replicas.dsn`), never the string's text.

```
az containerapp update --name "$(terraform output -raw app_name)" --resource-group <resource group> \
  --revision-suffix "secrets-$(date -u +%Y%m%d%H%M)"
```

Setting the real values before the app's first revision would do as well, but the server's name, which they hold,
is known only after `apply`, which makes that revision; so this guide starts a new one.

`terraform output -raw app_url` is the app's own address. Open the console at `public_url`: that address, or a custom
domain you point at the app, which must match `public_url`. Then:

```
curl -sS -o /dev/null -w '%{http_code}\n' https://<console name>/healthz
```

It answers 200. Sign in at `https://<console name>/` with the account from step 6.

### 8. A run delivered and checked

Send one finished run folder with the ingester token, as `docs/intake.md` says ("Examples"), with
`CONSOLE_URL=https://<console name>` and the token in `CONSOLE_TOKEN`. It answers 200 with `accepted` true, for a run
stored now or already held with the same files. Then open the run's page from Runs, and check that its Proof page shows
the verifier's rows for it.

### 9. Teardown

```
terraform destroy -var-file=<name>.tfvars
```

Everything this Terraform made goes, the store's container and its runs with it, for good. The resource group, the
network, the Key Vault and its secrets, the admin group, the image and the state are yours, and stay until you
remove them.

### The Bicep

`deploy/bicep/main.bicep` makes the same deployment, with the same inputs under Bicep's names (`registryName` for
`registry_name`, and so on) and the same outputs (`initStoreJobName` for `init_store_job_name`). For those who deploy
with Azure's own tooling, step 3 is:

```
az deployment group create --resource-group <resource group> --template-file deploy/bicep/main.bicep \
  --parameters @<name>.parameters.json
```

Steps 5 and 6 start the two jobs in that order, the role job first, each read from the deployment's outputs
(`dbRoleJobName`, `initStoreJobName`):

```
az containerapp job start --name <dbRoleJobName> --resource-group <resource group>
az containerapp job execution list --name <dbRoleJobName> --resource-group <resource group> \
  --query "max_by([], &properties.startTime).properties.status" -o tsv
```

Wait until it reads `Succeeded` before going on; the app is not ready until both jobs have succeeded.

```
az containerapp job start --name <initStoreJobName> --resource-group <resource group>
az containerapp job execution list --name <initStoreJobName> --resource-group <resource group> \
  --query "max_by([], &properties.startTime).properties.status" -o tsv
```

Wait until it reads `Succeeded` before going on; the app is not ready until both jobs have succeeded.

The Deploy to Azure button starts both itself (`startJobs`); a deployment from this file leaves it off.

Every other step is as above, each output read with `az deployment group show --resource-group <resource group>
--name main --query properties.outputs` in place of `terraform output`. For teardown, delete the resources it made,
each by name; deleting the resource group takes everything in it with them.
