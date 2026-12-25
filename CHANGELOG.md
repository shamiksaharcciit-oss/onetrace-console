# Changelog

## [1.4.0] - 2026-12-25

### Added

- Entra tenants mapped to teams. On the console's machine, `onetrace-console tenants map`, `unmap` and `list` map an Entra tenant id to one of the configured teams; each change is recorded in the audit log, and one the log can't record is refused. `/admin/tenants` shows the mapping to admins and flags a mapped team the configuration no longer holds.
- A run's team narrowed by its agent's mapped tenant. With teams, a run delivered by a team's token whose agent states an Entra tenant (`agent_identity`, the entra-agent-id profile) that an admin mapped to another team is refused, 403, and nothing is stored; the answer names no team, and the audit log records it as `run.narrowed`. An unmapped tenant, a tenant mapped to the delivery's own team, a run that states none, and a console without teams are taken as before.
- An agent's identity beside the agent tree. A step whose receipt carries `agent_identity` (the entra-agent-id profile) shows "Identity stated", with the tenant, the agent, its app id and its blueprint as the record states them. A stated identity is never shown as verified, and a person the agent acted for is never named.
- The Azure templates take the storage key the data and audit-heads shares are mounted with, key1 (the default) or key2, so a key is rotated by switching to the other first and only then renewing the one no longer used: no renewal stops a mount.
- With `start_jobs` (off by default), the Azure Terraform starts the console's jobs, the role job, init-store and the index job, and waits for each, as the Bicep's `startJobs` does.
- `deploy/azure-button/RUN.md`: the read-only checks to run after a deployment from the Deploy to Azure button.

### Changed

- The Deploy to Azure button's region check stops with the region's refusal alone, without az's pricing warning ahead of it.
- When starting a job fails for a reason other than authorization, the jobs step prints the last lines of az's own error before it refuses.

### Fixed

- Where the installed verifier's version can't be read, a run's check keeps the failure, no longer read as "not checked".
- A file under inputs/ that no receipt lists keeps its name withheld on the incidents page whatever stops the verifier's report from being read.
- A console that stops with an error while it starts lets go of its store folder's lock, so the next start, in the same process or another, works at once.
- An Explain claim's text never shows the name of a file under inputs/ that no receipt lists: on the comparison page and the AI reading card such a name reads "(name withheld; counted under Kept inputs)", as on the run's own pages.

### Known issues in 1.4.0

- Runs recorded through Agent Framework read "couldn't check" under onetrace 0.12: the verifier has no documented bases for Agent Framework's effect labels, so it doesn't check them (`effect_label as the producer documents it`, not run), and the effect labels are part of what the run claims. LangGraph runs are not affected.

## [1.3.0] - 2026-12-23

### Console 1.3 at a glance

These are the release notes for console 1.3; every change is set out under Added, Changed and Fixed below.

- **What 1.3 adds.** A Deploy to Azure button: one console in your subscription from the release's own template.
  Screen B: a growth request approved or declined on a page by a person holding the workflow's growth-approver role,
  with growth API 0.2 carrying what that page presented. A run's memory flags as a file. Agents' runs (format 0.8) on
  a run's page. The deploy files in the public repository, and `neighbours.by_default`.
- **onetrace 0.12.** The console takes onetrace and onetrace-verify 0.12 (`>=0.12,<0.13`); the lock pins the tested
  files by their sha256: onetrace 0.12.0 (wheel 9a5ee04933667585a75a4168905592853ad3771d512b8ee61dba97e2989996ce, sdist
  57318c8fd1785df2721953291618e35b6e4c7f67bfe796000ab53b0bd54c2bf2) and onetrace-verify 0.12.0 (wheel
  a8d3f9b7a3a9fcf98f7a9d1a83065e3dba5bed09f205ba86a9bc47335885835e, sdist
  7a01a0ef91cbacf5f0aa86f21bbed00be53dd863f42e5a1e871c72b0277a3157), as PyPI serves them.
- **The console depends on onetrace and onetrace-verify 0.12.** It takes any 0.12 release of each, and its lock holds
  0.12.0, with onetrace-explain 0.3.5, the release that accepts onetrace 0.12.
- **Upgrading: growth API 0.2.** A request's status answered on screen B carries `presented`, and an answer event may
  carry it as `payload.presented`, which must equal the console's record. 0.1.3 clients are unaffected.
- **The Deploy to Azure button.** One console in your subscription from the release's own template, with the network,
  the private DNS zone, the Key Vault and the registry made for it; the images are the release's, by digest, each
  checked against its fingerprint before it is used.
- **Screen B: a growth request answered on a page.** At `/growth/<workflow>/requests/<request id>`, by a person
  holding the workflow's growth-approver role.
- **A run's memory flags as a file.** `onetrace-console memory flags <run> --hops N --json`, and each pipeline's
  Memory tab offers each of its runs' file.
- **Agents' runs.** On a run's page, each step whose record carries `agent_run`, under the executor or the agent run
  that started it, with onetrace-verify 0.12's rows for it.
- **`neighbours.by_default`.** True by default; set false, a single-user console on this machine never turns
  neighbours by input on by itself, so the default model is never fetched.
- **The deploy files are in the public repository.** The Terraform for Azure and AWS, the Bicep, the Helm chart, the
  service image's Dockerfile and the database role job.
- **Neighbours by input's embedder is in the `[neighbours]` extra again.** The console installs on every platform;
  install with `pip install "onetrace-console[neighbours]"` for neighbours by input.
- **The 1.2.0 known issues.** Fixed in 1.3, each under Fixed below; they are listed as they were under "Known issues
  in 1.2.0".

### Added

- A Deploy to Azure button (`deploy/azure-button`): one console in your subscription from the release's own template, with the network, the private DNS zone, the Key Vault and the registry made for it, the connection strings written before the console's first revision, and a first check that stops before anything is made where the region doesn't offer PostgreSQL Flexible's Burstable B1ms. The release's images are copied into your registry by digest, or built there from the release's source, and each is checked against the release's fingerprint (the sha256 of its layers' ids); a mismatch stops the deployment before the console is made. `main.bicep`'s `publicUrl` may now be left empty for the app's own address.
- Screen B: a growth request answered on a page. A person holding a workflow's growth-approver role opens `/growth/<workflow>/requests/<request id>` and approves or declines it there. The page is drawn from one presentation packet (`onetrace-console-presentation/1`), and the answer is bound to it: an answer from a page drawn before the request changed is refused, and nothing is decided. The console keeps the packet, and by default the exact HTML it sent (`growth.keep_presented_html`), and later an image of that HTML made apart from the answer. Every record says what was sent to the person's session, never that it was seen or read.
- Growth API 0.2: the status of a request answered on screen B carries `presented`, and an answer event may carry it as `payload.presented`, which must equal the console's record (step 3b). 0.1.3 clients are unaffected.
- A run's memory flags as a file (`onetrace-console-memory-flags/1`): `onetrace-console memory flags <run> --hops N --json` for its lineage up to 4 hops, and each pipeline's Memory tab offers each of its runs' file at 2 hops. The file lists the runs the console judged and each flagged write with what its flag rests on; it holds no stored value and no plain key.
- The deploy files are in the public repository: the Terraform for Azure and AWS, the Bicep, the Helm chart, the service image's Dockerfile and its check, and the database role job, each cloud's runbook in its README. Each file the README, these notes or PyPI's page links to is in the repository at that path, and a test holds it so.
- `neighbours.by_default` (true by default): set false, a single-user console on this machine never turns neighbours by input on by itself, from its store's first start, so the default model is never fetched; it can still be turned on at `/neighbours/setup`. In the configuration file, or `ONETRACE_CONSOLE_NEIGHBOURS__BY_DEFAULT=false`.
- Agents' runs (format 0.8, onetrace 0.12): on a run's page, each step whose record carries `agent_run`, under the executor or the agent run that started it, with onetrace-verify 0.12's row for it and its `step ids are unique` row; a run checked by an earlier verifier says it has no row.

### Changed

- A setting that is a path, a name or null (`trust_file`, `recipients_file`, `tsa_cert`, `compare_cache`, `compare_client_header`, `folder_team`, `audit.head_location`) takes an `ONETRACE_CONSOLE_` variable's value as written: `ONETRACE_CONSOLE_TRUST_FILE=/data/trust.json`. Before, these were read as JSON alone and a bare path was refused at start. A quoted JSON string and `null` are still read as before.
- The Azure templates (Terraform and Bicep) trust Container Apps' ingress alone as the console's TLS proxy, from a new input (`tls_proxy_trusted`, `tlsProxyTrusted`) whose default is the range the ingress was observed reaching the app from, `100.100.0.0/17`; they no longer trust the environment's subnet. A workload in that subnet is a client: trusted by its address, it could write a forged `X-Forwarded-For` and be counted by the sign-in limit, and named in the request log, as an address of its choosing. It is now counted and logged by its own address.
- Neighbours by input's embedder (onnxruntime, tokenizers, numpy) is in the [neighbours] extra again, so the console installs on every platform; the install line includes the extra.

### Fixed

- On Windows, a regression in 1.2.0: every key write was refused ("the file system makes it 0666, readable by other users"), because Windows reports a file's mode as 0666 or 0444 whatever its access list says; `init-store` exited 1, no device key was made, and signed decisions were refused. On Windows a key's privacy is no longer judged by its mode: the key is written, and the console says once, at start, that its privacy rests on the permissions of the folder the store is in. Elsewhere nothing changes: a key file others could read is refused, on an SMB share too.
- Neighbours by input turns itself on only on a single-user console on this machine: one listening on a loopback address with sign-in off and no trusted proxy. A console with sign-in on, or behind a trusted proxy, never fetches the model or embeds by itself, whatever its listen address.
- `export-static` never starts neighbours by input's model fetch.
- While the console's own fetch of the default model runs, the setup page offers Turn off, and an Off then wins: when the fetch ends, nothing turns neighbours on.
- Explain's install hint names the range the console depends on, `onetrace-explain[keyring]>=0.3.4,<0.4`.
- The neighbours docs say that huggingface.co may redirect a model file to its own file host, so a firewall allows both, and that each read, not the whole download, has a 120-second limit.
- Check again's "Now:" line says the run's state as its chip does: a partly checked run reads "Partly checked" there, never "Records agree".
- With an index, the Runs page's "Records agree" chip and its `agree:` search read each run's state from its record, so a run checked again is shown and found by its new state.
- A run with no reading of its own check kept reads its manifest's and receipts' format labels before "Records agree": one labelled newer than the check reads is partly checked.
- A run checked again when the console starts, because its trust file, time-stamp authority or recipients file changed, keeps the check it held among its earlier checks, as Check again does.
- Two presses of Check again at once each keep the check they replaced: the run's earlier checks are read and written under its lock, across replicas too.
- The Helm chart replaces a folder store's single console with `strategy: Recreate`, so two consoles never hold one store root during an upgrade.
- A growth workflow's lock not had in time is answered 503 `store_unavailable`, its reason naming the workflow's lock; `admin growth decide` says the same reason.
- `admin growth decide … yes --note` is refused: a note goes only with no, as the reason a request is declined.
- Registering a growth workflow writes its token before its inputs, so a registration cut between the two leaves no workflow without a token; registering again issues one.
- A growth request's record is named by its id as lower-case hex, so two ids differing only in case, or one holding a colon, are kept apart on Windows and macOS. A 1.2 store's records are still read.
- `admin growth approvers add` for a sign-in no one has used yet says so, so a mistyped name shows; the role is granted as before.
- The Azure guide's Azure Files commands signed in with Entra ID carry `--enable-file-backup-request-intent`, and the guide names the role they need (Storage File Data Privileged Contributor).
- Every connection string the Azure deploy gives, in the Terraform's and the Bicep's input descriptions, the guide and the Deploy to Azure button, carries `sslrootcert=system`: without it libpq looks for `~/.postgresql/root.crt` and refuses.
- The Azure guide says how to rotate the storage accounts' key: the shares are mounted with key1, so a rotation renews key1 and applies the deployment again.
- The intake note (`docs/intake.md`) cites code by ranges, each a whole statement, and a test holds each range to one. Three of its citations, for `token create`, the token printed once and `token revoke`, had pointed at the wrong lines since 1.2.0; they are corrected.
- On Windows, a store on a share that refuses chmod no longer stops a key file being written: Windows' chmod only clears the read-only flag, and the console now passes over its refusal, as it never judges a Windows key file by its mode.
- The false digest_mismatch for onedoor decision rows with non-ASCII text (a known issue in 1.1 and 1.2) is gone: the console bundles onetrace-verify 0.12, which encodes such a row as onedoor's export does, so such a row is checked and a run with one reads as its check says, no longer "Partly checked" for that reason alone. A check made by 0.11 and kept in the store still reads as before.
- The decision row's "Not checked: a known limit of onetrace-verify 0.11" is shown only for a check a verifier below 0.12 made, as the check names its verifier (or one stored before checks named it); a check onetrace-verify 0.12 made is read as the verifier wrote it.

### Security

- With SCIM enabled, a change SCIM made within one tick of the file system's clock (about 15 ms on Windows) of a console's last read of SCIM's records could go unseen: a member removed from a group kept that group's team, and a deactivated User could still sign in, until SCIM's next change or a restart of the console. Fixed: every SCIM change now ends by writing a new token the console reads first, so the next request sees it. Affected since 0.9.0.

### Corrections to 1.2.0's notes

- Run 1d's "no secret in Terraform's state" meant no console secret there: the state holds the store's storage account keys (the Azure Files key), as the Azure guide says under "The state". Keep the state where only those who deploy can read it.

### Known issues in 1.2.0

- a growth request can be answered only from the command line, `onetrace-console admin growth decide --as`, with `growth.cli_decide` on; where it is off, the refusal's "answer on the console's page" names a page 1.2.0 doesn't have. 1.3 adds the page, screen B.
- on Windows, `onetrace-console init-store` exits 1 and no key is ever written ("the file system makes it 0666, readable by other users"), so a console with sign-in can't start there and signed decisions are refused.
- a console listening on a loopback address with sign-in on, or behind a trusted proxy, turns neighbours by input on by itself at its first start and fetches the default model. Set `ONETRACE_NEIGHBOURS_BY_DEFAULT=0`, or turn it off at `/neighbours/setup`.
- `export-static` can start neighbours by input's model fetch where `ONETRACE_NEIGHBOURS_BY_DEFAULT` isn't 0.
- while the console fetches the default model, the setup page offers no Turn off, and a Turn off sent then is overwritten when the fetch ends. Turn it off again once the fetch has ended.
- a partly checked run checked again reads "Now: Records agree" in its checks section; its chip says "Partly checked", and the chip is right.
- with an index, a run checked again keeps its earlier "Records agree" state on the Runs page and in `agree:` searches until the index is built again (`onetrace-console index rebuild`).
- two presses of Check again on one run at the same moment can keep only one of the checks they replaced.
- the Helm chart upgrades a folder store's single console by a rolling update, so for a moment two consoles hold the store root; scale to 0 before an upgrade.
- a growth workflow's lock not had in time is answered 500, and `admin growth decide` names the audit log's lock instead of the workflow's.
- `admin growth decide … yes --note` approves and drops the note without saying so; a note goes only with a decline.
- `pip install onetrace-console==1.2.0` fails on some platforms. On Intel macOS, on Alpine and other musl Linux, and on Linux older than glibc 2.28 (Amazon Linux 2, RHEL/CentOS 7), its neighbours dependency onnxruntime 1.31.0 ships no build, so the install stops. Use 1.1.0 there until 1.3. Fixed in 1.3.
- 1.2.0's sdist and public repository include a test, test_pg_code_guard.py, that can't be collected there, because the private tool it reads isn't shipped; pytest stops at collection. The installed console is not affected. Fixed in 1.3.

### Known issues in 1.3.0

- **Known issue in 1.3.0:** runs recorded through Agent Framework read "couldn't check" under onetrace 0.12: the verifier has no documented bases for agent-framework-core's effect labels, so it doesn't check them (`effect_label as the producer documents it`, not run), and the effect labels are part of what the run claims. LangGraph runs are not affected.
- An explanation's text is written by the model you chose, and can name any input file it was given, including one no
  receipt lists; the comparison page and the AI reading card show a claim's text as written. Fixed in 1.4.
- The Hermes example's recording was made with onetrace 0.10.0, and its plugin file shows the plugin as onetrace 0.12.0
  installs it.

## [1.2.0] - 2026-12-14

### Console 1.2 at a glance

These are the release notes for console 1.2; every change is set out under Added, Changed and Fixed below.

- **What 1.2 adds.** Growth approvals: an admin registers a governed workflow, the console keeps its record's checked
  copy and answers its anchor over the growth API, a person approves or declines a growth request, and the
  approver role is given and listed with who granted it, when and from where. "Partly checked", a state of its own
  for a record this console's verifier can't check whole, in place of "Records agree". Replicas: several console
  instances on one PostgreSQL database. Explain installed with the console, and neighbours by input on by default
  on this machine. Check again, the verifier named on each stored check, "Not observed" as its own chip, and one
  console per store folder.
- **Upgrading: the index.** After upgrading, run `onetrace-console index rebuild` once. Until then, with a PostgreSQL
  index, format 0.8 runs may show the state an earlier check gave them. Runs already stored are read again once at
  start, from their kept bytes, with no new check.
- **Upgrading: the approvals extra and its wheel.** Growth approvals need the `approvals` extra, oneloop-verify 0.2.2
  (Apache-2.0), which isn't on PyPI: its wheel ships among this release's assets, beside
  `requirements-approvals.lock`, which pins it by its sha256. Without it, governed workflows stay shrink-only, the
  growth API answers 503 `approvals_not_installed`, and the console says so at start.
- **onetrace 0.11.** The console takes onetrace and onetrace-verify 0.11 (`>=0.11,<0.12`). A run that onetrace 0.12
  wrote reads "Partly checked" here, naming the parts this console's verifier doesn't check.
- **The deploy templates, and what has been tested.**
  - **Azure, Terraform:** checked by CI (`terraform validate`) and applied to an Azure account in test runs, each
    torn down after.
    - **Run 1** found that an Azure Files share refuses `chmod`, that Key Vault secrets are read when a revision
      starts, and that an unreadable connection string printed its text: all fixed in 1.2.
    - **Run 1b**, with 1.2's templates: the images matched their expected fingerprints; it made 21 of its 22
      resources and stopped at the database, whose size the region refused to the subscription (`SkuNotAvailable`).
    - **Run 1c:** the images matched; it made all 22; the role job and init-store succeeded (run 1's init-store
      failure is fixed), the index was built, sign-in worked, and its checks passed, but only after three changes
      made by hand, each now in 1.2: the audit heads' location given as the console reads it, the database's TLS
      roots named in the image, and the ingress's address range among the trusted proxies.
    - **Run 1d**, in Central US, with no change by hand, on the build with run 1c's fixes: both images matched the
      fingerprints of two separate builds (the role image once built from no cache, the gap 1.2's role image
      fix closes); 22 resources made; the role job and init-store succeeded, the index was built and the first
      account made; `/healthz` and `/readyz` answered 200 and the growth API 404 in JSON; no error in the logs and
      no secret in Terraform's state; sign-in worked, and Explain said it isn't set up.
    - **Run 1d, part 2:** the release candidate's code (the pseudonyms in the shared database, and the guard on
      decided runs) on run 1d's infrastructure, its images matching their fingerprints. The app restarted on the
      new image and made the pseudonyms' tables at start; `/healthz` and `/readyz` answered 200 and the growth API
      404 in JSON; a fresh sign-in recorded its pseudonym (`POST /signin` 303). It was deployed by updating the
      container app, as Terraform also planned a change to the database it hadn't made; with 1.2's fix to the
      database server, `terraform plan` against that deployment showed no changes. The resource group was then
      deleted.
    - **The released build against the tested one:** the release differs from the build run 1d part 2 deployed in
      no line of the console's code, its locks or its image recipe, by a line-by-line check of every change between
      the two: the console image's inputs differ by the version alone (its wheel's version metadata), the role
      image's by its Dockerfile's declared build time, and the database server's template by the fix whose plan
      showed no changes.
  - **Azure, Bicep:** checked by CI (`bicep build`) only. No test run has deployed it.
  - The Azure guide gives a reproducible image build, Explain's key from Key Vault, and two ways to turn on
    neighbours by input.
  - **AWS** (Terraform): checked by CI (`terraform validate`) only. It has never been applied to an AWS account.
  - **Kubernetes** (Helm): checked by CI (`helm lint`, `helm template`) and installed live on a kind cluster in CI,
    step by step as its guide gives it: the chart, the init-store Job, the console's health, and a run delivered,
    checked and fetched. It has not been installed on a managed cluster (AKS, EKS, GKE).
- **The `[azure]` extra is supported on Linux only.**
- **Known limit: a client that writes more than 1 MiB of body before reading the answer** may see the connection reset
  instead of the refusal; read as you send, or use `Expect: 100-continue`.
- **Known issue, still present in 1.2 (a correction to the 1.1 notes, which said it is fixed in 1.2): the false
  digest_mismatch for onedoor decision rows with non-ASCII text.** It lives in onetrace-verify 0.11, which this
  console bundles: it re-encodes such a row otherwise than onedoor's export does. onetrace-verify 0.12, released with
  onetrace 0.12, fixes it, and a console that bundles it (1.3) checks such rows. Until then 1.2 reads such a row as not
  checked and the run as "Partly checked", never "Records agree"; the decision itself and the console's own Decisions
  panels are not affected.
- **The release files' bytes.** The sdist's and the wheel's contents are identical on every system; their compressed
  bytes are identical only where the same zlib compresses them. Release builds are made in one pinned build
  environment, its Python and `zlib.ZLIB_RUNTIME_VERSION` recorded beside the release hashes. This corrects two released
  notes, which stay as they were: 0.3.1's "Two builds of one commit give the same sdist, byte for byte" and 0.7.0's
  "The same release files on Windows as on Linux" hold for the files' contents, and for their compressed bytes only
  with the same zlib.
- **The 1.1 known issues.** Fixed in 1.2, each under Fixed with the test that holds it: signing in with local accounts
  in Chromium browsers, the static export and the trust file, the static export's refused stores, deciding with local
  accounts, changes made during an index rebuild, and the Authorization page of a run not yet checked. The demo's folder
  on Windows: its limit stays, and the demo now says so before it starts.
- **Nothing sealed changes.** A page sealed before keeps its seal and is never drawn again.

#### Added

- **The Azure database's size and its admin group's name are inputs:** `postgres_sku` (`B_Standard_B1ms` by default;
  Bicep: `postgresSku` and `postgresSkuTier`) and `postgres_entra_admin_name`, the group's display name, which is
  the PostgreSQL role its members sign in as (`onetrace-console-admins` by default).
- **Explain installed with the console.** onetrace-explain, with its keyring extra, is a dependency. The key form shows
  only on a console listening on 127.0.0.1 or localhost; a console others reach takes its key from its operator. A
  press shows its progress as it goes, can be cancelled, and says which kind of error ended it.
- **Neighbours by input, on by default on this machine.** Its embedder is installed with the console. On a console
  listening on 127.0.0.1 the pinned model is fetched once from huggingface.co, each file checked by its sha256, and
  kept inputs are embedded on this machine and sent nowhere. A console others reach never fetches or embeds by itself.
- **Check again.** A run can be checked again by the verifier installed now; every earlier check is kept and listed,
  and the chips follow the newest. Where sign-in is on, the press is the admin role's.
- **Each stored check names the verifier that made it**, and its version.
- **"Not observed"**, its own chip, where the record says its recorder could not see a value.
- **What changed?** names one run, one reason and another way to choose; it never suggests a run whose records don't
  agree, and says so where none qualifies.
- **One console per store folder.** A second console started on the same store folder is refused.
- **Growth approvals: the governed workflow's copy.** An admin registers a governed workflow with
  `onetrace-console admin growth add`; its record's copy is checked and its anchor answered over the growth API
  (`/v1/growth/<workflow>/anchor` and `/events`). This needs the `approvals` extra, oneloop-verify 0.2.2
  (Apache-2.0): **without it, governed workflows stay shrink-only**, the API answers 503 `approvals_not_installed`,
  and the console says so at start. **oneloop-verify isn't on PyPI**: its wheel ships among this release's assets,
  beside `requirements-approvals.lock`, which pins it by its sha256. Install it after the console with
  `pip install --require-hashes --no-index --find-links <release assets folder> -r <release assets folder>/requirements-approvals.lock`.
- **The access log's check reads it line by line**, and names a line it can't read.
- **Microsoft Agent Framework:** an example workflow and its three recorded runs, used by the tests. Each reads
  "Couldn't check", as onetrace-verify 0.11 documents no effect labels for the framework.

#### Changed

- **A run with a receipt labelled format 0.8 reads "Partly checked"**, with one sentence saying the record has parts this
  console can't check, where it read "Records agree". After upgrading, run `onetrace-console index rebuild` once; until
  then, format 0.8 runs may show an earlier check result in the PostgreSQL index.

#### Fixed

- Planning an applied Azure deployment again with the same inputs shows no change: the database server names its
  tenant, and its availability zone is left to Azure.
- The role job's image builds the same from the same commit on any host: its Dockerfile takes the commit's time, and
  the guide builds each image from no cache.
- The Azure templates (Terraform and Bicep) give the audit heads' location as a quoted JSON string, as the console
  reads a setting with no default; the bare path they gave was refused at start.
- The service image names the system's CA bundle (`SSL_CERT_FILE`): psycopg-binary's own libpq and OpenSSL found no
  system roots, and the first connection with `sslrootcert=system` was refused. A check of the built image asks for
  it.
- The Azure templates trust Container Apps' ingress as a proxy: `tls_proxy.trusted` holds the environment's subnet
  and 100.100.0.0/17, the reserved range the ingress was observed connecting from.
- Signing in with the console's own accounts in Edge and other Chromium browsers.
- A forwarded address that carries a port is read whole.
- A request the console refuses reaches a client that is still sending its body (tested on Linux).
- An answer the console makes without reading the body (a refusal, a 404, a 501) reaches a client that sends its whole
  body before it reads, as one on Windows does: after the answer the console takes and drops up to 1 MiB of the body, for
  up to 2 s, then closes (tested on Linux).
- Decide offers a viewer only what they can press.
- A static export shows each run's checks as stored, without checking it again, and takes a store that holds moved
  runs, chosen tokenizers or expectations declared after a run.
- The demo says, before it starts, when its folder's path would be too long for Windows.
- A run indexed while the index is rebuilt is kept.
- The Authorization page of a run that was not checked says so.
- A run decided with `onetrace decide` and then sent reads as its check says; a decided run downloaded from one console
  is taken by another. To record a decision for a run that has already been sent, decide it on the console's Decide
  page: a run decided with `onetrace decide` after it was sent is not taken again, as a held run never changes.

#### Known limits

- On Azure, the data and audit-heads storage accounts keep shared-key access, as Container Apps mounts Azure Files
  with an account key: both keys are in Terraform's state. Keep the state readable by those who deploy alone.
- On Helm, a setting with no default given under `settings` is read as JSON: give it as a quoted JSON string
  (the Helm guide says how).
- A client that writes more than 1 MiB of body before reading the answer may see the connection reset instead of
  the refusal; read as you send, or use `Expect: 100-continue`.

### The look first given as 1.1.1

1.1.1 was never tagged or uploaded; 1.2.0 is the first public release of this work.

- **Presentation only.** 1.1.1 changes how the console's pages are laid out and fixes no defect. No number, verdict,
  chip state, check, stored file, format or write changes, and no page says anything it did not say in 1.1.0, except
  that the evidence table's line now says "Each line is a separate question" and the menu's groups have names.
- **What changes.** The menu in three groups: Investigate, Oversight and Reference. Every page of a run opens with one
  header: the breadcrumb, the run's four steps, each in two lines, then its title, and when it was sealed said once. A
  run's link opens the comparison it is the candidate of, or its record page. The Overview leads with the runs that need
  attention, its other sections folded under it. A run's record page reads in two screens: what its check says beside
  what the evidence establishes, then its graph and steps, then what the recorder could not see, then what can be done
  with it; Proof the same where the record does not hold up. A step's page shows one part at a time. Runs lists keep to
  seven columns, the rest of each run under More, fifty runs a page: a list's own address is its first page. All counts
  stands in cards, choosing run B is a page named Compare with, and the plainer pages stand in cards, with long blocks
  folded under a line saying what they hold.
- **Sealed pages stay as they were.** A run's sealed pages (What changed, Proof and the answer) are written once, when
  the run arrives, and never again. A run stored before the upgrade keeps them as 1.1.0 or earlier drew them, and its
  other pages take the new layout. The same holds for the first step of a run's trail: a run compared after it
  arrived says "1 comparison" on its other pages, while its sealed pages keep "The run step by step". Both links lead
  where they say.
- **Signing in with the console's own accounts in Edge and other Chromium browsers** failed in 1.1.1, as in 1.1.0;
  it is fixed in 1.2 (under Fixed).

#### Changed

- **The look of every page**, as set out above. The addresses of 1.1.0 all still answer.

## [1.1.0] - 2026-12-09

### Console 1.1 at a glance

These are the release notes for console 1.1; every change is set out under Added, Changed and Fixed below. Its
version and date are in the heading above.

- **What 1.1 adds.** A run's fourth step, Decide, which makes a signed decision record with onetrace's own writer; the
  Signed panel a decided run's page opens with; Flag for follow-up, a signed note of the console's own kept apart from
  the run's decisions; and Follow-ups, the sidebar item and its page. Beside them: the chip glossary, a run's receipt
  chain and its tracing and timing pages, a request's call tree, a long comparison's map, and the baseline chooser.
- **Upgrading: the device key.** `onetrace-console init-store <store>` writes the store's device key, once. The
  console no longer makes one at start, and with sign-in on it refuses to start on a store without one, saying "run
  onetrace-console init-store first". Run init-store once on each store before its first start under 1.1. A store
  that already holds a key starts as before. The whole note is under Changed.
- **onetrace 0.11.** The console takes onetrace and onetrace-verify 0.11 (`>=0.11,<0.12`), and runs made with
  onetrace 0.11 are in format 0.7. A decision record is onetrace 0.11's `onetrace-decision/0.1`.
- **Windows: three known issues fixed.** A record shown as unreadable while another process replaced it; the
  repository's tests that failed on Windows at 1.0.0, on Linux-only assumptions; and `requirements.lock` holding no
  cffi hash for Python 3.14. Each is under Fixed, with the test that holds it.
- **The `[azure]` extra is supported on Linux only in 1.1.**
- **Known issue in 1.1: fixed in console 1.2.** With a onedoor decision export kept beside a run, records or
  references holding non-ASCII text, such as "€/day cap", report a false digest_mismatch in the verifier's check of
  decision references against the export: the verifier re-encodes the row with its non-ASCII characters unescaped,
  while onedoor's export escapes them. The record is intact; the comparison is wrong. The decision itself and the
  console's own Decisions panels are not affected.
- **Known issue in 1.1: the static export and the trust file.** A static export shows signed runs as 'Signed, key not
  trusted' even where the console trusts the key: the export doesn't read the trust file. It never shows more trust
  than is real. Fixed in 1.2.
- **Known issue in 1.1: the demo's folder on Windows.** On Windows with long paths off, start the demo from a folder
  whose path is at most 100 characters long. The demo writes files with long names below that folder, and Windows
  refuses a path over 259 characters.
- **Known issue in 1.1: deciding with local accounts.** Local accounts, the default way to sign in, are viewers and
  can't decide: the Decide page shows them its choices but refuses the press. To decide in 1.1, use a local console
  without sign-in, or sign-in through Microsoft Entra ID with the admin role. Flagging a run for follow-up works with
  local accounts. Fixed in 1.2: the page no longer offers the choices to someone who can't decide.
- **Known issue in 1.1: changes made during an index rebuild.** With a PostgreSQL index, some changes made while
  `onetrace-console index rebuild` runs can be missing from the Runs page, Jump to and search afterwards: a
  comparison, a run moved to another team, and a run that arrives while the index is built for the first time. The
  store keeps all of them. Running the rebuild again lists them, and `onetrace-console index check` names what is
  missing. Fixed in 1.2.
- **Known issue in 1.1: the static export refuses some stores.** After a run is moved to another team, a tokenizer is
  picked, or a run is checked against an expectations file, `onetrace-console export-static` exports nothing from that
  store. It says "the store holds what this export does not know how to filter" and names the folders. To export in
  1.1, stop the console, copy its whole store root, delete the named folders from `store` in the copy, and run the
  export with `ONETRACE_CONSOLE_STORE_ROOT` set to the copy. That export leaves out what those folders held, such as
  the expectations check's results. The copy also holds the console's keys and accounts: delete the copy
  afterwards. Fixed in 1.2.
- **Known issue in 1.1: the Authorization page of a run not yet checked.** If a run's check didn't finish when the run
  arrived, its own page says "This run has not been checked", but its Authorization page says "No authorization
  records for this run", even for a run with gated steps. Don't read that as an answer: the record hasn't been
  checked. Send the run to the console again. It is then checked, and the page lists its gated steps. Fixed in 1.2.
- **Nothing sealed changes.** A page sealed before keeps its seal and is never drawn again.

### Added

- **Step 4 · Decide: a run's fourth step, and the signed decision it makes.** Every page of a run carries a fourth
  step in its trail, Decide, leading to the run's Decide page (`runs/<key>/decide`). It asks what should happen with
  the run, names the baseline a decision would be made against, and offers: flag it for follow-up (its own page,
  below); close it out (stopped by policy, where a step was refused); mark it as benchmark (not offered for a run whose
  step was refused); ask for a reading first; and run it again up to this step, drawn as planned and doing nothing.
  Close out and benchmark each make onetrace's own decision record, `onetrace-decision/0.1`, with onetrace's own
  writer: the run accepted, its reason naming the choice and the baseline. It is signed with the key the Settings
  page's new Signing key card shows: a key the operator places in the store's folder as `decision-key.pem` (an
  unencrypted Ed25519 key, PEM), or, on the demo's own build, the public demo key. A console with neither refuses to
  decide, says so, and writes nothing. The record is kept in the store beside the run, apart from the run's received
  record, never in it; it is read back with onetrace-verify's own reader before the press is reported done, and a
  record changed after signing reads as not sound. A later decision is appended; nothing is edited. A fetched run
  carries its decisions as `decisions/<n>.json`, so `onetrace-verify --deciders` naming the console's key reads the
  decision in force, and `--require-accepted` holds. Deciding is held by the role that marks noise fields, and each
  decision is an audit-log entry. A public console draws the page read-only and takes no press.
- **The Settings page's Signing key card.** It says which key signs this console's decisions: "Demo key" on the
  demo's own build (the key is public, so it shows a decision is unchanged, not who made it), "Your key" with a key in
  the store's folder, with that key's id, or "No key", saying where a key goes. The page never takes a key; it is a
  file the operator places.
- **Signed: the panel a decided run's page opens with.** Under the trail, a run that has a decision record shows the
  Signed panel: the last record's verdict and subject, who decided, the key and its chip (Demo key), when, the reason,
  the rule that a later decision is appended and nothing is edited, and a link to the next run that needs attention,
  in the Overview's attention order. The records are those the run was received with and those this console made with
  Decide, each read back and checked with onetrace-verify's own reader, the key the Settings card shows being the one
  key that may decide. A sound record by a key not trusted here says so and is not in force; a record that does not
  hold is drawn as contradicting its record, naming the row that failed. The trail's step 4 reads "A signed decision";
  on a page that isn't sealed it first says the decision in force ("Accepted · signed · demo key") or that none is,
  linking to the panel, then, on every page, the way to the run's Decide page.
- **Flag for follow-up: a run's page for flagging it, signed, kept apart from its decisions.** A run has a page,
  `runs/<key>/follow-up`, where a person flags it: a title and the finding, both prefilled from what the run's page
  says (the run it is compared with, the comparison's headline, where the first difference that matters is with the
  noise fields set aside, the record's state), and a priority of the person's own (Low, Medium or High; Medium to
  start). The page lists the run's flags, open or closed, each with who made it, when and which key signed it; an open
  one can be closed with a note, which adds an entry and edits nothing. A flag is this console's own record, not a
  decision about the run: onetrace's decision record has the verdicts accepted, rejected and reversed and nothing
  else, and onetrace-verify reads every file in a run's decisions as one. So a flag is kept in the console's store,
  `follow-ups/<run key>.json`, never in the run's record: it does not travel with the run, onetrace-verify does not
  read it, and it never changes what onetrace-verify reads or the decision in force. The page says so under the form.
  Each entry is signed when made with the key the Settings card shows and names the entry before it; read back, an
  edited or unsigned entry is drawn as not reading sound and is not counted open, and a closing that doesn't read sound
  closes nothing. With no key on the card, no flag is made. Who flagged is the name the console has for the request,
  never typed in the form; with sign-in off, the page says so. Flagging is held by those who can compare runs, scoped
  by the run's team, and each press is an audit-log entry. A public console draws the flags and takes no press.
- **Follow-ups: the sidebar item, its count and the list of open flags.** The sidebar holds Follow-ups between
  Incidents and Authorization, with a flag icon and the count of open flags in a dark round badge, 0 when none. As
  with the Incidents count, it is drawn only where a store is read, so a sealed page shows the item and no count. The
  page, `followups.html`, is drawn as asked, so a flag made a moment ago is listed: one row per open flag, newest
  first, with its title (linking the run's Flag for follow-up page), the run, the priority, the baseline, who flagged
  it, when, and a link to the run. With none open it says no run is flagged and where a flag is made. A note keeps
  incidents apart: the rules raise them, and they have no open or closed state. The page is a viewer's route, scoped by
  run, and an export writes it, so the sidebar's link resolves in a file.
- **`onetrace-console init-store <store>` writes the store's device key, once, before the console first starts.**
  Run it once per store, as a one-off job with the same image. It refuses a store that already holds a key (exit 1,
  naming the store) and keeps that key, so a key in use is never replaced. Two runs started together against one
  store: one writes the key, the other is refused.
- **The deployment templates move to 1.2.** 1.0.1's notes said that templates and guides for Azure, AWS and Kubernetes
  come with 1.1. They are not published in 1.1; they are planned for 1.2.
- **The chip glossary.** One table holds the thirteen chips, each with its word, its icon, one of six colours and what
  it means; the six colours are tokens of their own, light and dark, each pair reading at 4.5:1 or more. The Chip
  glossary, a sidebar item after Settings, draws "What each chip means" from that table.
- **A run's receipt chain** has a page of its own, linked from its receipt page: each receipt in the record's order
  with its digest as the manifest gives it, the receipt it names as the one before it, and the verifier's rows for it as
  written.
- **A run's tracing and timing page.** A run's steps on one time line from the run's first start: each step's offset
  and how long it took, from its receipt's own times and nothing else, each linked to its step page, with the app's
  spans under it. A step with no times, or one whose end is before its start, says so and draws no bar. The
  comparison page's section on the app's spans now states its rule for time: a time differs where one side took at
  least 2 times as long as the other.
- **A request drawn as a call tree on its origin page.** The request's first run at the root and, under each step
  that called another service, the run it called, nested where it was called and linked to its page. Each link's
  check is quoted from both sides as onetrace-verify wrote it, its NOT-RUN rows too. The gaps the record shows are
  drawn as gaps, and the request's runs that no call reaches are named apart.
- **A long comparison's map, and the side-by-side text diff.** A comparison of more than 20 steps has a map above its
  step cards, one mark per step, each opening its row. A text diff draws Side by side in two columns from 1024 px, and
  Inline below it, until the reader picks a view.
- **The baseline chooser.** A run's unsealed page offers runs to compare it with, in a fixed order that is not a
  ranking: the pipeline's benchmark; runs with the same recorded inputs at the first step; runs with near inputs,
  where neighbours by input are on; then the nearest earlier runs of the pipeline. Each is offered once, with the
  reason it is offered, from the record. A run whose records don't agree is never offered, and the page says how many
  were left out.
- **The AI reading on a run's page.** Where the comparison a run's page names has an explanation the console shows,
  the page's AI reading card shows it: its model, its claims, and a foot saying it is never used in the finding or in
  a decision, with the kinds of item it read. It is the comparison page's explanation, not a second one; a static
  export shows none, and drawing the page starts no process.
- **A step's page opens with its parts as tabs and its facts as a table.** Above the title, the run and the step's
  place; the parts as tabs (Inputs and outputs, Store data, Spans, In other runs), each only where the page holds it;
  and a first table of the step's facts: its instrument, its configuration's fingerprint, its kind and agent as the
  receipt records them, and how it stands against the run it is compared with.
- **The demo's invoice agent has example app spans** on its step pages, labelled as example data, as two other demo
  pipelines already had.
- **Each pipeline's memory is linked from its card on the Overview**, as "Memory across runs", wherever the pipeline
  has a Memory tab.
- **A run's receipt page names any file name Windows cannot hold**, on any host. A stored record's paths read on
  Windows are refused as ingest would refuse them.

### Changed

- **The console no longer writes the device key at start; a store with no key is refused, naming `init-store`.**
  Two replicas starting together each made a key, and the last to write it won. With sign-in on, a store with none is
  now refused, and the refusal's first line says the fix: "run onetrace-console init-store first". Upgrading: a store
  that has never held a device key needs `onetrace-console init-store <store>` once before its first start under 1.1.
  A store that holds one starts as before. A console with sign-in off (the demo, the read-only demo, a local console)
  reads no key and is unchanged. Every documented start on a fresh store, in the operator guide and in each runbook,
  now runs init-store first, including a console started again after its volume was reset.
- **The console depends on onetrace and onetrace-verify 0.11.** It took `onetrace==0.10.0` and
  `onetrace-verify[crypto]==0.10.0`; it now takes `>=0.11,<0.12` of each, and `requirements.lock` holds 0.11.0 of
  each by PyPI's sha256. onetrace 0.11 records format 0.7 (`stage-receipt/0.7`): such a run is taken in, stored as 0.7
  and read as 0.6, as onetrace's rule for a later minor says. onetrace-explain 0.3.4 is the one that installs beside
  it (0.3.3 asks for onetrace below 0.11). The demo's LangGraph extra takes onetrace-auto 0.11.0.
- **Every chip is drawn from the glossary's table.** A chip says its row's word and takes its row's colour and icon;
  what qualifies it (a count, the step, the run it is against) stands beside it in plain text, never in it: Changed vs
  baseline is Differs with "vs baseline" beside it, Same in both is Same with "in both" beside it. The verifier's rows
  say Pass, Fail and Not run. A run the check has not reached reads Not recorded, in grey. A step that stopped the run
  reads Stopped by policy only where its receipt cites a decision or its reason is the approved plan's check; any
  other refusal reads Couldn't check, with the step and the reason beside it.
- **The trail gives each step its short line:** "Where runs first differ", "What the call recorded", "What it can
  prove", and "A signed decision", each over the step's own line from the record.
- **The finding card leads with the two recorded values,** in large type, the record's sentence under them.
- **A record that does not hold up is trimmed to its red card:** the seal line once, one paragraph, and the incident
  and "What changed?" folded under the run's full record.
- **A comparison's main page leads as the Compare runs screen does:** a crumb back, "Compare runs", the two runs as
  boxes A and B with Swap runs between them.
- **Noise set aside on a pipeline's pages.** Where a pipeline marks noise fields, its first-differences card, its runs'
  lines, its Drift page and First to leave each lead with the answer with the noise set aside, onetrace's own verdict
  kept under it and named. A pipeline that marks no noise reads as before.
- **First to leave counts from the run the reference was made from;** a run recorded before it is listed apart.
- **Memory hops follow the lineage's edges,** and the panels under the graph list every run that wrote an equal value
  earlier or read one later, at every hop setting.
- **The Overview says what each count counts** where the same words stood beside different numbers.
- **A page names a run's comparison from the record,** not from when the comparison was made, so two builds of one
  store name the same run.
- **The public demo's guide blocks come after the Overview's own sections.**
- **The demo's Hermes Agent line says which Hermes Agent it was recorded on,** and that onetrace 0.11 needs Hermes
  Agent 0.22.5 or later to record.
- **The settings page's tone table is removed,** unused since chips come from the glossary's table.

### Fixed

- **A run that only read a value first written by a run that didn't hold up no longer wears that run's mark** on the
  memory pages (1.0.1's known issue). It has an inherited flag of its own, "Inherited flag", on its writes at or after
  the step where it read the flagged value; only a run whose own record fails wears "didn't hold up".
- **A console started in a shell that also ran onetrace starts.** The SDK's own client variables, such as
  `ONETRACE_CONSOLE_TOKEN`, are left to it: never read, never refused, and named at start, never by value.
- **A pipeline's Noise fields page shows its Memory tab,** as its other pages do.
- **The public demo ends on SIGTERM at any point** and leaves no temporary folder.
- **PostgreSQL index: a run joining a pipeline no longer leaves the other runs' drift shown as current.** A pipeline's
  drift is made from all its runs, so an arriving run changes it. With that pipeline chosen, the Runs page went on
  drawing the earlier drift of the runs already there until the next index rebuild. Their rows now read "Not current
  in the index" until that rebuild, and `index check` names them. A run that arrives during a rebuild no longer leaves
  such rows in the new index.
- **Memory: runs with one recorded time are no longer linked by it.** A write and a read in two runs can carry the same
  time, most often on Windows, whose clock moves about every 16 ms. The Memory tab took the write as the earlier one.
  It now links neither run to the other, as nothing recorded says which came first.
- **A static export's banner is true of any runs.** `export-static` headed every page "Demo: two runs of a sample
  pipeline, signed and anchored with test keys", whichever runs it exported. It now says the pages are a static copy,
  and that nothing on them changes any run or record.
- **Windows: a record is no longer shown as unreadable while another process replaces it.** Opening a file another
  process is replacing fails with access denied for a moment on Windows, and a read named a good record unreadable. A
  read now tries again within the same bound as a sharing violation; a record still denied at the bound is
  unreadable, never busy. A record another process holds is waited for once per reading, not once per read. On a
  Windows host, `tests/test_storage_windows.py::test_the_short_probe_finds_no_torn_read_and_no_error_but_busy` runs
  the folder race probe and holds that no read is torn and no error but busy is seen. On any host, with Windows'
  path taken: `tests/test_storage_windows.py::test_a_name_another_process_holds_is_tried_again_and_clears` (its
  access-denied cases),
  `tests/test_storage_windows.py::test_a_read_still_denied_past_the_bound_is_unreadable_never_busy`,
  `tests/test_unreadable_record_rows.py::test_a_record_denied_access_is_the_same_named_row_on_both_hosts` and
  `tests/test_busy_once.py::test_within_one_reading_a_busy_record_waits_the_bound_once`.
- **Windows: a write to a file that is being read heavily gets through.** Windows refuses to replace a file while
  another process reads it. The store tries again for 2 seconds, but it waited up to 50 ms between tries, so steady
  readers could meet every one, and the write then failed with "Access is denied". It now tries every 2 ms. After 2
  seconds it still raises Windows' own error, since a folder's permissions can give the same one.
- **Windows: the repository's tests that failed on Windows at 1.0.0 now pass there.** They assumed a Linux host. The
  Windows names test now reaches the laying out of a stored run on any host, giving the store each name through its
  own writer rather than through ingest, which refuses it on Windows; the index fallback test expects the class a
  closed port raises on each host (a connect timeout on Windows); the short probe is the record fix above; and the
  sdist carries the 11 modules its tests import (below). The tests: `tests/test_materialise_windows_names.py`'s
  `test_on_windows_each_case_is_refused_before_anything_is_written`, `test_on_linux_each_case_is_laid_out_as_before`
  and `test_on_windows_checking_such_a_run_says_it_can_t_be_laid_out_naming_the_path`;
  `tests/test_index_source.py::test_where_the_pages_fell_back_from_the_index_a_line_above_the_list_says_so[refused]`;
  `tests/test_unreadable_record_rows.py::test_the_linux_case_turns_the_store_s_windows_path_off_on_a_windows_host`;
  and `tests/test_sdist_tests_import.py::test_every_module_the_sdist_s_tests_import_is_in_it`.
- **`requirements.lock` holds cffi's hashes for Python 3.14.** It pinned cffi 2.1.1's wheels for Python 3.12 and 3.13
  only, so an install by hash on Python 3.14 found no hash for cffi. Its Linux and Windows wheels for 3.14 are pinned
  now, each by the sha256 PyPI serves, in both copies of the lock.
  `tests/test_pins.py::test_cffi_is_pinned_for_each_python_on_linux_and_windows` holds each wheel's hash, for Linux
  and Windows and each Python, in each copy.
- **The PostgreSQL tests sign in to a PostgreSQL that asks for a password.** Ten places in the index's tests handed a
  connection's string on from psycopg's `ConnectionInfo.dsn`, which never holds the password. They now hand on the
  string with it, and the index check gives libpq the run's password too, for each fix's older tests it runs.
- **The Azure Blob check runs Azurite 3.38.0.** Azurite 3.37.0 took API versions up to 2026-06-06, and the pinned
  azure-storage-blob sends 2026-10-06. A test holds that the Azurite pinned takes the version the pinned SDK sends.
- **The sdist carries the modules its tests import.** It held each `tests/test*.py` and none of the 11 modules 124 of
  them import, `tests/pg_cluster.py` and `tests/conftest.py` among them. MANIFEST.in now names each one.
- **The browser tests have a check workflow of their own,** browser-check, on a clean hosted Linux machine with
  Playwright installed by hash; it fails where any browser test skipped. One browser test without its marker now
  carries it.
- **Each check job gives itself 360 minutes,** and the public suite runs across processes. The Linux check fetches the
  whole history, and the Windows check sets no stack timer unless one is asked for.
- **1.0's "Where it was tested" says how the Azure Blob and index checks' first runs went.** It said each job runs
  against its server; neither had run before 2026-12-02, and both failed then.

## [1.0.1] - 2026-12-02

### Console 1.0.1 at a glance

These are the release notes for this release of the console; every change is set out under Added, Changed and
Fixed below. Its version and date are in the heading above.

- **What it changes.** How the console's pages look and read, page by page, to match the console's design: a run's
  page, Proof, a pipeline's pages, Memory, Incidents, Authorization, Settings, the frame, and the same pages on a
  phone. It changes no stored format, no API and no record. A page sealed before keeps its seal and is never drawn
  again.
- **A run's page** opens on the run, its finding card and, for a run stopped by its own rule, how it was stopped as a
  timeline; then its steps in order, each with an icon for its state on a line joining them; then a panel for each
  step that says what changed there against the baseline.
- **A record that fails** is one red card: it says it does not hold up, quotes the failing check and shows the evidence,
  and offers no comparison.
- **The local demo** names its pipelines and marks its benchmarks as the public demo does.
- **A later 0.x format.** Takes in runs whose receipts use a later 0.x format (such as 0.7), reading them as
  onetrace's format rule for a later minor says.
- **Moved to 1.1:** the trail's step wording, a few colours, icons and highlights, the tabs' form, the sealed
  hard-case page's layout, Follow-ups, the Capability map and the baseline chooser.
- **Known issue:** on the memory pages, a run that only read a value first written by a run that didn't hold up is
  shown with the same "didn't hold up" mark as that run. The run's own verdict is on its run and pipeline pages. It is
  fixed in 1.1.

### Added

- **Runs in a later 0.x format.** Takes in runs whose receipts use a later 0.x format (such as 0.7), reading them as
  onetrace's format rule for a later minor says: as that family's 0.6, with the verifier 0.6 needs. A member it doesn't
  know is kept as stored. A later major, or another family, is refused as before.
- **Jump to, the keyboard shortcuts and Copy link** at the top right of every served page, in a top bar that also
  carries the breadcrumb and the record's state as chips.
- **A panel for each step** on a run's page: the step's recorded fields against the baseline, what wasn't recorded,
  and what the step's record rests on, unchanged. ‹ and › move to the previous and the next step's panel.
- **Proof's four questions**, each answered from the run's own answers, and on Proof what each model call's record
  leaves out.
- **A memory read's source**: on a step's panel, where the value it read from memory came from.
- **Memory lineage** on a pipeline's Memory tab: each store and key drawn as a graph you can pick a run and a number of
  hops on, its reads and writes in an event log under it, its flags as chips and each key's readers beside it.

### Changed

- **A run's unsealed page** opens on the run, the comparison it picks and its finding card, the first differing
  field's values under the headline, and for a run stopped by its own rule "How it was stopped": what the step was
  fed, the decision, its outcome and the reason it records, and the steps that didn't run, each with its icon on a
  line. Its steps follow in order, each mark with an icon for its state and a line coloured by it, a "First diff" tag
  over the first difference that matters. It ends with what to look at next and the record's own limit; the sections
  the page doesn't draw are folded under "The run's full record".
- **A run's sealed pages** carry the top bar every served page has, a compact head with the rest in one closed fold,
  and the trail as one bar of three numbered steps.
- **A record that does not hold up** opens on one red finding card with the failing check quoted and its evidence;
  the line that stood above it as a banner is in the card. No comparison or benchmark is offered, and its trail starts
  at the check.
- **A run with nothing to compare** says so in one short card that names its pipeline.
- **A pipeline's pages**: its head and what its record can show; its runs as a table, each verdict a chip; where its
  comparisons first differ, as tiles; the first run to leave the reference, headed as its pipeline, with its reading
  with the noise fields set aside; its noise fields, a card each; its links and compare form under its full record.
  Each names the pipeline in its breadcrumb, as its title does.
- **The Memory tab**: its head, each key's finding, its flags' key, the side cards in a column beside the lineage, and
  the cards the screen doesn't draw under one heading.
- **Incidents** draws its head, intro and rows as its screen does, the rules that raised nothing in one card, and each
  incident's Open as a link.
- **Authorization** and **Settings** are drawn as their screens are: Settings a card for each setting, its state a
  chip.
- **The sidebar**: the mark, a "Workspace" label, an icon on each item and the incident count, the same whether or not
  the menu folds; its foot a box with the mode and an amber dot. A sealed page's line ("Sealed …; menu and footer as
  they were then") sits in that foot, and pages sealed from the demo's own build say example data there.
- **Pills, chips and secondary buttons** have an edge that reads in both themes, and the pages' emphasis is set apart
  in both themes.
- **On a phone**, a run's trail is two columns and its steps run down the page on a line.

### Fixed

- **A run's graph shown as a table** now fits the window on a phone; it was wider than the window.
- **The hosted demo** records every run its kept runs lack, beside them.

## [1.0.0] - 2026-11-27

### Console 1.0 at a glance

These are the release notes for console 1.0; every change is set out under Added, Changed and Fixed below. Its
version and date are in the heading above.

- **What 1.0 adds.** Sealed pages written once and never changed, with each run's unsealed page beside them; the
  answer trail and the finding card on every run and comparison; format 0.6, what onetrace 0.10 writes; a service
  mode, below; sign-in behind a TLS-terminating load balancer; and Settings as a page.
- **Upgrading: sealed pages.** A run's What changed, Proof and answer trail are sealed. Console 0.9.x sealed them
  again at every start and on every comparison stored, so a fingerprint 0.9.x printed can be stale before any
  upgrade. From 1.0 a sealed page is written once and never changed, and a page last sealed by 0.9.x keeps that seal.
  The whole note is under Changed, "Sealed pages are written once and never changed".
- **Format 0.6.** 1.0 stores formats 0.3 to 0.6. It checks a 0.6 run with onetrace 0.10 or later beside it, and
  refuses one (422) with an older verifier, saying which it needs. Console 0.9.x refuses every 0.6 run (422).
- **The service mode.** The package runs the console as a service: the store kept through one storage interface, in
  S3 or Azure Blob Storage as well as a folder; a PostgreSQL index; several replicas that share sign-in, ingest and
  forwarding through PostgreSQL; a trusted TLS proxy in front of them (`tls_proxy.trusted`); and, on Azure, signing in
  to PostgreSQL with a Microsoft Entra ID token in place of a password. Each part is tested in CI against fakes and
  service containers. Deployment templates and guides for Azure, AWS and Kubernetes come with 1.1.
- **The `[azure]` extra is supported on Linux only in 1.0.**

### Added

- **Signing in to PostgreSQL with a Microsoft Entra ID token: `index.auth` and `replicas.auth`.** Each is
  `"password"` by default, unchanged. With `"entra"`, the connection string holds no password; the console gets a
  token for Azure Database for PostgreSQL from the platform's managed identity (`AZURE_CLIENT_ID`; a workload identity
  where `AZURE_FEDERATED_TOKEN_FILE` is set) and gives it as each new connection's password, fetching another five
  minutes before it expires. At start it fetches one and says the identity's client id and the scope, never the
  token. It refuses to start where it gets none, saying why, and where the connection string holds a password or
  another Azure credential is set. It needs the `[azure]` extra, which now pins azure-identity, and is supported on
  Linux only in 1.0.
- **A console behind a TLS-terminating load balancer: `tls_proxy.trusted`.** With sign-in on, a console that listens on
  plain HTTP beyond loopback still refuses to start, unless `tls_proxy.trusted` names the load balancer's CIDR ranges.
  Then it serves only requests from those ranges that say `X-Forwarded-Proto: https`, and refuses any other with 403
  before reading its body. Its client is the rightmost `X-Forwarded-For` entry that isn't trusted. Cookies stay
  `Secure`, HSTS is sent, and redirects go to `sign_in.public_url`, which must then be https. A range holding every
  address is refused. Empty by default: nothing changes without it.
- **Format 0.6, what onetrace 0.10 writes.** Console 1.0 stores formats 0.3 to 0.6. It needs onetrace 0.10 or later
  to check a 0.6 run: with an older verifier beside it, a 0.6 run is refused (422), saying which verifier it needs and
  which is there. Console 0.9.x refuses every 0.6 run with 422. A later format is still refused, naming every format
  this console stores.
- **Settings, the page.** The menu ends with Settings, at `/settings.html`: the gear's four rows (Explain, Neighbours,
  Tokenizers, Forwarding), each with its state as the gear gives it and a link to its own page. The gear stays, and its
  menu links the page at its foot. On a public console each row says "not offered on a public console", with no link; a
  static export writes the page saying none is offered in an export.
- **A pipeline's tabs.** A pipeline's page, its drift, its first run to leave the reference, its Memory tab and its
  noise fields carry the pipeline's tabs under their crumbs: Runs, Memory (where its runs hold store state), Drift,
  First run to leave the reference, Noise fields, each a link to its existing address, the page's own marked.
- **The trail on every page of a run.** Three steps under the run's head or crumbs: locate the change, inspect the
  model, check the record, the page's own marked current. Each says one short line in words its page already says: on a
  sealed page, the run step by step and its comparisons; on one that isn't, the comparison What changed? picks, its
  headline and "1 of N comparisons" (a pair withheld says its record state and no headline); the steps that record model
  calls; the integrity line's own words. Pages sealed before 1.0 carry none.
- **The finding card.** Each comparison page, and each stored comparison of a run on that run's unsealed page, gains a
  card that restates the page and links to what says each line: tagged "From the record · no AI summary", covering every
  line; for a pair withheld, its record states and no headline; otherwise its headline, where it first differs ("in the
  record" where noise fields are set aside, with where it first differs once they are), what kind of change, each run's
  record state, and, for a demo run, "Signed with the demo key" with whether this console's own check checked it and
  what the demo key shows. The sections the trail and the card link to gain anchors.
- **onetrace's own lines on a withheld comparison's Proof wrap and mark what is masked.** The box wraps at spaces and
  never scrolls sideways; each masked span is marked, and the box says it is verbatim except the marked spans.
- **Explain's packet carries the runs' memory.** Preparing a packet writes `memory.json` beside the two runs and the
  report: each run's store reads and writes, its upstream and downstream to 2 hops, and the flags its entries carry,
  from the store's runs, indexed as the pages index them. An interface for onetrace-explain 0.4.0; onetrace-explain
  0.3.2 reads none of it, and nothing more is sent.
- **Incidents say which later runs may be affected.** An incident's page on a run that wrote a store lists, under
  "Later runs that may be affected", the later runs that read a value equal to one it wrote, and the runs that read what those
  wrote, as far as 2 hops reach, each once, at its nearest hop, linked to the step that read it: equality of recorded
  values, not a cause. Where none read one, it says so.
- **A run's memory across runs, hop by hop.** A run's memory page, and each step's page that reads or writes a
  store, gain "Across runs, hop by hop": upstream, the earlier runs that wrote, with an equal digest or version, what
  it read; downstream, the later runs that read what it wrote; then their own, as far as the reader chooses, 1 to 4
  hops, 2 by default. The four views are on the page and the default shows without a script; the reader's choice is
  kept in the browser only, never in the store. Each run listed links to its step's page; on the run's memory page,
  with the flags its entry carries. A step's page links to its run's memory page.
- **A withheld comparison's Proof shows onetrace's own state lines.** Where a comparison's step-by-step verdicts
  are withheld (a record it compares doesn't hold up, or couldn't be checked), its Proof page says so in one sentence,
  then shows the `state:` lines onetrace's diff printed when the comparison was stored, verbatim, in a box labelled as
  onetrace's words: which step read which store, and which recorded run, if any, wrote what it read. A local path in
  a line is masked.
- **A pipeline's Memory tab.** Where a pipeline's runs read or write a store, its page links "Memory across its
  runs" (`pipeline-p<N>-memory.html`): a table for each store and key, every read and write in the order its step was
  recorded, linked to the step's page, with the value's digest, the version where the store gives one, and the flags
  read from the record (written by a run that didn't hold up, or read after one; written after untrusted input, not
  proof the text was copied; written after input of unknown trust). Rows with an equal digest hold equal recorded
  values: the page says equality, never a cause. Above them: how many of the runs' inputs carry a recorded trust
  class, their store reads counted apart, and what each store reports of its own ids and versions. A key's table
  shows its 200 most recent rows and says how many it leaves out.
- **P15, a LangGraph agent, in the demo.** The demo now records 66 runs from 16 small example pipelines and
  stores 19 comparisons. P15 is an expense-claim agent as a LangGraph graph (`examples/langgraph-demo/app.py`): it
  reads the travel policy from the graph's store, asks a model through the openai client, and writes the decision
  back, recorded by onetrace-auto against a scripted endpoint on 127.0.0.1. Its three runs ship as recorded
  (`demo_store/recorded/p15/`), copied byte for byte and signed by the build: a good one; one where the policy in
  memory changed, and the answer with it; one where the model call's temperature changed, and the answer did not.
  Each reads "Couldn't check", and the public Overview says why in a line of its own: onetrace-auto records a
  LangGraph store's values by digest only, so the check can't confirm the policy read or the decision written.
  The two comparisons are as onetrace reports them: the memory change diverges; the temperature change can't be
  compared, the model call carrying a declared boundary.
- **P16, a Hermes Agent turn, in the demo.** P16 is one turn of Hermes Agent 0.19.0 asked about an expense claim, recorded by onetrace's
  Hermes plugin against a scripted endpoint on 127.0.0.1, with its request and response kept. Hermes runs in an
  environment of its own, so the console ships the run as recorded (`demo_store/recorded/p16/`) and the build copies
  it byte for byte and signs it, as it signs the runs it records. It was recorded on the demo's own machine details,
  not the recording machine's: home `/home/demo`, working folder `/demo`, kernel version `demo`. Its run id is the
  one the plugin gave it, the time it was recorded: the plugin has no way to set one.
- **The demo's Hermes Agent run can be recorded again.** `tools/record_hermes_demo.py` runs one turn of Hermes Agent
  0.19.0 (`hermes -z`) with onetrace's own Hermes plugin, its model a scripted endpoint on 127.0.0.1
  (`examples/hermes-demo/endpoint.py`): no model is called, no key is used, and every proxy variable names a closed
  port on 127.0.0.1, so a request Hermes made elsewhere would fail rather than leave the machine. Hermes writes the
  machine it runs on into its system prompt, so the run is recorded on the demo's own: home `/home/demo`, working
  folder `/demo`, kernel version `demo` (`examples/hermes-demo/harness/sitecustomize.py`), no Python toolchain line,
  Hermes' code unchanged. It keeps its request and response, and is refused unless it verifies with its output files
  required and no FAIL row, and holds none of the recording machine's own details. Its run id is the plugin's, the
  time it was recorded. Hermes 0.19.0 loads an entry point as a module, so
  onetrace's entry point `onetrace.hermes:register` does not load there: the example loads the installed plugin from
  a plugin folder of its own name (`examples/hermes-demo/onetrace-recorder`). Hermes 0.19.0 has no human-input
  hooks, so a wait for a person is not observed on it. Hermes runs from an environment of its own,
  `requirements-demo-hermes.lock`, every distribution pinned with its hashes: hermes-agent pins cryptography 46.0.7,
  and the console's verifier 50.0.1, so the two can't share one. The console installs none of it.
- **The demo's LangGraph agent can be recorded again.** `examples/langgraph-demo/app.py` is an expense-claim agent
  as a LangGraph graph (recall the policy from the graph's store, ask a model, write the decision back), recorded by
  onetrace-auto with nothing of onetrace's in the graph. Its model is a scripted endpoint the app serves on
  127.0.0.1: no model is called, no key is used, and nothing leaves the machine. `tools/record_langgraph_demo.py`
  records its three runs (good; the policy in memory changed, as the good run's `remember` node wrote it back; the
  model call's temperature changed), each checked
  with `onetrace-verify --require-artifacts`, and refuses to replace anything when one is not intact. It runs in an
  environment of its own: the `[demo-langgraph]` extra, every distribution pinned with its hashes in
  `requirements-demo-langgraph.lock`. The console itself installs none of it. Outputs are kept and inputs recorded
  by digest: with inputs kept, onetrace-auto 0.9.1 writes an assertion onetrace-verify 0.9.1 does not accept.
- **Every field that differs, on a comparison.** A comparison has a Fields tab: for each step, each place the two runs' JSON outputs differ, read all the way down, with both values. A value is read only from an output whose bytes match the digest its receipt gives; where an output isn't kept, isn't JSON, or its kept bytes don't match, the tab says which and compares the two digests only. A step whose outputs are equal by digest is one line. A field marked as noise is listed, marked noise and folded; nothing is hidden, and the first difference stays as before. Each path links to the runs with the same value there.
- **Search a pipeline's runs by a field.** A pipeline's page links "Search runs by a field", `/pipelines/<label>/fields`: a step and its output, a path, and a condition: equals a value, differs from a run's value, is present, is absent. The value is read as JSON where it parses as JSON, else as a string, and the page says which. Matching is exact. The runs are listed in three, each counted and linked with the value or values found: those that match, those that don't, and those where it can't be told, with why (not kept, not JSON, kept bytes that don't match their digest, no such step). A path with `*` names every index, each shown. The page says how many of the pipeline's runs it read, of how many: the newest 1000 at most, with how many older ones it did not read. A public console serves the search from its build; a static export has none.
- **Runs with the same value here.** From every path on a comparison's Fields tab, and from each path of a step page's kept JSON output, a page lists the runs of the same pipeline by their value at that step, output and path, each counted: the same value; another value, shown; the same output by digest, where an output isn't read but its digest equals this run's; and those where it can't be told, with the reason. Where this run's own output isn't read, the page says so and compares digests only. The page says how many of the pipeline's other runs it read, as the search does. A public console serves it from its build; a static export has none.
- **A store kept through one storage interface, in S3 or Azure Blob.** The store keeps its objects, runs, comparisons
  and the reports over them through one interface: its folder, laid out on disk as before; an S3 bucket, with the `[s3]`
  extra (boto3); or an Azure Blob container, with the `[azure]` extra (azure-storage-blob); each under a prefix. Each
  passes one conformance suite: writes and reads, listing, a missing name, a write cut off part way, bytes that don't
  match their digest, and concurrent writers, of which exactly one wins. Every object is still checked against its
  digest when read. The `storage` setting chooses: `backend` `folder` (the default), `s3` with `bucket`, or `azure`
  with `account_url` and `container` (and azure-identity installed), each under `prefix`; the folder console keeps
  its store in its folder.
- **A Postgres index of the store, rebuilt and checked.** With the `[postgres]` extra (psycopg),
  `onetrace-console index rebuild` builds an index of every run, step, comparison, team and search term from the
  store's records, in a schema of its own, and makes it the live one in one transaction; a run that arrives meanwhile is
  indexed too. `onetrace-console index check` prints every difference between the index and the store, and exits 1 on
  any. Each row names its record by sha256; the index is never evidence, and a page that states evidence reads the
  record. The index's connection string is read from `ONETRACE_CONSOLE_INDEX__DSN` alone. With one named, the Runs page
  and the search read the index, each team its own runs, and a delivered run is indexed as it arrives; where the index
  can't be read, they read the run index beside the store, as before, and the page says so above the list; a list read
  from the index says at its foot when the index was built.
- **Several consoles serving one store, as replicas.** With the `[postgres]` extra and `ONETRACE_CONSOLE_REPLICAS__DSN`
  naming a PostgreSQL database, `onetrace-console serve` runs as one of several replicas sharing one store. They
  coordinate there, and keep no evidence there: a session made on one is accepted on every other, the sign-in rate
  limit counts across all of them, a sign-in through Entra ID finishes on whichever replica its callback reaches, a run
  delivered to two at once is recorded once, each queued trace is claimed by one replica at a time (a trace can be
  sent more than once where a send outlives its lease or a replica stops mid-send), and the audit log's appends,
  still in the store with its head on the other location, are one chain. Each replica keeps its own access log. A
  replica refuses to start where the database can't be reached, where the device key isn't made yet, and with the
  neighbours feature on while another replica is live. The folder console stays one process, with no database.
- **Every setting from the environment, too.** Each setting the configuration file holds can also come from a
  variable: `ONETRACE_CONSOLE_` then its path in capitals, nested keys joined by `__` (`ONETRACE_CONSOLE_PORT`,
  `ONETRACE_CONSOLE_SIGN_IN__SESSION_IDLE_TIMEOUT_SECONDS`), read as the setting's own type, over the file's value. A
  variable with that prefix that names no setting is refused, as an unknown key in the file is. The start says each
  setting a variable gave, by the variable's name, never its value. A secret still comes only from the variable a
  setting names.
- **P13 and P14, one request across two services, in the demo.** Two pipelines join the demo, with four runs.
  P13 is an order desk whose step asks P14, a pricing service,
  for a quote: each is recorded as its own pipeline and linked by onetrace's cross-service link, the desk's step
  naming the pricing run it called and the pricing run naming the desk's run and step. One request whose records
  agree, and one where the price list the desk asked for is no longer the one the pricing service holds. Each
  request's page draws it across the two services. Everything is invented example data.
- **A request drawn across services.** The page of every run from one request (`origin-<run id>.html`) draws it
  across services: a lane a service, each the pipeline its runs are recorded under, its runs in the order they
  arrived; then each link from a caller's step to the run it called, said as checked where onetrace-verify, given both
  runs' folders, finds the two records match, as stated where the caller isn't held or the pair isn't checked, and not
  drawn where that check FAILs. Only what the records hold.
- **The container's probes.** `/healthz` says the process answers, reading and writing nothing; `/readyz` says
  whether the store, the index and the replicas' database each answer (200), or which did not (503). Neither writes the
  access log; `/health` stays as it is.

### Changed

- **A graph comparison names its whole frontier.** Where two graph-shaped runs first differ at several steps with
  nothing upstream of them differing, the comparison page, its finding card and the run's trail list every one, in
  onetrace's order: "First differs in the record at these N steps, in no order in time". The card no longer names one
  of them alone. One such step is named as before; a linear comparison is unchanged. The comparison reads onetrace
  0.10's graph report, which names a first difference beside the frontier, and 0.9.1's, which doesn't.
- **Narrow screens from 1024 px down.** The menu, and the demo's banner, fold behind their buttons below 1024 px, where
  they folded below 600. Below 1024 px a comparison's text diff opens in its Inline view; its switch still shows the two
  side by side. Every table in a scroll box shows its name above it, the same words its region is named by for a screen
  reader; the name no longer says it scrolls sideways, as below 1024 px its rows stack. A comparison's field tables and
  a pipeline's noise fields sit in named boxes too.
- **Sealed pages are written once and never changed.** A run's What changed, Proof and answer trail are sealed when
  first drawn and never written again: not at start-up, not on upgrade, not when a comparison is stored. Each says
  "Sealed <time>; menu and footer as they were then", and beside its fingerprint: "This fingerprint covers this page's
  bytes only. The run's evidence is checked by its record digest and receipt." Each section drawn from more than the
  run's own record (the comparisons and their pick, the reference's verdict, the benchmark, the configuration compared,
  the runs that called it, incidents, the console's own check, the policy, onedoor's decisions) says "As at sealing" and
  links to its current state on the run's new unsealed page, `runs/<key>/compared.html`. A sealed page whose bytes no
  longer match its own fingerprint is said as failing its check in the log, on the run's unsealed page and on its
  receipt page, never inside its own bytes, which are left as they are.
- **Runs lists are not sealed.** `executions-*.html` and `comparisons.html` change as runs and comparisons are stored;
  each now says "This list isn't sealed: it changes as runs and comparisons are stored. Each run's own pages are
  sealed.", in place of a fingerprint.
- **Upgrading from 0.9.x: fingerprints.** The receipt page's help says the same:
  - The pages sealed are a run's What changed (case.html), Proof (proof.html) and answer trail (answer.html). Runs lists
    are no longer sealed at all.
  - Console 0.9.x sealed those pages again at every start and on every comparison stored, so a fingerprint printed by
    0.9.x can be stale before any upgrade.
  - From 1.0 a sealed page is written once and never changed. A page last sealed by 0.9.x keeps that seal: 1.0 serves it
    as it is.
  - A page failing its check means its bytes no longer match the fingerprint it prints itself, and nothing else: it is
    not compared with a fingerprint a reader wrote down.
  - The run's evidence still checks without the pages: its record digest, and its receipt's signature, as the receipt
    page's Check it yourself says.
- **The run index is `onetrace-console-run-index/0.4`.** Each step's entry gains its store reads, kept as its
  store writes are, and each input's trust class with whether its stage marks it undeclared. Memory lineage across
  runs reads them (`memory_lineage`): a run's reads joined to earlier runs' writes, and its writes to later runs'
  reads, by equal digest or equal version, hop by hop, 1 to 4, 2 by default; and the flags read from the record
  alone: written by a run that didn't hold up (and read after it), written after untrusted input, written after
  input of unknown trust. A local console writes the index again in the new format when it next draws its pages; a
  public console's build is made again with this release.
- **onetrace 0.10.0 and onetrace-verify 0.10.0.** The console pins `onetrace==0.10.0` and
  `onetrace-verify[crypto]==0.10.0`, each by the sha256 of its wheel and its sdist as PyPI serves them (`PINS.md`),
  in place of 0.9.0; the verifier's `crypto` extra pins the same versions, so that part of the lock is unchanged.
  onetrace-auto 0.10.0 and onetrace-explain 0.3.3 install beside it in one environment; 0.3.2 no longer does.
- **Runs recorded with onetrace 0.10 (format 0.6).** Console 1.0 is the first console to read them. Console 0.9.x
  refuses them at delivery, by name: it answers 422, and says the format `stage-receipt-chain/0.6` is not one its store
  implements.
- **A comparison page's sections are in its tabs.** What "What changed" drew below the tabs is now in them: diff's
  own part (its verdict, the graph, a graph-shaped pair's table, the set it localized and how to repeat it) in a new
  "Step by step" tab, the same change in other runs in "Kind of change", and each run's tokens and cost in a new
  "Tokens and cost" tab. Nothing is left out: each section is on the page once. A link to a part in a closed tab opens
  that tab. "Proof" keeps its own parts, and a pair whose records don't agree, or couldn't be checked, keeps its page
  as before, its tabs on "Proof".

### Fixed

- **The runs list, the Runs page and the pipelines list fit their frame at 1280 px.** A run name with no hyphen
  to break at, a "Declined at <step>" chip and a pipeline's dotted stage names each took its table past the frame;
  each now breaks where it must.
- **On Windows, the folder store's lock raises an error it can't wait out, and a name refuses a colon.** The lock
  tried again on any error until its bound, then said the folder was in use; it now tries again only where another
  process holds the lock, and raises any other error at once. A name's part such as `C:x` (outside the folder) or `a:b`
  (a file's hidden stream) is refused there. No name the console makes holds a colon.
- **A create and a replace expecting a name absent can't both succeed.** The folder store's `create` takes no lock, so
  one landing between a conditional replace's read of the name and its write let both report success, the replace's
  bytes kept. A replace expecting the name absent now writes it as `create` does, by a hard link that fails where a
  file is there, so the later of the two is refused as stale. Nothing in the console passes that expectation yet.
- **One index rebuild at a time.** Two `index rebuild`s at once took the same generation, so the second's `DROP SCHEMA`
  could take the first's build, and nothing stopped them. A rebuild now holds a lock from its first step to its swap,
  and a second, while one runs, refuses with exit 1 ("another rebuild of this index is running; run it again once it
  has ended") and changes nothing.
- **A comparison made is listed from the index at once.** Where an index is named, only a run's own rows were indexed
  as it arrived, so a comparison made after a rebuild was missing from the pages listing from the index until the next
  rebuild, and `index check` named it. A comparison the console makes is now indexed as it is made, its row read from
  that comparison alone; where the index can't be written, the store holds it as always, the error stream says so, and
  `index check` names it.
- **An arrival is indexed from its own record, never the whole store.** A run arriving where an index is named was
  indexed by deriving every row the whole store gives. Its rows are now read from its own record and from the entries
  the index holds: its order counts the runs indexed before it, and its pipeline and label are found among them. What
  needs other runs' records is marked not current in its entry until the next `index rebuild` writes it whole: its
  drift always; its verdict against its pipeline's benchmark, and its gated steps, where its pipeline has other runs;
  where it arrived in the same second as an indexed run earlier by name, its order and that run's; and where it began a
  pipeline in the same second as another earlier by name, its pipeline's label and that pipeline's. The Runs page says
  "The index is not current for this run" on such a row, and `index check` names it until the rebuild. An operator
  brings them current by running `onetrace-console index rebuild`; this release does not rebuild them by itself.
- **A page waits a bounded time to reach the index, a setting.** The Runs page and the search connected to the index
  with no connect timeout, so an index host that never answered held each request for the system's TCP timeout before
  the page read the run index beside the store. Every connection to the index (a page's read, a run's arrival,
  `/readyz`, `index rebuild | check`) now gives up after `index_connect_timeout_seconds`, 5 by default, and the page
  then reads the run index beside the store and says so, as it does where the index can't be read.
- **The replicas' lock on the audit log is a transaction's.** It was a session's lock, taken and let go by hand: where
  the connection holding it ended mid-append, the lock went while the append went on, unsaid; and behind a proxy
  pooling by transaction it was not held at all. It is now taken in a transaction the append runs inside, with its wait
  set for that transaction alone, so such a proxy holds it and it ends with the transaction. Where the connection is
  lost before the append ends, the entry stays and the error stream says the lock was lost, and that
  `onetrace-console audit verify` shows whether the chain holds.
- **No secret a browser holds is kept in the coordination database.** Its rows kept a session's CSRF token, and an
  OIDC flow's state, nonce and PKCE verifier, in clear (only the session's and flow's ids were hashed), so someone who
  read the database and held an intercepted code had the verifier. Each is now worked out from its session's or flow's
  id, which the database never holds, so no row holds any of them. Starting a console over a database an earlier one
  wrote clears its CSRF tokens and drops any OIDC flow it began; a sign-in under way then starts again.
- **The folder store on Windows, where another process holds the same name.** On Windows a file another process is
  reading or replacing can't be replaced, or read, for that moment, and the folder store's replace and read raised
  `PermissionError` (WinError 5): a run delivered to several console processes at once could fail in one of them, and
  the conditional write's lock waited without end where another process kept it. Now the replace and the read try again
  for up to 2 seconds, and the lock is tried for as long; past that the store raises `Busy`, and an upload meeting it is
  answered 503 with `Retry-After`, to be delivered again, its claim let go. A reader still sees the old bytes or the
  new, never part. Off Windows a `PermissionError` is the folder's own and is raised at once. A 503 upload answer now
  carries `Retry-After: 1` in both its cases. The windows-check job runs the three-process ingest test and a short
  probe, `tools/folder_race.py`. The choice is in `docs/design/storage_windows.md`.
- **The noise fields' words, and the headline card where noise moves the first difference.** Marking noise never changed
  the headline card, the step cards or the short answer, which stay on the record's first difference, while the words
  said it changed what the console points to first. They now say: "Marking noise adds the first difference that matters
  beside the record's; the headline, every step's verdict, the record and every check stay as they are." Where noise
  moves the first difference, the headline card gains one line, "With the noise fields set aside, the first difference
  that matters is at" that step, linked to its row. Where every difference is in a field marked noise, the line names
  those fields, each linked to its row, and says the runs are the same at every stage only with them set aside: those
  steps' cards say "Noise only", never "Same", each giving the record's verdict as its reason, and the comparison's
  verdict stays the record's.
- **A static export of runs linked across services.** A console keeps the cross-service link's check of each linked
  pair it holds, and `export-static` refused any store holding one: "the store holds what this export does not know how
  to filter: ['linked_checks']". It now exports it: a pair's check is copied where both its runs are listed, as a
  comparison is, and drawn on their pages as the console draws it.
- **The search box shows the whole query on a narrow screen.** Since 0.8.0 its field kept its default width, so on a
  phone a query longer than about twenty characters was cut off in it. The field now takes the row it is in, up to
  44rem, on the search page, a run's page and the Runs page, light and dark.
- **An expectations file is read from one folder alone.** "Check against an expectations file" on a local console's
  run page read any file on the machine its path named. It now reads one only from the folder the new setting
  `expectations_folder` names: a file outside it, or a link inside it that leads outside, is refused, and the refusal
  names the setting; with no folder named, it says to name one.
- **Before sign-in, every route reads alike.** With sign-in on, a request with no credential to a path the console
  does not have answered "no such route", where a route it has sent it to sign in: it now gets the same answer as any
  route, the sign-in page for a GET and 401 otherwise, and SCIM's paths, off or from a source it does not allow, read
  as any path the console does not have. A signed-in person still meets "no such route".
- **Two captures' settings not compared have a table of their own.** On a model call's token levels, the settings one
  record states and the other doesn't, or neither does, sat in the table marked identical; they are now in a table of
  their own, marked not compared, and the fold holding both is marked by what it holds.
- **The hosted demo's post-deploy check finds the settings gear by its label.** Its check that a public page draws no settings gear failed on every page of 0.9.0: it took any popover for the gear, and the frame folds its banner and its menu with popovers on narrow screens. It now looks for the gear's own label, the button named "Settings", which a public console never draws.

### Where it was tested

Each storage backend, the index and the replicas were tested as below for this release. "In CI" names the job and
the image it starts, pinned by digest; these changes have not yet been run there.

- **The folder store:** the conformance suite (`tests/test_storage_folder.py`), in process on Linux, its concurrent
  writers as separate processes; the Windows path run on Linux by planted errors (`tests/test_storage_windows.py`). In
  CI, `windows-check.yml` runs the three-process ingest test, the Windows tests and a short contention probe
  (`tools/folder_race.py`) on a Windows runner.
- **S3:** the conformance suite in process against moto, a stand-in that answers one request at a time, so it shows
  the backend asks for the right conditions, not that a server keeps them. In CI, `storage-check.yml` runs it against
  SeaweedFS 4.54's S3 gateway.
- **Azure Blob Storage:** the conformance suite in process against a fake of the service (`tests/azure_blob_fake.py`),
  never against Azure. In CI, `storage-check.yml` was to run it against Azurite 3.37.0. Its Azure Blob job first ran
  on 2026-12-02, against 1.0.1, and failed: Azurite 3.37.0 refused the API version the pinned azure-storage-blob sends,
  whatever the console did. Fixed in 1.1, which runs Azurite 3.38.0.
- **The index (PostgreSQL):** in process against stand-in connections, and the rows' derivation without a database.
  The tests that need PostgreSQL skip there; in CI, `index-check.yml` was to run them against PostgreSQL 18.7, with
  the job that checks each such fix's test fails before it. It first ran on 2026-12-02, against 1.0.1, and failed:
  some of the tests handed a connection string on without its password, which CI's PostgreSQL asks for. So the index
  had not passed against a live PostgreSQL in 1.0 or 1.0.1. Fixed in 1.1.
- **Replicas:** in process, the coordination and audit lock against stand-ins (`tests/test_replica_pg.py`'s tests
  without a database, and a file lock standing for the database's in `tests/test_replica_audit.py`). Their PostgreSQL
  tests were to run in CI in `index-check.yml` against PostgreSQL 18.7; that job first ran on 2026-12-02 and failed, as
  above.

## [0.9.1] - 2026-11-21

### Added

- **A model call's own pages.** Each model-call record a step's receipt names has five pages beside the step's page, linked by one row of tabs with no script: Overview (tiles from the record's fields, and the token timeline, its bars the chosen tokens' probabilities only where the capture holds log-probabilities, and positions only, said so, where it holds ids), Decode steps (against a comparison this console holds, the step where the chosen tokens first differ, both runs side by side, and the top candidates there with the run that chose each), Inputs & outputs (the step's, as its page shows them), Receipt (the call's fields, each beside the record field it is read from, how to check it yourself, and what it does not say) and Compare (the first output-token divergence with the command that repeats the comparison, every level checked in order, the envelope's model, tokenizer, runtime and settings compared only in the fields both records state, and said to be the same in how many of them where that is fewer than all, and the decode steps around it, those after it marked as generated from different histories). What the format holds nowhere reads "not recorded", never a filler: a replay of the sampler, a sampling-state digest, a teacher-forced check, the call's latency and its input token count; a seed is shown where both records name `sampling.seed`, and reads "not recorded" where they don't. The step's page links each record's pages.
- **P12, an invoice agent, in the demo.** The demo now records 58 runs from 12 small example pipelines and stores 17 comparisons. P12 reads an invoice, reads its note on the vendor from the agent's memory (`ot.state.read`, the value kept beside the record), proposes a payment through a model call (a hosted call's record in `model-call-record/1.1`, with each output token's log-probability), pays only on a onedoor decision that allows it, and writes the note back (`ot.state.write`). Its runs: one whose permit covers another amount than the one paid (broken on purpose, and the first, so its memory holds no note yet), a good one, one where the model read 40.00 as 4,000.00 and the payment is refused, and one whose provider fingerprint differs. Each later run reads the note the first one wrote. Each run's invoice says when it was read (`read_at`), which the demo marks as noise, so the record's first difference, there, and the one that matters, the model's proposal, are both shown. Its model-call record is constructed, so each value it gives is declared, not observed, with example data as its source; observed are only what onetrace reads from the steps file it wrote: its digest, level, method, count and returned candidates. Its invoices are the demo's example data, so a public demo shows them on P12's step pages as it shows the other pipelines' inputs. Example data: no network, no model called, nothing paid. The hosted demo serves its kept runs as they are, and shows P12 once they are recorded again.
- **The model fingerprint across runs.** A pipeline's page says on which day this console received the run where the model identity its runs' model-call records state was first seen to change (`provider.fingerprint`, `model.reported` and `model.files_digest`, as onetrace's comparator groups a call's identity), with the runs either side, each linked, and each field before and after; its drift page marks the run where the change was first seen, with the day. The runs are taken oldest first as this console received them; a field is compared only where both runs state it. A fingerprint change says the provider's system changed between the two runs, not that the output got worse, and the page says so.
- **A run's memory.** A run whose steps read from a store or wrote to one (format 0.5's `state_reads` and `state_writes`; an agent's memory is such a store) has a Memory tab: each read and write in the run's order, with the step (linked), the store and its kind, the key by its digest, or as written where the record keeps it so, the value's digest or "found nothing", and the store's version; then, under each step that read, the other runs that wrote what it read, by an equal digest or version, each linked to its step; and what that lineage does not show, in the store hooks' own words. The page links the run's model calls' own pages and its Authorization page. A run whose record holds no store state has no such tab.
- **A link back to the console in each forwarded trace.** A new optional setting, `forwarding.console_url`, is the console's address as people open it (`https://`, or `http://` only for an address on this machine, as a destination's endpoint). With it set, the root span of each trace forwarding sends carries one more attribute, `onetrace.console_url`: the run's page under that address, so a tracing tool can link back to the record. The link is a pointer, never a claim: the record is checked by onetrace-verify, not by the tool that shows the link. Nothing else in the trace changes. Without the setting, no trace carries it, and the forwarding setup page says the link is off and how to turn it on.
- **Runs with near outputs, beside runs with near inputs.** With the `[neighbours]` extra on, on a local console, a comparison lists beside its runs with near inputs the runs of run A's configuration whose kept output at the step of the first difference is nearest to run A's, by the same embedder and its vectors. Only a kept output whose bytes match the digest its receipt gives is read; a run whose output there isn't kept as text, or is kept with other bytes, is left out, and the section says how many were; a run whose output the embedder gives no vector for is left out too, and isn't counted. It is the embedder's reading, never a verdict. As with near inputs, a console without the extra, a public console and a static export have none of it.
- **Fields marked as noise.** A pipeline can name fields of a step's JSON output that are noise, such as a timestamp or a request id, by path (keys joined by dots, `*` for any index of an array, at most once). A comparison's first difference that matters then passes over a step only where everything the comparison reads there is the same but those fields: its recorded settings, its outcome and which outputs it gave, in their order. An admin marks them on the pipeline's noise page, `/pipelines/<label>/noise`, linked from the pipeline's page; they are kept in the store beside the pipeline. With the audit log on, each change is an audit-log entry (`noise.changed`). The page says what each path matches in the pipeline's kept outputs, or that it matches nothing. A public console reads them from its build and refuses changes. A static export keeps them, so its comparisons set them aside as the console's do; it has no noise page, and no link to one. Nothing is hidden: a comparison of the pipeline's runs that has a first difference says which fields are marked and links the list, and where the first difference moves, it shows both, the first difference with the noise fields set aside and the first difference in the record, each linked. Marking noise changes what the console points to first, never what the record says or what a check reports. The record's own verdict, every step's verdict and `onetrace diff`'s exit code are unchanged. A difference in an output that isn't kept, or isn't JSON, is never set aside.

### Changed

- **A public build's banner counts what it serves.** The banner's count of pipelines, and the capture store's count of runs and pipelines, are read from the build's own run folders, each folder's pipeline as the builder names it, not from the builder's list: a build from kept runs that hold no P12 says 11 pipelines, a fresh build 12. Where a build holds no runs yet, the builder's list is read, as before. The hosted demo's post-deploy check reads the banner's count against the Overview's own pipelines, as the capture store's reads its sentence.

### Fixed

- **A first start shows which runs wrote what a step read.** A console's start drew each run's pages with the run index an earlier start had written, or none on a first start, so a public build's pages, and a new demo's until it was started again, said every step's store reads were "not indexed for lineage". Each run's pages are now drawn with the index the start builds, as the pages over all runs already were. The note under them saying when the index was written shows that time as every page shows a time.
- **A step's box on a run's graph says all of its check.** Where a step's check holds and also has a row it could not run (a store read whose value was not kept), the box said only "Checked — it holds."; it now says what the step table says for that step, both lines.
- **A store read or write shows its digests short.** A step's reads from a store and writes to one, and the runs that wrote what it read, showed each key and value digest whole; each is now shown short with its fold, as every fingerprint is. A changed output's view by member, as JSON, does the same for a changed digest, and shows a changed time as every page shows a time.
- **A near run's quote wraps on a narrow screen.** A quote from a run with near inputs or near outputs on a comparison now breaks where it must, so a long one no longer runs off the side of a narrow screen.
- **Two captures' settings are identical only where both state them.** Where two model calls' L2 or L3 captures are compared at the first difference, the line over their capture settings counted each setting neither record states as recorded and identical. It now counts only the settings both records state: those identical, those that differ, and how many are not recorded by both and so not compared.

## [0.9.0] - 2026-11-18

### Added

- **Trace forwarding, set up from the Settings gear.** An admin adds OTLP endpoints at `/forwarding/setup` (LangSmith, Langfuse, a Collector and the like), and each new run is sent once to each destination that is on and takes it (every run, or only runs whose records agree), as one trace: onetrace's own export of the run with one attribute, `onetrace.console.check`, the console's result for it. OTLP over HTTP, JSON with the standard library or protobuf with the new `[otlp]` extra; https, or http only on this machine. A header's value is read from a variable or the keychain (where the setup page stores a value typed into it), and is never written to a file, drawn or logged. A queue on disk, tried again on a network error, a 429 or a 5xx, outlives a restart and never slows a delivery. The gear's row says how many destinations are on, with its dot where one has stopped working. A trace is a view of a record, never evidence: nothing a destination answers is used.
- **Runs, one page of runs across pipelines, with filters.** The sidebar's Runs opens `/runs`, drawn as asked from the run index: filters for the pipeline, whether the records agree, the verdict against the reference, the verifier's verdict and the record's start, each a term of the search (`pipeline:`, and the new `agree:`, `word:`, `after:` and `before:`), which a filter writes into the search box. The runs list's words, newest first, 50 runs a page, with how many of the runs listed the verifier FAILs and the filter that lists them. Every run stored is still listed, sealed, at `executions-all.html`, which links the new page. A static export writes it once, every run on one page, its filters named with the line that they need a running console. Each run's row has a Steps column, one mark a step in recorded order, read from its receipts: it ran, its last attempt failed with an error, it was retried, it declined by its own rule, or it was not reached, each mark its own shape, with the steps that did not simply run named in the row's words. Each run's start has a timing bar, its length the run's duration on one scale for the page, the page's longest run, which the page states; split by step where the receipts' times read, and "no recorded times", with no bar, where they don't. A duration under a second is said in milliseconds. The marks and times are kept when a run is checked, so the list reads no receipt; a run checked before is derived again at start-up. With one pipeline chosen, a line above the table asks for a time and posts the first-run-to-leave page's own form, and each run's start links into it; with none, it says to choose a pipeline. With one pipeline chosen, the pipeline page's picker of two of its runs is drawn under the filters, posting Compare as it does there (the visitor's picker on a public console, the local picker on a local one), with the pairs already compared listed first, each opening at once. A static export draws neither.
- **Investigate: a comparison's pages, titled with the pair, as tabs.** A comparison's pages keep their addresses and are titled "Investigate · <baseline> → <candidate>", where each was "Diff". One row of tabs links them, with no script: What changed (`diff/<key>.html`), Proof, the text diff where the comparison has one shown, and Authorization (`diff/<key>-authorization.html`, new): both runs' gated steps side by side, one row a step, the first difference's step first, each run's decisions, permit and outcome as its record holds them. Where neither run gates a step or cites a decision, the tab says so, and it is never counted as a pass. It reads each record's own rows, so it is the same with the onedoor extension off. A run's Authorization page is likewise its third tab, beside its two views, at its same address. A run page's "What changed?" moves to the top, under the run's head, above the case; a held comparison opens as Investigate, with its short answer. Under its head, a comparison of two runs of one pipeline links to that pipeline's picker on the Runs page ("Compare another pair"); a static export takes it out. On the public demo, "Busy, try again" keeps its `Retry-After` and links back to the picker with both runs still chosen. On a local console, a press that waits also puts its busy words in a polite live region beside it, which a screen reader says at once. On the Runs page and on a comparison's What changed tab, the first focusable item is a skip link ("Skip to the runs", "Skip to the first difference"); at 760 px and below, a page's row of tabs stays one row, scrolling sideways in its own labelled region.
- **Re-runs and checks' runs, shown as what they are.** A run onetrace re-ran (`onetrace reproduce`, a twin, a counterfactual, or the run a check of `reproduce` produced) is labelled as onetrace-verify says it, "<kind> of <run>", with its kind's runs and step: on its row on the Runs page and on its head, each run linked where this console holds it. A check's own run (`onetrace check`) is labelled "a check's run", with its verb. Neither is offered as a reference: such a run can't be marked a benchmark, its page says why, and it is never one of a benchmark's repeats. Kept when the run is checked; a run checked before is derived again at start-up. Where onetrace-verify FAILs a run's `re-run mark`, nothing is drawn from it.
- **Each step's effect label.** Where a step's receipt records its effect (`effect_label`: read, write or unknown, and its basis: declared on the stage, a model call, an HTTP method, not classified, or put in by a check or a counterfactual), its page has an Effect section with the value and basis in the record's words, and what a label is not; the Runs page's Steps column names each value with its steps. A step with no label gets none, never "read", and a label onetrace-verify FAILs is not drawn from. A re-run stopped before a step labelled write already says so in its ending, on its head and in the Closed column.
- **What a stored check came back with.** On the head of each run a stored `onetrace check` names as its baseline or candidate, by its chain head: "confirmed by a check", "not supported by its check" or "the check did not run: <reason>", in onetrace's words, the check's own run linked, with what neither word is. On the check's own run: its verb, the runs it names (each linked where held), the step it started from, what it predicted and what came back.
- **The configuration comparison shows kept values.** Where both steps kept their configuration (`config_kept`, the file under `config/`, its bytes matching its recorded digest and onetrace-verify failing neither of its rows), a run's configuration against its pipeline's reference lists each key with both values, after the fingerprint. A key a step kept in part left out reads "not recorded", never "same". Nothing is drawn from a file that doesn't match, or where either step kept none.
- **How a model call ended, and a self-hosted call's engine.** Above a model-call record's fields on its step's page, a record in `model-call-record/1.1` says how the request ended, from its `output.finish`: its value where observed ("stop", "stop-string"), else its state and the reason it gives ("not observed: the call failed after post"). Where the record observes its engine as `vllm`, it names the engine's `model_runner`, `engine_core` and `executor`, each where recorded. A record that holds neither, or a record in 1.0, gets nothing.
- **The frame folds on a narrow screen.** Below 600 px the frame is one bar: the brand, the settings button on a local console, the demo's banner folded to its own first sentence, and a Menu button; each opens on a press, the banner whole and the links and footer under the bar, and closes on Escape or a press outside. They are the browser's own popovers, with no script, so a public console and a static export fold the same. No link or word of the frame is lost, the skip link stays first, and nothing moves on its own. At 600 px and above the frame is as it was. Below 600 px a page's title is a size smaller, and the page keeps 16 px each side. Tables stack as cards below 1024 px, where before they stacked below 761 px, so they fit beside the navigation at tablet widths. Below 600 px the Runs page's rows show each run's start, whether its records agree and its verdict; its other columns, and the timing bar, are left out at that width. On a comparison's page the short answer now ends within the first 900 px at 390 px too.
- **Each run against the first, on the Runs page.** With one pipeline chosen, the Runs page has a column "Against the first run": each run of the pipeline against the first run this console received of it, oldest first, as `onetrace drift` reports it, one mark a step drawn as the Steps column draws its marks, each its own shape, with the command's own line ("against 1: diverged, first difference b"). The first run to leave the first is marked, and a line counts how the runs listed read: diverged, identical, refused or could not check, and not compared, a refused comparison never counted as no drift. A run or a step the report does not reach reads "not compared": unknown, never as no drift. A public console draws only the reports it keeps; a local one makes a pipeline's report when it builds its run index, as its drift page does.
- **Search engines index a public console's Overview only.** Every other page a public console serves, and every page of a static export, carries `noindex`; the Overview names its canonical address where the deploy gives the console its own (`ONETRACE_CONSOLE_PUBLIC_URL`), and `/robots.txt` lets search engines crawl so they read it. The hosted demo's run pages take new addresses with each build: the old addresses already reported as not found drop out of search over time, and nothing is redirected, as those runs no longer exist. A console on this machine is unchanged.
- **Teams: every run in one team from the moment it arrives, each team's own pages, and a switcher.** With `teams` in the configuration file, each team named with how people join it (`role_claim`, an app role's value in the Entra ID token, or `scim_group`, an Entra ID group SCIM provisions), every run has exactly one team, and nothing the uploader writes chooses it. A delivered run takes the team of the ingester token that delivered it, each token bound to one team when it is made (`onetrace-console token create <principal> --team <team>`); a folder console's runs take its `folder_team`. `onetrace-console run assign --unassigned <team>` gives a team to the runs a store held before teams, and `run assign <run key> <team>` moves one run, its old address leading to the new one for those who can see it there. It does not read a team from anything in a run, and a run's key does not show its team. Teams need sign-in through Entra ID: a public console has none, and the console's own accounts cannot be in one. The pages are drawn once for each team, from that team's runs, its comparisons and what is kept about them alone, beside the all-teams set. A person reads their first team's pages at `/` and each of their teams' at `/t/<team>/`; an admin reads the all-teams set at `/`. Another team's page, run or comparison answers as one that does not exist (`404`), the same answer a key no team holds gets. The footer names the team a page is of and links to the person's other teams, an admin's ending with "All teams"; they are plain links, with no script, and list only teams the person is in. A person in no team gets one page, whatever they ask for: "You are in no team. Ask your administrator to add you." Without SCIM a person's teams are the app roles their ID token held at sign-in, so a change in Entra ID reaches them at their next sign-in; with SCIM they are read from its Groups on every request, and an app role grants no team. With sign-in off, teams scope nothing: this machine's user reads every team, and the console says so at every start.
- **SCIM provisioning from Microsoft Entra ID.** With `scim.enabled`, beside sign-in through Entra ID, the console is a SCIM 2.0 service provider at `/scim/v2`: discovery (`/ServiceProviderConfig`, `/Schemas`, `/ResourceTypes`), Users (listed with a `filter` of `eq` on `userName` or `externalId`, created, read, replaced, patched and deleted) and Groups (the same, their `filter` of `eq` on `displayName` or `externalId`). Of a User it keeps the console's id, `externalId` (the person's Entra ID object id), `userName`, `displayName`, `active` and the work e-mail; every other attribute is accepted and dropped. Entra ID calls it with a token made on the console's machine (`onetrace-console scim token create [--days <n>]`, 90 days unless `--days` says otherwise, up to `scim.token_max_days`, which is 180 by default and 365 at most; printed once and kept as its hash; at most two live; `scim token revoke <id>`), read from `Authorization: Bearer` alone; `scim.allowed_sources` limits the addresses that reach it. With `scim.required_for_sign_in`, on by default, an Entra ID sign-in is admitted only for exactly one active User with that object id in the configured tenant, checked on every request: when SCIM deactivates or deletes a person, their sessions end at their next request. On the machine, `scim user activate <externalId>` sets a User active again, and `scim enforcement off` admits sign-ins on their app roles alone, with no team from SCIM, said at every start until `scim enforcement on`. It does not write to Entra ID, and `/Me`, `/.search` and `/Bulk` answer `501`. A public console, a console in local mode, and one with sign-in off or with its own accounts refuse to start with SCIM on.
- **The audit log.** With `audit.enabled`, who did what to which run, team or person is kept in `<store_root>/audit_log/`: one line of JSON per entry, each holding the sha256 of the one before, append-only, in numbered segments. Every append also writes the newest entry's digest to `audit.head_location`, a file on another volume than the store's. Recorded: sign-ins, refused sign-ins, sign-outs and ended sessions; accounts made; tokens made and revoked; a tokenizer removed; expectations checked; SCIM's writes and tokens, and its enforcement turned off and on; runs uploaded and assigned; settings, teams and trace forwarding changed; explanations sent and completed; checkpoints and exports. `onetrace-console audit verify <folder>` checks the chain, `HEAD.json`, a checkpoint and the digests written off the volume, and prints a line per check; it is also `audit_verify.py`, one file that runs on Python 3.10 or later with nothing installed. `audit checkpoint` records the head as an entry, and `audit export <new folder>` copies the log with the verifier and a `SHA256SUMS`. When an append fails the action is refused, except one that removes access, which is applied, said, and recorded by the next append that succeeds. Reading a page is not recorded, and nothing is ever removed from the log (see Known gaps). A cut or rewritten tail shows only against the digests kept on the other volume or a checkpoint kept elsewhere.
- **Admin pages for people, teams and the audit log.** An admin's `/admin/people`, `/admin/teams` and `/admin/audit`, each drawn when it is asked for, from no run. People: SCIM's Users, each with `userName`, `displayName`, work e-mail, `externalId` and whether active, an `externalId` not shaped like an Entra ID object id flagged; the SCIM tokens and when each expires, warned from 14 days before; the requests refused from outside `scim.allowed_sources`; the values dropped beside a removal, and the writes refused that would have removed access. Teams: each team with its `scim_group` and `role_claim`, the Groups no team names, and the teams that name no provisioned Group. Audit: whether the log is on, its last entry and head, its second location, and the actions not recorded since an append last failed. Each page says at its top when SCIM's enforcement of sign-in is off and since when, and when the audit log is failing. They change nothing: people and Groups are changed in Entra ID, teams in the configuration file, and tokens and SCIM's enforcement on the console's machine. With the console's own accounts every session is a viewer, so no one reads them.
- **Teams' start-up rules.** A console that would scope or record access wrongly refuses to start, and says why and its fix. With teams: under the console's own accounts; with no live ingester token (but a folder console); with a live token bound to no team, or to a team the configuration does not hold, each named by its id; holding a run with no team, or with a team the configuration does not hold, with how many and `run assign` to fix it; and a folder console with no `folder_team`. With teams or SCIM, with `audit.enabled` false. With the audit log on, with no `audit.head_location`, its folder missing, or on the store's volume. With SCIM, on a public console, in local mode, with sign-in off, or with the console's own accounts; a public console with teams is a configuration error. Teams with sign-in off, and SCIM's enforcement off, start, with a warning at every start. The rules are checked at start only, and none of them repairs a store: each says the command or the setting that does.

### Changed

- **The run index is `onetrace-console-run-index/0.3`.** The index the runs search reads gains each step's kind and agent, and the run's agent, for the search's new `kind:` and `agent:` terms (`kind:tool-call`, `agent:triage`), each step's store writes (the store, the key's digest, the version and the digest), from which a step's page lists the other runs that wrote what it read, and each run's origin, the run its request started at, from which `origin-<run id>.html` lists every run from one request. A local console whose index is in an earlier format writes it again in the new format when it next draws its pages. A public build whose index an earlier build wrote says so on its search page and refuses the search: build it again with this version. `store_read` reads 0.3 only.
- **The hosted demo no longer records the P10 pair a second time beside the kept runs, so it shows four runs and one comparison fewer.**
- **onetrace 0.9.0 and onetrace-verify 0.9.0.** The console installs them, pinned by hash from PyPI, so `pip install onetrace onetrace-console onetrace-explain onetrace-auto` installs onetrace 0.9.0, onetrace-explain 0.3.2 and onetrace-auto 0.9.0 into one environment. onetrace-explain 0.3.1 and earlier take no onetrace 0.9, so both readmes, the Explain panel and the Set up Explain page give `pip install "onetrace-explain[keyring]>=0.3.2"`.

### Fixed

- **A request whose handling fails is answered, never dropped.** Any error the console did not catch while answering a request gets a 500: a browser asking for a page meets the console's page for it, and any other client the 500 line, each with a short reference. The full error, with the request's method and path (never its query), goes only to the console's own log under that reference: on a public console as its one JSON error line, which now carries `reference`, `method` and `path`. No traceback, file path or exception text reaches the answer. Until now a GET whose handling failed closed the connection with no answer. A failure after the answer has started is logged, and the connection closed.

- **"Sign in with Microsoft" works in Chrome, Edge and other Chromium-based browsers.** In 0.8.0 the button did nothing there. It was a form, and every response the console sends carries a Content-Security-Policy with `form-action 'self'`; a Chromium-based browser applies that to the redirect a form is answered with, here the one to Microsoft's sign-in page, so it blocked the sign-in and said so only in its developer console. The sign-in button, a refused sign-in's "Start again" and the signed-out page's "Sign out of Microsoft too" are now links drawn as buttons, and the policy is unchanged. Firefox and Safari were not tested. 0.8.0 gets no release of its own for this.

### Security

- **Forwarding reads only the variables made for it.** A destination's key comes from a variable whose name starts with `ONETRACE_FORWARD_`, or from the keychain; a destination naming any other variable is refused when it is set, and such a variable is never read to send. An admin could otherwise have sent any variable of the console's environment, the sign-in's client secret among them, to an address of their own. The setup page says so.

### Known gaps

- The audit log has no `audit prune` and no `audit.keep_days` yet: it is kept whole, every segment, until a release builds them.
- A change of `audit.head_location` is not recorded as an event of its own yet.

## [0.8.0] - 2026-11-16

- **A signed-in write from another origin is refused.** With sign-in on, a state-changing request carried by a session cookie whose `Origin` header, or else its `Referer`, names another origin than the console's own gets `403`, before its body is read. The console's own origin is `sign_in.public_url` where it is set (behind a TLS-terminating proxy, the address your browser opens), else the request's own scheme and `Host`. A request with neither header goes on to the CSRF check, as before; an ingester's bearer-token request is not checked by origin.
- **Sessions per account.** `sign_in.max_sessions_per_account` (default 3) bounds an account's live sessions: a sign-in beyond it ends that account's oldest. `onetrace-console admin sessions end <account>` ends all of an account's sessions, a running console's too. A cookie whose session is ended gets the sign-in page.
- **The sign-in limit behind a proxy.** `sign_in.trusted_proxies` (addresses and CIDR ranges, empty by default) names the proxies in front of the console. Only where a request comes from one of them, the per-client sign-in limit counts the rightmost `X-Forwarded-For` entry that is not one of them, so a client can't choose its own address by writing the header's left; otherwise it counts the connection's own address, as before. `OPERATOR_README.md` says how to set it behind the TLS-terminating proxy it documents.
- **The settings row names the model again.** Where Explain's configuration keeps its key in the keychain and a key is stored, the menu's Explain row reads "Explain: <model> (<provider>), key stored", as the row for a key in a variable names them. "Explain: no key stored" and "Explain: the keychain can't be read (<its type>)" are unchanged.
- **Explain uses only its own environment's onetrace-explain.** The console looks for `onetrace-explain` in its own Python's scripts folder and beside that Python, and no longer falls back to one found on `PATH`. Where neither place holds it, the Explain panel says so and gives the install line for this environment, the Python this console runs from quoted as this machine's shells take it.
- **A tokenizer zip with two files of one name is refused, naming both.** A zip's members are taken by their file name, a folder's name left off, as 0.7.0 says; where two members have the same file name, the refusal names both as the zip holds them: "the zip holds two files named tokenizer.json: 'a/tokenizer.json' and 'b/tokenizer.json'".
- **An unrecorded gap says what would include the run.** On the first-run-to-leave page, a gap whose records could not be checked and whose reason is not recorded reads "The reason is not recorded. It is included once a check of its records runs.", as every other gap says what would include it.
- **The skin's tokens are a module of their own.** The viewer reads the onetrace Console Skin's token block from `viewer/skin_tokens.py`, byte for byte the block it read from the vendored skin note before, and checks its sha256 as before; every page's stylesheet is unchanged. The note no longer ships in the wheel or the sdist.
- **A run's Authorization page lists its gated steps.** Where a run declares a gated step or cites a decision, its Authorization page has one row per gated step, from the record as onetrace 0.5 to 0.7 writes it: the step, its decision references, its decisions as recorded in call order, the permit if any, and the step's outcome as recorded, with onetrace-verify's own words where it read the step as acting on a decision that did not permit it; below, the verifier's `decisions:` rows. The page says it shows what the record holds, not whether a decision was right. It is a viewer page on a local and a public console, and read-only in a static export. A run with no gated step reads "No records", as before.
- **A stranger's guesses can't keep an account's owner out.** A right password sets a device cookie (`onetrace_device`, 90 days, under a key kept beside the accounts). An attempt carrying a valid one for the account it names counts only in that browser's window, 5 wrong in 900 s. Any other attempt counts in its (account, address) pair's window, 5 in 900 s, and in the account's ceiling over all addresses, 100 in 3600 s. A right password resets the pair and the browser, never the ceiling. The numbers are the new `sign_in` settings `rate_limit_max_attempts_per_device`, `rate_limit_max_attempts_per_pair`, `rate_limit_pair_window_seconds` and `rate_limit_account_window_seconds`, and `rate_limit_max_attempts_per_account`, whose default is now 100. While an account is at its ceiling, a new browser reads "too many sign-in attempts for this account from new browsers; sign in from a browser you have used before, or ask an admin", in the same words and status for a name with no account. `onetrace-console admin unlock <account>` clears the ceiling, and `onetrace-console admin device-key rotate` ends every device cookie.
- **A run folder's `.lock` is read for what it names.** A `.lock` naming a process on this host that is gone is the recorder's, left by a run stopped without closing: the folder is loaded without it, and the run reads "not closed". One naming a live process on this host is skipped, as before. An empty `.lock`, as every onetrace before 0.9 writes it, or one naming another host, lists the folder on the Runs page under "Locked run folders": "locked: still recording, or stopped without closing", or "locked: recording on another host, or stopped there without closing". Where a folder is watched, a local console offers "Load as not closed" beside an empty one; a public console only lists it.
- **OPERATOR_README's configuration example holds every key.** The example shows every key the console reads, each at its default but the container's store root, and the table beside it says what each one means, `extensions`, the decision-export limits, `tsa_cert` and `tsa_roots`, Compare's seven keys and `tracing` among them.
- **L3 at the first difference, and model-call records in 1.1.** A step's model-call records in `model-call-record/1.1`, which onetrace 0.7 writes for a call captured at L1, L2 or L3, are read as 1.0's are, held to the installed onetrace's own rules; a hosted capture's steps file, which holds text, draws no timeline of ids. Where both runs' model calls at a comparison's first differing step kept an L3 capture, the page gives the first token whose logits-row digest differs, the first whose chosen token differs, and how many positions before it had a changed row and the same token, with the capture as recorded: level, digest method, model runner, batch-invariant mode. Only delivered tokens are compared; the surplus is shown, never compared. One run at L3 and the other not, or two digest methods: "not comparable", and why. Unless both runs' records verify: "couldn't check". With batch-invariant mode off, the page says a changed digest can come from how requests were batched, not from the model. A digest difference is not a verdict and changes none.
- **L2 at the first difference.** Where both runs' model calls kept an L2 capture (self-hosted ids, L3 with them, or the hosted form), at the first token whose choice differs the comparison's page says whether each run's token is among the other's top-k there and its rank, or that it is not, with k as recorded, beside the L3 reading where there is one. A self-hosted call shows ids and ranks: the console loads no vocabulary. A hosted call, on a local console, shows the candidates' text, labelled "model-generated, as the provider returned it". A public console shows ranks only, and text or ids only for the demo's own example data, labelled so. The capture as recorded sits beside it: level, k, log-probabilities and the sampling parameters; where sampling was not greedy, a token outside the other run's top-k can come from sampling alone. Mixed levels or a differing k: not comparable. Where a run kept no steps file, the section says so and shows no candidate or rank. A rank shows how the candidates were ordered, not why one was chosen, and changes no verdict.
- **Close calls on a model step.** On a model step whose record carries L2 with log-probabilities (the hosted form), the step's page flags the positions where the chosen token's lead over the runner-up is at most `close_call_margin`, a new setting in nats (default 1.0, above zero), and shows the first such position and a count. Without log-probabilities, as a self-hosted capture holds ids only: "no log-probabilities recorded"; without L2, nothing. The words are a fact of the capture, labelled model-generated, under the same text rules as L2's: no real run's text on a public console. A close call is not an error, and a wide margin is not correctness.
- **The capture store.** `onetrace-console demo --public --captures` builds and serves a small store of its own, beside the demo: three runs of the demo's agent whose self-hosted model call is captured at L3 (a logits-row digest per token, with the top-k), example data constructed through onetrace's own writer, no model called. A baseline; a run whose logits row changes before its chosen token; one with batch-invariant mode off; the baseline compared with each. Its comparison pages show the model's rows and choices at the first difference, and its runs' ids show as the builder's own example data, labelled so. With `--build <folder>` it builds into a folder and exits, as the public demo does. The demo's own runs, counts and comparisons are unchanged.
- **Upgrading no longer shows the previous release's demo:** each version builds its own demo folder, and an older one is named at start-up, never used.
- **One button style.** Every button the console draws is one of three styles, from the theme's tokens in both themes: primary for a form's main action (Sign in, Save, Search, Compare, Find the first run to leave, Check, Use this tokenizer, Confirm and turn on, Explain, Send), secondary for every other press, and destructive for a removal (the stored key's Remove, a tokenizer's Remove). Each has a hover state, a visible focus outline and a disabled state, and its text reads at 4.5:1 or more on its own background in both themes, disabled too. Before, most were the browser's own grey buttons, grey on grey in the dark theme.
- **One key field on Set up Explain.** With a key stored, the model form shows no key field and its Save keeps the stored key, saying so beside the button; the key section below has New key and Replace in one row, and Remove on its own row under "Remove the stored key". With no key stored, the model form keeps its key field, and a locked keychain or none reads as before: the page has one key field, or none.
- **Remove asks first.** The stored key's Remove on Set up Explain leads to a confirmation page, "Remove the key stored for <provider> at <address>? Explain will need a key again before it can send.", with Remove and Cancel. The keychain changes only on that page's own press, which carries its single-use confirmation token (and, with sign-in on, the session's CSRF token); a press without it is refused. Cancel goes back to the page. No script and no browser dialog.
- **Fields follow the theme.** Inputs, selects and text areas take their background, text and edge from the theme's tokens in both themes, with a visible focus outline; a placeholder, such as Set up Explain's address hint, reads at 4.5:1 or more against its field. Before, they were the browser's own dark grey in the dark theme, the placeholder grey on grey.
- **A press counts once.** A second Send of a comparison while its send runs is answered with that run, and sends nothing; a second Compare of a pair while it is compared waits and is answered with the same comparison; a second confirm of Remove says "Nothing to remove: the key was removed already.", without an error.
- **Buttons show that they're working.** On a local console, a press of a button that starts work (Explain's presses, Save, Replace, Remove and its confirmation, Compare, Find, Search, Check against an expectations file, Use a tokenizer, the neighbours setup's presses, Sign in, the benchmark mark, Load as not closed) disables it at once, with `aria-busy`, its label the work in progress ("Sending…", "Comparing…") and a small spinner, still where the system asks for reduced motion; the other buttons of its form wait with it. Where nothing hands over to a progress view, after 5 s a line says what it waits for and for how long. An error answer brings the button back with its own label; Back leaves none busy. Without script the forms post as before; a public console is unchanged.
- **The Tokenizers page leads somewhere.** It lists every model step whose record states a tokenizer.digest no kept or configured tokenizer matches, grouped by digest (short, and whole in a fold), with the number of steps and a link to each step's page, where the picker is: the first 20 per digest, then "and N more"; or, where none asks, says so. A digest the demo's builder constructed is said to be example data, on the page and on its step, with no picker; where the tokenizers package isn't importable, both say so with the install line for the console's Python, and no picker is offered. A record that declares its tokenizer.digest, rather than observing it, is read as stating it: before, it read as stating none.
- **A model at an IPv6 address.** Where Explain's configuration names a model at an IPv6 address (`http://[::1]:<port>/v1`, a model server on this machine among them), the comparison's Explain panel and the settings menu are drawn, naming the address as onetrace-explain does; they raised before.
- **Explain in one press where you have already agreed.** Explain prepares the packet and, where onetrace-explain has sent every kind of item in it to that address before, or the model is on this machine (127.0.0.1, localhost, ::1), sends it in the same press: the line says "Sending to <address>…". It still stops first, with Show the packet and "Send to <address>", where a kind of item is new to the address, a newly ticked "include the kept text" among them. "Always stop before sending", on Set up Explain and off by default, stops before every send; the settings menu says so where it is on. Nothing is sent without a press of Explain.
- **Mark as benchmark answers sooner.** Drawing the pages that list runs reads each run's verdict, its line and the store's incidents once, where it read them again for every table, and a mark, or its undo, draws only the pages it changes (its pipeline's runs and pages, the lists that hold them, the monitor), where it drew every page of the store: on the demo store a mark answers in about a quarter of the time it took.
- **Small actions answer in place.** On Set up Explain, Save, Replace and "Always stop before sending" update only their own section, with the console's answer: the page doesn't move, focus stays on the button pressed, and a status line in the section says what happened, read out by a screen reader. Mark as benchmark and its undo likewise replace the run page's Benchmark section, saying "Marked as benchmark." or "The benchmark mark is removed.". So do neighbours' Turn off (its setup page's section for the setting, saying neighbours are off) and the Tokenizers page's Remove and a step's "Use this tokenizer" (their own section, saying the tokenizer is kept or removed). Without script each form posts as before, and the answer opens at the section it changed.
- **The demo and the capture store link to each other.** Hosted as two apps, the demo's comparisons page has one line, "Token-level examples (L2 and L3): <the capture store's address>", and the capture store's Overview one line back to the demo. Each address is the deploy's own setting (`ONETRACE_CONSOLE_CAPTURES_URL` on the demo's app, `ONETRACE_CONSOLE_DEMO_URL` on the capture store's), added as a public console serves the page; unset, or not an http(s) address, no line is drawn.
- **The hosted demo's runs keep their inputs.** The kept runs the hosted demo serves (`deploy/fly/kept/`) are recorded again with every pipeline keeping its inputs, so a run's page shows its input's text, labelled as the example data it is, and P10's agent runs hold their model-call records in model-call-record/1.0, so they are checked and get their verdicts. The four kept explanations (P1, P5, P8, P9) are made again on the new runs; P9's is now of the baseline against the firmware change. The public site's two links to P1's comparison, by the names earlier consoles gave it, still open it: `site_links.txt` names the two runs each showed.
- **Sign-in through Microsoft Entra ID: its settings.** `sign_in.method` is `local` (the console's own accounts, as before) or `oidc`, one at a time. With `oidc`, `sign_in.oidc` names the directory (tenant) id and the application (client) id, each a GUID, and exactly one client credential: a PEM file holding the registration's certificate and its private key (`client_certificate`, preferred) or the name of the environment variable that holds a client secret (`client_secret_env`); `session_max_hours` defaults to 8. The issuer is derived from the tenant id, and `common`, `organizations` and `consumers` are refused; the redirect URI is `sign_in.public_url` with `/signin/oidc/callback`, so `oidc` needs `public_url`. A secret written in the file is refused, and no message quotes a value from `sign_in.oidc`. The credential is read at start, before anything is drawn, and a file or variable it can't use is refused by name, never by what it holds. A public console refuses `oidc` at start, saying why.
- **PyJWT 2.15.1.** The console installs PyJWT 2.15.1 from PyPI, pinned by the hashes of its wheel and its sdist in `requirements.lock`, to check the ID token of a sign-in through Microsoft Entra ID. On Python 3.11 and later it needs nothing but `cryptography`, which the lock already pins (50.0.1), so the console gains one package. It is imported only where `sign_in.method` is `oidc`.
- **Sign-in through Microsoft Entra ID: what the console asks Entra for.** Only the configured issuer's discovery document, its signing keys and its token endpoint, each with a 10-second limit and a bound on the answer's size, through the standard proxy variables (`https_proxy`, `no_proxy`), with no redirect followed. An endpoint the discovery document places on another address than the issuer's is refused before it is called, as is a document naming another issuer. The keys are kept; an unknown key id fetches them again, at most once a minute. A refusal from the token endpoint is said by its error code alone.
- **Sign-in through Microsoft Entra ID: the ID token's checks.** Its signature, RS256 only, against the key the issuer publishes for its key id: `alg` `none` and every HMAC are refused before a key is looked up, so the issuer's public key is never taken as a secret. Its claims: `iss` exactly the configured issuer, `aud` the client id, `tid` the tenant id, `exp`, `nbf` and `iat` within five minutes of the console's clock, `nonce` the one this sign-in asked for, and `oid` present. A refusal says which check failed in plain words, never a token, a code or a claim's value.
- **Sign-in through Microsoft Entra ID: who, and which role.** An account is keyed by its tenant id and object id, never the email or `preferred_username`, which can change; the name is shown for display only. The role comes from the `roles` claim alone, the app roles `onetrace.viewer`, `onetrace.investigator` and `onetrace.admin`, the highest assigned taking effect, read at each sign-in. With no role, there is no sign-in: "Your organisation hasn't given you a role in onetrace. Ask your administrator." A session ends at the ID token's expiry, `session_max_hours` or 30 minutes idle (`sign_in.session_idle_timeout_seconds`), whichever comes first. Signing out ends the console's session and offers Entra's own sign-out. A local account's session is a viewer, as before.
- **Sign-in through Microsoft Entra ID: what each role may do.** Every route declares the role it needs, and one with no row is refused. A viewer reads runs and comparisons; an investigator also starts a comparison and its text diff's Show more, Explain's presses, Mark as benchmark, a check against an expectations file, the tokenizer upload, a run's Load as not closed and the bisect form; an admin also has the settings (Set up Explain and its Save, the neighbours setup and Turn on or off, a tokenizer's Remove). The delivery routes (`POST /v1/runs`, `POST /v1/decisions`) take an ingester's bearer token and refuse every session. With local sign-in, each route needs what it needed before.
- **Sign in through Microsoft Entra ID.** With `sign_in.method` `oidc`, the sign-in page has one button, Sign in with Microsoft, and local sign-in is off. The console uses the authorization code flow with PKCE (S256); `state` and `nonce` are made per sign-in, kept by the console and bound to the browser by a cookie (`HttpOnly`, `Secure` where cookies are, `SameSite=Lax`) that lasts ten minutes, each used once, and the code comes back in the query (`response_mode=query`), never a fragment. A callback without the browser's cookie, with a missing, mismatched or replayed `state`, after ten minutes, or whose code Entra refuses (a PKCE verifier that doesn't match, a code used twice) is refused with a page that says why and offers Start again. After sign-in, the browser returns only to the same-origin path it asked for before signing in. The callback's query is left out of the console's request log line.
- **OPERATOR_README says how to set up sign-in through Microsoft Entra ID.** A section of its own: the app registration (one tenant, the redirect URI, the three app roles in the manifest, assigning groups to roles, a certificate credential), the configuration keys, what each role may do, and what the console does not claim: it trusts Entra for who someone is; a role removed in Entra takes effect at the next sign-in, within `session_max_hours`, until SCIM; Entra's audit log is the record of sign-ins; every role reads every run. "Nothing leaves the container" names the calls to the tenant's sign-in endpoints as the one exception you configure.
- **Sign out, in the settings menu.** Anyone signed in, with a local account or through Microsoft Entra ID, finds Sign out at the end of the settings menu. It is a plain form, so it works without script, and its press shows that it is working. After it comes the sign-in page; through Entra ID, the page that offers Microsoft's own sign-out. A second press does nothing more. With no session, and on a public console, there is none.
- **The sign-in page follows the theme.** The local accounts' sign-in page takes the theme you chose (it showed dark in the light theme) and the page's column, as every other page does; its form is unchanged.
- **Runs recorded by onetrace 0.8 open.** The console takes format 0.5 beside the earlier formats and checks it with the pinned onetrace-verify: such a run is stored, checked, compared and exported as a 0.4 run is, a closed run's check runs again with every required stage asked for, and "Check against an expectations file" is offered on it. A run a later process recovered, its last receipt of kind `close-recovered`, reads as onetrace's own verbs read it, with the check's own row about it.
- **What a format 0.5 run's records do not show, as the check says it.** The lines onetrace-verify 0.8 writes after its summary on what a section's members do not show are read, each held to the check's own `--json`, and shown as the verifier writes them.
- **onetrace 0.8.0 and onetrace-verify 0.8.0.** The console installs them, pinned by hash, so `pip install onetrace onetrace-console onetrace-explain onetrace-auto` installs onetrace 0.8.0, onetrace-explain 0.3.1 and onetrace-auto 0.8.0 into one environment.
- **A step's model-call record in 1.1 opens on its page.** Console 0.7.0 refused a `model-call-record/1.1` record on a step's page, and that is the form onetrace 0.7.1 writes for any call captured at L1, L2 or L3. Console 0.8.0 reads it as it reads 1.0.
- **A declared tokenizer digest is read.** A model-call record whose `tokenizer.digest` onetrace writes as "declared, not observed" read as stating none, so its step offered no tokenizer to show its tokens as text. It is read now, as an observed one is.
- **The hosted views wait for onetrace.** The candidates' text at the first difference and close calls read the hosted form format 0.4 specifies, which no onetrace build writes yet: no run recorded from a hosted provider shows them today.
- **The README says where onedoor's decisions are shown, and PyPI's page links home.** A paragraph under the README's opening says that a run's Authorization page lists each gated step with the decisions the run recorded for it, read from the run's own files, and links [onedoor](https://oneproof.dev/onedoor/). The project's links on PyPI gain `Homepage`, https://oneproof.dev/, beside `Changelog`.
- **Three errors about a report of the wrong shape say what to do.** Where a verb report's page refuses a report of a shape the pinned SDK never writes, each of its three messages says what was found and now says to write the report again with the pinned SDK.

- **A public console starts sooner.** The hosted demo's start read its build record twice before it answered: once for its refusal of a store that is not as built, and once for the example inputs it may show. It now reads it once; a store that is not as built is still refused before anything is served. Measured on the hosted image: from start to the first answer, about 535 ms before and 335 ms after.
- **A decision whose delivery could not be read is drawn as that.** On the decisions extension's pages, a held decision row whose delivery could not be read raised an error; it is now drawn on its decision's page as "<its export and position>: delivery not readable", and the rest of the page as before. The extension is code that neither 0.7.0 nor 0.8.0 lets a console switch on.
- **A decision with no request id gets no link, and its row says so.** On the same pages, a decision whose rows name no request id raised an error where its row's link was built; its first cell now reads "no request id", with no link. The same extension, which no console of 0.7.0 or 0.8.0 switches on.
- **The test setup's wheel-cache fetch fills the cache.** `python tools/fetch_wheel_cache.py`, the step before running the tests from the repository, downloaded and checked onetrace-explain 0.3.0's wheel and then left it out of `.wheel-cache/`, so its own `--check` said the cache was not ready and every test that needs it refused. It keeps every wheel it checks now. The console's package is unchanged.
- **A sign-in just after ending an account's sessions stays signed in.** On Windows, whose clock ticks coarsely, a sign-in made just after `onetrace-console admin sessions end` could carry the same time the command wrote, and was signed out with the sessions it ended. The command now returns only once the clock has moved past that time; `admin unlock` does the same, so a second unlock straight after the first clears the sign-in limit again.
### Security

- **The watched folder's state was answered to anyone, on a folder console with a configuration file.** From 0.1.1 to 0.7.0, `GET /v1/folder` was answered before any sign-in was asked for, wherever a folder was watched. A folder console started with a configuration file (`ONETRACE_CONSOLE_CONFIG` set, with `onetrace-console <runs folder>`) runs with sign-in on, and it answered that request, with no session, to anyone who could reach it: the watched folder's path on the server, the names of runs that changed after they were taken in, how many runs it had taken in, and its last 20 error lines. A console in local mode, with no configuration file, answered it only on its own loopback address and behind its local guard, as it still does. 0.8.0 answers it after the role check, as a viewer's route, with local sign-in and with Entra ID. If you ran a folder console with a configuration file on an address others could reach, treat those four as readable without sign-in for as long as it ran.
- **A request that failed was answered with the error's own words.** In 0.7.0 and earlier, a request that raised while it was being answered got a `500` holding the exception's type and message; on `POST /signin`, which needs no session, an error reading the accounts could name a path on the server. 0.8.0 answers a fixed sentence and a short reference, and writes the cause to the console's log under that reference.

### Known gaps

- The recipient confirmation's rows (onetrace 0.8's section J) are not on a run's Authorization page yet: the page keeps room for them, and onetrace-verify's own rows about a recipient confirmation show where the console shows a check's rows.
- The access log shows an edit to its entries, not a cut tail: entries cut from its end, with `HEAD.json` rewritten to match, read as a whole chain, its head being kept on the same volume. Console 0.9's audit log keeps its head outside the volume.

## [0.7.0] - 2026-11-09

- **The same release files on Windows as on Linux.** The build backend writes each file's mode as 0644, or 0755 where it may be run, the text setuptools writes in text mode (`PKG-INFO`, `setup.cfg` and the wheel's `METADATA`) with LF line ends, and each wheel member's creating system as Unix; so the sdist and the wheel built on Windows are the same bytes as those built on Linux. A Linux build's files are the same bytes as before.
- **The PowerShell install line quotes by PowerShell's rules.** On Windows, where the Python's path holds a character PowerShell treats specially (a space, `(`, `)`, `&`, `;`, `@`, `'`, `$` or a backtick), the neighbours page's "In PowerShell:" line quotes it as PowerShell reads it: in double quotes, or in single quotes with each single quote doubled where it holds `$`, a backtick or a double quote. The "In Command Prompt:" line is as before.
- **Runs recorded by onetrace 0.7 open.** The console takes format 0.4 beside the earlier formats, and checks it with the pinned onetrace-verify. The close receipt a 0.4 run ends with is not a step: the run's steps, its count of declared stages and what is missing read as the same run's would in format 0.3, and its completeness, as the receipts declare it, is the close receipt's. The check's rows about the close receipt are listed under "The close receipt", with a note beside its count of checks as each step has. Runs in earlier formats read as before.
- **onetrace 0.7.1 and onetrace-verify 0.7.1.** The console installs them, pinned by hash from PyPI, so `pip install onetrace onetrace-console onetrace-explain onetrace-auto` installs into one environment and `pip check` finds nothing to report. onetrace 0.7.1 records in format 0.4, which the console reads (above). A comparison names the SDK it ran with, now 0.7.1.
- **Runs recorded without configuration open.** A run onetrace-auto records shows on its page, under "Recorded without configuration", the libraries it hooked and their versions, the boundaries of what it saw, and each gap where a call went ahead unrecorded, each once, in the record's own words, with onetrace-verify's own `auto:` rows. Those rows are about the run as a whole, never about a step.
- **Whether a run closed, and how it ended.** A run's head, and a new "Closed" column in the runs list, say it in the words of onetrace-verify's own row about the close receipt: "closed: by" the close receipt's own `onetrace.ended_by` (`exit`, `unhandled exception: ValueError`, ...), or "not closed: the record ends at" its last step "and holds no close". A record with no close receipt cannot tell a run that was killed from one written before format 0.4, and either reads "not closed", never "finished". Stored runs are read again for it at start-up.
- **Step expectations.** A run's page lists each step's declared expectations (onetrace 0.7's `expect=`), one row each as onetrace-verify reads it: PASS, FAIL naming the value and the rule, or NOT-RUN with its reason; an expectation the check gives no row for reads NOT-RUN and says so. How many held is said on a line of its own, apart from the comparison's verdicts, and beside the rows: "An expectation that holds shows the declared rule held, not that the output was right." onetrace-verify reads a run with a failing expectation as not intact, and its page reads it as the verifier does.
- **Expectations declared after the run.** On a local console, a format 0.4 run's page has "Check against an expectations file": name an `onetrace-expectations/1` file on this machine (as `onetrace expect write` writes it, at most 1 MB), and the console checks the run against it with onetrace-verify's `--expectations`. Its rows, the file's seal and each entry's, are shown apart from the run's own expectations under "Expectations declared after the run", labelled "declared after the run", with how many held and the manual's words: an expectation declared after the run says nothing about what was expected when the run was made. What was checked is kept in the console's store, never in the record; naming another file replaces it. A public console and a static export have no press, and an export keeps what was kept, read-only.
- **A tokenizer from this machine.** Where a model step's token can't be shown as text and its record states a `tokenizer.digest`, a local console's step page has "Use a tokenizer from this machine": pick `tokenizer.json`, or a zip of the tokenizer's files. The console hashes the files as onetrace defines `tokenizer.digest` and keeps them only where that equals the record's, before writing anything, in the store's `tokenizers/<digest>/`; from then on it decodes with them as with a configured tokenizer. Settings has a "Tokenizers" row and page listing each kept tokenizer with Remove. The limits: a local console only (a public console has no picker and refuses the route), at most 100 MB, refused by its declared length before it is read; each zip member checked first (a member in a folder is taken by its file name; no path that climbs out, no link, no two of one name, at most 64 of them); and no network.
- **The rendered checks name a page view they stalled on.** `tools/layout_check.py` and `tools/explain_look_check.py` say each page view's step as they start it, and stop one that takes longer than `--view-timeout` seconds (300 by default). The summary line names the view, its page and width, and the step it waited on, at that limit or at the whole check's `--timeout`.
- **A sub-agent's run is not read as the step's input.** The line on what kind of thing differs, on a comparison and on the first-run-to-leave page, said an agent step's inputs already differed where the one input that differed was its link to the sub-agent run it started (`run:<its id>`), whose name and digest differ between any two runs. That link is no longer read as one of the step's own inputs; the short answer says where inside the sub-agent the runs part.
- **The first-run-to-leave page says its answer first.** Above everything, one sentence from the records: the first run to leave the reference, at which step and with which word, and the run before it, which reads as the reference, with their comparison linked. Where runs leave at more steps, the earliest run is named and the other steps counted; where none has left, "No run has left the reference."
- **The first-run-to-leave page says how to read it in plain words.** Runs in the order they were recorded, by the recorder's clock; each compared with the reference run, named; a run leaves the reference at the first step whose output, setting or input differs, and the same output, only slower, reads as the reference. The exact rule is kept, word for word, under "The exact rule".
- **The reference line is one line.** "The reference: sha256:…, made from <run>." shows the seal short in the sentence, its comma beside it, and the whole value in a fold after the line, so the sentence breaks only where the window's width ends it.
- **Each gap on the first-run-to-leave page gives its reason.** From the records, never a guess: the first of the kept check's rows, quoted whole, and how many more; a gap with no recorded reason says so. Its rows are the ones that left a run's records unsettled (a model-call record format onetrace-verify does not implement, say); where onetrace's verdict refused, its own reason; where no verdict is kept, that.
- **One "Find the first run to leave after" control.** The first-run-to-leave page has one plain GET form, "Find the first run to leave after: [time] [Find]", on the built page and on the page the console answers alike, in place of a link on every row; each run's recorded start is a link into it. It reads what is kept, and runs nothing.
- **Start-up progress on Windows PowerShell 5.1's console.** The console asks Windows for its console's virtual-terminal mode before the first progress line. Where the console does not take it, as Windows PowerShell 5.1's classic console may not, a count line is redrawn in place with a carriage return and spaces, and no escape code is written: no `←[K` after "checking runs: 49 of 54".
- **The Compare picker keeps each label with its select.** On a pipeline's page, "Baseline (run A)" and "Candidate (run B)" each sit above their own select as one field; the two fields are side by side where they fit and stacked where they don't, Compare at the selects' bottom edge (or below them, stacked), the selects one width. The local console's picker and the public console's alike.
- **The app's spans at a differing step, attribute by attribute.** On a comparison, "At step `<step>`: spans from your app's traces (the files under traces/)" (or the run's own export, where that is the source): for each span, one table, one row per attribute, attribute | baseline | candidate, so the values line up. The rows that differ come first, tinted, with "differs" in a column of their own; the rows that are the same are folded under "N attributes the same", which opens from the keyboard. Facts from the traces only.
- **Set up Explain in the console.** A local console's Set up Explain page has a form: the provider (`anthropic`, or `openai` for any OpenAI-compatible address, one on this machine too), the model's name, `base_url` (needed for `openai`) and the key, in a password field (none needed for a server on this machine). Save writes the `[model]` table of the file the page names (`ONETRACE_EXPLAIN_CONFIG`, else `~/.config/onetrace/explain.toml`), atomically, keeping every other line of the file as it was; with a key, the table says `key_source = "keyring"` and names no `key_env`, and the key is kept in this user's keychain, never in the file. The page then shows the `[model]` lines as written, never the key. The next Explain uses them, with no restart. A public console and a static export have no such form.
- **Whether a key is stored, with Replace and Remove.** The Set up Explain page says "A key is stored for this provider." or "No key stored." for the provider the file names, read from the keychain under onetrace-explain 0.3's own entry (service `onetrace-explain`, user `<provider>:<base_url>` or `<provider>:default`), with Replace and Remove where one is stored. A Save with no key where one is stored keeps reading it there. A locked keychain is said, and nothing is stored. The key is never read back into a page, a log, a run or an error.
- **No keychain, said plainly.** Where `keyring` is not importable in the Python the console runs from, or no keychain works for the user (a server with no desktop login), the Set up Explain page says so, gives `pip install "onetrace-explain[keyring]"` with that Python named (on Windows, a line for Command Prompt and one for PowerShell where either quotes it, as the neighbours page does), and keeps the variable `key_env` names as the way to give the key. The form then has no key field.
- **The settings menu reads the keychain.** Where Explain's configuration says `key_source = "keyring"`, the menu's Explain row reads "Explain: key stored" where a key is stored for the provider and address it names, "Explain: no key stored" where none is, and "Explain: the keychain can't be read (<its type>)" where the keychain is locked, keyring is missing or it finds no keychain; the last two put the dot on the gear.
- **Who can read the key, said on the page.** Where the key can be kept in the keychain, the Set up Explain page says: "The key is kept by your operating system's keychain, under this user's login. Anyone who can run code as this user can read it, as with an environment variable. The console stores no key."
- **onetrace-explain 0.3 with its keyring extra, beside the console.** `README.md`, `PYPI_DESCRIPTION.md` and the Set up Explain page give `pip install "onetrace-explain[keyring]>=0.3"` beside the console; the console depends on neither onetrace-explain nor keyring.
- **A key no request can carry is refused.** The Set up Explain form keeps no key holding a line end, another control character or a character outside ASCII (as a paste can carry), as onetrace-explain 0.3 sends none: Save and Replace say so, without the key, and nothing is stored or written.
- **Every demo pipeline keeps its inputs.** The demo's pipelines that kept no input (the refund-policy Q&A, the ticket triage, the pump maintenance, the fill-level inspection, the wheel-bolt torque check, the agent and its sub-agent) keep each input a step reads from outside the run, beside its digest, as a JSON string of its text, as the cold-chain release keeps its logger; an input read from an earlier step's output stays by digest. The support reply, the cold-chain release and the invoice match keep what they kept, and the reference demo's pipeline, the shipped example byte for byte, keeps nothing. A step's page shows each kept input, and neighbours by input works on every pipeline that keeps them. The run names, the pipelines, the comparisons and their verdicts and first differences are as they were; what each run keeps, and the digests of the inputs now read as kept text, change.
- **A static export's first-run-to-leave control is shown disabled.** Its "Find the first run to leave after:" form asks a console, and an export has none: the export shows the control disabled, with one line, "Needs a running console.", and nothing to submit. The console's own page keeps its form.
- **onetrace-explain 0.3.0 beside the console, as released.** The one-environment check installs onetrace, the console, onetrace-explain 0.3.0 and onetrace-auto 0.7.1 together, onetrace-explain's wheel taken from PyPI by its sha256 (`6d3390459d2854cefcf3e7e5feaa1f8968b86a767f7cec7bf5d943a273ea21c5`), and `pip check` finds nothing to report. The console still depends on neither onetrace-explain nor keyring.
- **The sign-in limit counts a rolling window.** A sign-in attempt is refused while the account, or the client, has had `rate_limit_max_attempts_per_account` (or `_per_client`) attempts let through in the last `rate_limit_window_seconds`, so no more than that many pass in any span of the window, across its edge too. Each attempt leaves the count the window's length after it was made.
- **A locked keychain refuses a Save with no key.** Where the keychain is there but can't be read, a Save with no key is refused as a Save with a key, Replace and Remove are: the Set up Explain page says "Not saved: the keychain could not be read (<its type>)." and the file is as it was, its `key_source = "keyring"` kept.
- **The settings menu reads `key_source` before `key_env`.** Where Explain's `[model]` table names both, the menu's Explain row reads the keychain, as onetrace-explain 0.3 does: "Explain: key stored", "Explain: no key stored" or "Explain: the keychain can't be read (<its type>)", never "Explain: key not found" for the variable.
- **A static export has no live Compare.** Compare asks a console, and an export has none: on the "Choose run B" and "What changed" pages, the export shows the Compare control disabled, with "Needs a running console.", as the first-run-to-leave control is shown. An export holds no script that reads the session's CSRF cookie and no line about the session's token. The console's own pages keep their Compare.
- **CSRF values are compared in constant time.** The sign-in form's token against its cookie, and an action's token against its cookie and the session's, are compared with `hmac.compare_digest`, as a password already is.

### Known gaps

- A run killed while it records keeps onetrace's `.lock`, and a folder load skips a folder that holds one, as a run still being recorded. So a run cut short reaches a console that loads a folder only by upload (`POST /v1/runs`); a console it is uploaded to shows it as cut short.
- No identity provider. A signed-in person is always a viewer: the admin routes refuse every session. With sign-in off, as on a local console, no role is checked.
- Lint, format and type checks are not part of the release gate yet.

## [0.6.1] - 2026-11-06

- **The confirm button shows the download.** Turning neighbours on with a local model fetches its files in the background: the confirm answers at once, and the setup page says "Fetching <model>: <n> of <m> files checked", refreshing itself every 2 s until "Neighbours are on". One fetch at a time: a second confirm meanwhile answers "already fetching", and the confirm button is disabled while one runs. A file that does not match its pinned sha256 is refused by name, as before; a console stopped mid-fetch keeps the files already checked.
- **The extra missing, said plainly.** On a local console whose Python lacks the `[neighbours]` extra, `/neighbours/setup` says so, names the Python the console runs from, and gives `pip install "onetrace-console[neighbours]"`, in place of "not rendered". A public console still has no such page.
- **The ladder marks a drop only where there is one.** The nearness ladder marks a step only where its drop is above zero; where none is, it says "No step's outputs are further apart than its inputs.", and a negative drop reads "outputs nearer by 0.387". No number, verdict or exact comparison changes.
- **Two dropdowns to choose a pair.** A local console's pipeline page has a baseline and a candidate dropdown, each run by its name and arrival time, and a Compare button posting `POST /compare` with the session's CSRF token through the Compare buttons' guards; no GET makes a comparison. A pipeline over the list cap keeps the two-step pages.
- **Progress while the console starts.** `demo` and a runs folder say each phase on stderr as it happens, with its count and time: recording the demo's runs, checking runs, comparing pairs, drawing pages. A count updates in place on a terminal and is one line per step otherwise; the first line is said at once; `--quiet` keeps the old silence.
- **The Explain panel reads as a flow.** Seven states, each with one line and only its own buttons, under a step line "Prepare → Check → Send → Read". Explain prepares the packet and never sends; Send, always named with the address, is the only press that sends; Cancel sends nothing and goes back to Ready.
- **The first-send question in plain words.** "Before anything is sent", then each kind of item onetrace-explain has not sent to that address before as a phrase with its id beside it; an unknown kind shows its id alone. Show the packet first, Send to the address as the one primary button, Cancel; the intro reads "Nothing is sent until you confirm".
- **A key variable not set says where to look.** The Set up Explain page and the panel's failure line name the file onetrace-explain reads, the variable its `key_env` names, and whether that variable is set where the console started, never its value, with the restart line where it is not.
- **Lead: where to look first.** A lead's badge reads "Lead: where to look first". onetrace-explain's own labels wait for its 0.3.
- **Backticks as code.** A backtick pair in the reading shows as inline code, after the panel's escaping, with no other markup and no links; an unpaired backtick stays a backtick.
- **A check the page already ran reads as run.** Where the comparison already holds a check's result, the stage's text diff, its row reads "Run on this page", with its one-line result and a link to the text diff, in place of its Run button. A check is matched by its command and arguments, never by its words.
- **Include the kept text of outputs that differ.** A checkbox beside Send, off by default and kept per comparison, passes onetrace-explain's `--include-text`: the kept text of each output that differs, text and JSON, up to 8 KiB each, a kind of its own, asked about on its first send to an address and shown by Show the packet before anything goes.
- **A settings button at the top right.** A gear at the top right of a local console's pages opens a menu with Explain's and neighbours' setup, each with its state; a dot on it says a setup has stopped working, never that something is not set up. The sidebar's "Set up Explain" link moves there; the setup pages keep their addresses. The menu is the browser's own popover: Esc and a click outside close it. A public console and a static export show no gear.

## [0.6.0] - 2026-11-03

- **One line at the first difference names what kind of thing differs there.** Above the short answer, from the records: the step's own inputs ("The first difference is upstream: this step's inputs already differed."); a model call on equal inputs, by the comparator's first differing field in its groups (model identity, engine settings, sampling settings, the output alone), and a batch context that differs as the comparator's own could-not-compare; a decision step, with both verdicts and the policy version where both runs' decisions are in a held decision export, otherwise "The policy version is not recorded."; an output that was not kept. Four kinds: a tool call is not among them, since the records name no tool call; it is console 0.7.0's. A step none of them covers gets no line, and the first difference's block below is as it was.
- **A JSON output's members that differ, by path.** Where both runs kept a step's output and the text diff shows it on both sides, and both read as JSON (UTF-8, no repeated name, no `NaN`), its added, removed and changed members are listed under its lines, on the comparison page and on the text diff's own page: by JSON Pointer path, an object's members by name and an array's by position, each number as written and never a float (the view's heading says so: "Numbers are compared as written, so 1.0 and 1.00 differ."), a value over 200 characters by its sha256 digest, at most 200 members and then how many more. Where either side is not JSON, the text diff stands alone.
- **The first run to leave the reference, by step or after a time.** A pipeline's page links to `bisect-<pipeline>.html`: its runs in recorded order by the recorder's clock, each read as onetrace's verdict against the pipeline's current reference (the one a new verdict is read against). For each step, the first run whose word there leaves the reference (output differs, setting differs or input differs) after a run that read as it, beside that run, with their held comparison and the kind line at that step, or the pair to compare. `GET /bisect?p=<pipeline>&after=<time>` gives the first run recorded after a time whose verdict is diverged, on either console, reading what is kept and running nothing. Each run's row asks it after that run's start; the page the console answers there carries the form for any time, as the search page does. A run with no verdict kept, whose records could not be checked, or whose verdict is refused or could not check is a gap, shown as one. With no reference the page says so, names `python -m onetrace reference make`, and walks nothing.
- **A step's span tree, from the app's own traces.** Where the person gives the app's OTLP/JSON export as `traces/<run folder>.json`, a step's page shows the spans under the span the step ran inside, joined by the trace context onetrace recorded (its trace id and span id, never a name or a time), as a timing waterfall: each span's name, what it is (a model call, a tool call or an HTTP call, from its attributes), its start and time taken, its model and tokens, retries, status and status message, and its events. Only listed attributes are shown, and never one whose name is shaped like a credential or whose value has the verifier's authorization-header shape. The export is read strictly (UTF-8, no repeated name, no `NaN`, at most 10000 spans, whole-number times); anything else gets no view and its reason. Each model-call span's model is checked against the step's model-call record in the same place (`model.reported`; spans and records paired in call order) and the step's recorded times against its span's, each line saying whether they agree; everything else is from the app's traces, not checked by onetrace. The run's page lists the spans of a recorded trace that no step joins.
- **The app's spans at the first difference, ranked.** On a comparison's page, where either run's given trace file holds spans of the first-difference step's recorded trace, both runs' span trees at that step side by side, and their differences as facts from the app's traces, ranked: a status error, then retries, a model, a span on one side only, tokens, then time (one side taking at least twice the other), each said as "candidate: 2 retries on price_lookup, status error, 3.10 s against 400.0 ms". Spans pair by name and order. A line names what the traces say, never what produced a difference, and no verdict changes: the page without the section is the same page.
- **The demo's app traces, example data.** The demo's build writes, for P10's agent runs and P3's triage runs, an app export beside onetrace's own in `traces/<run folder>.json`: the run's span, as each receipt records it, and under it each step's invented model, tool and HTTP calls, placed within the step's recorded times. Its resource says it is example data (`demo.note`), and the pages say what the file says. P10's candidate has a tool call with two retries and a status error, and P3's retried lookup an HTTP call with a status error. A build from an earlier build writes it once.
- **A run's configuration against its pipeline's reference run, step by step.** On a run's page, beside "What changed?". The reference run is the run the pipeline's current sealed reference was made from (the first of its `made_from` runs), named with the reference's seal and linked; on that run's own page the section says it is the reference run. Per step, paired by stage name and instance: "configuration same", or "configuration differs" naming each item that differs with both values, as the records give them. Compared: the configuration fingerprint, the declared settings, the code fingerprint, each model-call record's identity, engine settings and sampling settings (paired by name, in `onetrace.model_call.comparator`'s groups), and the policy version behind each decision, read from held onedoor exports only where both runs' rows are held. Every item is read from the two runs' own records. An item one record lacks reads "not recorded", never "same"; a step only one run holds reads "not in the reference run" or "not in this run". Inputs and outputs are not compared, and the section says so. Where the pipeline has no reference yet, the section says so, names `python -m onetrace reference make`, and compares nothing. A configuration difference is a fact about the records, not a reason for any output; equal configuration does not mean an equal environment: data sources and external services are not covered. No SDK change, and no network calls. A public console shows it only for the demo's runs.
- **A model step's token as text, on a local console.** The record and its steps file hold token ids, never text. Name a tokenizer in the console's configuration (`tokenizers`: a folder and the files in it that make the tokenizer); the console hashes those files as named, as onetrace 0.6.1 defines `tokenizer.digest`, and only where that equals the record's `tokenizer.digest` exactly does the token timeline show each step's token as text, labelled "decoded with tokenizer <digest>, from <folder>: <files>, on this machine", naming the folder and the files used. Named files that hash to another digest are refused, with both digests; with no matching tokenizer, the page says the word cannot be shown and shows the step and the ids only. Decoding reads `tokenizer.json` with the `tokenizers` package (the `[neighbours]` extra). Each decoded word is searched for, as a literal string, in the kept inputs of its step and of the steps it came from: "appears in: <input> (<step>)" or "appears in no kept input", with each input that was not kept named as "not kept, not searched". A string match says nothing about meaning. A public console decodes nothing and reads no tokenizer. The console never downloads a tokenizer: no network calls.

## [0.5.1]

- **onetrace 0.6.1 and onetrace-verify 0.6.1.** The console installs them, pinned by hash from PyPI. onetrace 0.6.1 ships the model-call record's schema as package data, byte for byte the copy the console keeps (a test holds the two equal), and a run refused at its start leaves no run folder, so a retry with the same id is not refused. The record format is unchanged.
- **An earlier console's comparison page says when its pair was compared again.** Where the same two runs have been compared under the onetrace build this console runs, under a new name, the earlier page says so and links to the newer one; both are kept. The newer page is found by the name the pair has under this build, never by time, and a page whose pair has no new name says nothing of it.
- **The operator README says what the container image leaves out:** neither onetrace-explain nor the `[neighbours]` extra, so none of the console's three network calls you choose is in it. A test holds the sentence, and that both Dockerfiles install `requirements.lock` alone and the lock pins neither.
- **A read interface over the console store, `onetrace_console.store_read`.** Three questions for a program outside the console: the runs whose stage records exactly a configuration digest, the runs whose model-call records name the same model files (observed or declared), and a run's neighbours by input where the extra is on (refused with the reason where it is absent or off). Read-only; versioned with the store's run index, and a store whose index is another format is refused with the reason. One page of docs, `docs/store_read.md`.
- **The run index is `onetrace-console-run-index/0.2`:** each step's instrument now carries its configuration digest. A local console writes the index again when it draws its pages. A public console reads its build's index and never writes one, so a build made before 0.5.1 is made again; until then its search says the build's index is in an earlier format and to build it again with 0.5.1. A local console says it writes the index again itself.
- **A run's page links each model-call record to its view.** Under "What came out", an output that is a model-call record links to its section on the step's page, as the step page's own list does. Other outputs are listed as they were.
- **The hosted demo keeps both of the public site's links to P1's split comparison.** Console 0.4.0's name for it and console 0.5.0's are each built as a page that sends a reader to the pair's page under 0.5.1, which names it anew with onetrace 0.6.1.
- **Shipped comments and docstrings are reworded** to say what the code does; no page text changes. One sentence of the error raised where the staging area could not be deleted changes with them: it now reads "The design requires it gone after every upload".

## [0.5.0]

- **Upgrading from 0.4.0: comparisons keep their pages, and a pair compared again gets a new name.** A comparison's name takes in the SDK build that made it, and 0.5.0 compares with onetrace 0.6.0. Comparisons made by an earlier console keep their pages and links. The same pair compared again under 0.5.0 gets a new name, and both are kept. An incident's page has a new address; the old address no longer answers.
- **onetrace 0.6.0 and onetrace-verify 0.6.0.** The console installs them, pinned by hash from PyPI.
- **Model-call records in `model-call-record/1.0`, read by onetrace itself.** A step's records, named as 1.0 names them (`model_call.json`, then `model_call.2.json` and on), are read by the installed `onetrace.model_call`, which holds each to the format; the console keeps no copy of the format. Each field is shown as the record states it, in the record's order, with whether the call's per-step capture was taken. A record in the earlier draft format, or an output named like a record that 1.0 does not name, is named with its reason and not shown.
- **The demo's two example model-call records are in 1.0,** named `model_call.json` and `model_call.2.json`. Nothing in them is `observed`: what such a call would name is declared, with an example value, and what it would measure is not observed.
- **A record's fields under the format's own groups.** Each field is under its group as the format's schema groups them ("The call", "The runtime", "The batch", ...), with the format's description of it one fold away; a field no group lists is under its own heading. The groups and descriptions come from one copy of the schema, taken byte for byte from the onetrace 0.6.0 source package (its wheel does not carry it), held by its digest and named in a line under the records; records are checked by the installed onetrace alone.
- **The token timeline.** Where a record names its per-step capture, the steps file is read (its bytes must match its receipt and the digest the record names) and drawn as one row per decode step, each chosen token as an id, never decoded to text; anything else the file holds is named and not shown. Where it cannot be read, the reason is said.
- **Model-call records compared by onetrace's comparator.** On a comparison page, under the short answer, each step where both runs hold a record of the same name shows the comparator's report line for line: `same`, `diverged` naming the first field, or `could not compare` naming each condition; the mode it applied and what it rested on. With both steps files read, its first-differing-step line links to that decode step's row.
- **Runs that share a model's files.** A record that names its model files (`model.files_digest`, observed or declared) lists the other runs whose records name the same value, each linked to its record; a step's record output links to its record on the same page.
- **"Action authorized, effect confirmed" reads the run's decisions.** Where a run declares a gated step or cites a decision, the row gives onetrace-verify's `decisions:` rows' combined result (any FAIL is No, all PASS is Yes, otherwise couldn't check), their counts, each row that is not PASS by name, and a link to the run's Gated steps section. "No records" only where the run declares no gated step and cites no decision. The Overview says where the row is read.
- **An exact index of the runs, and a search over it.** A derived file beside the store, `run_index.json`, rebuilt from the records whenever the console draws its pages (deleting it and rebuilding it gives the same file): per run its ids, chain head, each step's outcome, instrument, settings, inputs and outputs by name and digest, the manifest's declarations, onetrace-verify's verdict and the names of its FAIL and NOT-RUN rows, and the fields of any model-call record; per held comparison, where it first differs and what differs there. No text: no kept input is read. A search box on the Runs page and on each run's page asks it by recorded field: `setting:<step>.<name>=<value>` (`*` for any step), `input:<name>=<digest>`, `inputs:same-as:<run>`, `first_diff:<step>`, `first_diff:any:<setting|input|configuration|output>`, `diff:same-as:<run>`, `verdict:`, `row:"<name>"=<FAIL|NOT-RUN>`, `model:<field>=`, `engine:`, `gated:`, `pipeline:`, `since:<run>`, `benchmark:yes|no`; every term must match. Each result shows the fields that matched, as recorded, and "Compare with this run": the held comparison, or on a local console the press that makes it; a public console offers the pairs it holds. A query runs nothing.
- **Benchmarks.** A run a person vouches for as the one to compare against. On a local console a run's page has "Mark as benchmark", with an optional note, and its undo; the mark (who, when, the note) is kept in the console's store, never in the run's record. The public demo's benchmarks are its build's: each compared pipeline's baseline. A "benchmark" badge, the note on hover, wherever a run is listed. The badge never says "correct", and no verdict, rung or count reads differently for a marked run.
- **"What changed?" takes a benchmark first at each rule:** the nearest earlier benchmark with the same inputs, then any earlier run with the same inputs, then the nearest earlier benchmark, then the rules as before. It names the rule it used, says when it took a benchmark over the run the rules take without one, badges its list, and adds "Other runs with the same inputs: N", which opens the search on them.
- **A benchmark's variation profile, by onetrace.** Where a benchmark was recorded again on the same configuration (its manifest's `repeat_of` where present; otherwise the same outside inputs, settings and instrument at every step), its page shows `onetrace profile` over it and its repeats: per step, the runs, how many differ, the distinct outputs, how many differ in output only, in an input, in a setting, whether it varies on its own and whether the record declares `may_vary`; counts only, in onetrace's order, with its two non-claims.
- **A run's verdict against its pipeline's reference.** A pipeline's reference is made by `onetrace reference make` from its benchmark (the one marked most recently, where it has more than one) and its repeats, and never from a run whose records could not be checked. Each run's page shows `onetrace verdict` against it line for line, the reference's seal and what it was made from, and how it was chosen; the Runs list shows each run's word. A public console runs none of these: its build keeps them.
- **Every verdict names its reference.** Beside a run's word in the Runs list and in each row of the monitoring view, "against the reference" and the reference's seal, as on the run's own page. A run whose own records could not be checked gets no word: "No verdict: this run's records could not be checked."
- **The mark says what it does.** Beside "Mark as benchmark" on a local console: marking the run moves its pipeline's reference, and every verdict in the pipeline is then read against the new one; beside its undo, where the reference goes.
- **Neighbours by input, an optional extra, local only and off by default.** `onetrace-console[neighbours]` (onnxruntime, tokenizers and numpy, pinned in `requirements-neighbours.lock`): on a run's page, other runs of the same configuration whose kept inputs are near its own; on a comparison of two of them, a nearness ladder beside the exact one, an embedder's number where the digests differ ("≥ 0.9995, digests differ" where it rounds to 1.000) and "1.00 by the record" where they are equal. Each embedding batch is a onetrace run of its own. Without the extra, or on a public console, none of it exists. The operator README says what it is and is not.
- **The Overview opens with its four count cards,** with how the counts work; the public demo's two guide blocks follow them, as they were.
- **A run's span context says what its ids are for:** pointers into the app's own tracing tool; where one is configured on a local console, the link opens it there, and a public console says it links to none.
- **A run whose model-call records are in a draft format** says so in one line: recorded by an earlier release, before model-call-record/1.0, and kept as it was recorded.
- **The hosted demo records P10 in 1.0 beside its kept pair,** whose records are in the draft format; the new baseline is P10's benchmark, so P10's reference is made from it.
- **`demo --public --build --site-links FILE`:** a listed comparison page the build names anew (its name takes in the SDK build) gets a page at its old name, "This comparison has moved", sending a reader to the page between the same two runs.
- **Verdicts as runs arrive, on a local console.** A page over each pipeline with a reference: how many of its runs read each of onetrace's words, then its latest runs, newest first, each with its word. Counts only, no threshold, no alert; linked from the Runs page; never on a public console.
- **Compare on the public demo.** A pipeline's page on a public console has a picker of two of its runs; `POST /compare` takes exactly the two run ids and nothing else, refuses anything else with the reason, and compares the pair with the SDK's verbs on the two runs as recorded (no model, no network, no explanation), as the demo compared its own pairs when it was built. A pair the build compared, or a visitor compared before, opens at once and runs nothing. The pages are kept in a folder beside the built store (`compare_cache`, by default `<store root>/compared`), which the build record does not cover. Bounded: one comparison in flight per client address with two waiting, two running at once, at most 20 started a minute for the whole console (over it the page says "Busy, try again" and nothing is queued), each verb stopped after 30 seconds and its comparison then not kept. It reads no header but `Content-Length` and, where the configuration names one, the proxy's client-address header (`compare_client_header`); its log line holds the pair, the outcome and the time taken, and no address. Each bound is a configuration key (`compare_per_minute`, `compare_running`, `compare_queue`, `compare_wait_seconds`, `compare_verb_seconds`) that can lower it, not raise it; `compare_client_header` is refused on any console that is not public. The hosted demo's image keeps the cache in a folder of its own, its store still read-only. Every other `POST` on a public console is refused, unread, as before. The banner and the Overview say what Compare does and its limits.
- **The console's listen queue is 64 connections,** where it was the standard library's 5: a burst of requests had connections reset before the console read any.
- **A graph run that recorded no plan** reads "no approved plan recorded" on its "Ran as approved" rung, where it read "Couldn't check".
- **A plain `pip install` names the onetrace build alike in every venv.** With no install report, the build is named by the installed RECORD's lines for the distribution's own files. The launchers pip writes outside the install root, compiled files and pip's own `.dist-info` files are left out, so the same wheel in two venvs gives one name, where 0.4.0 gave each venv its own. A pinned install still names the build by its wheel's sha256, so a pinned install and a plain one name a comparison differently.
- **A run's incident takes the run's key into its id,** so two runs whose stored check reports are byte-identical raise an incident each.

## [0.4.0]

- **onetrace 0.5.0 and onetrace-verify 0.5.0.** The console installs them, and reads what 0.5.0 adds: gated steps and the decisions they cite, the span context a run recorded, and runs inside a step.
- **Gated steps, on a run's page.** A run that declares gated steps shows each one, "Gated step", with each decision it cites as recorded: the verdict, the request, the reference's format, issuer and digest, and the permit's payload as it states it (issuer, subject, the action's digest, its validity window); a gated step with no decision says "no decision recorded". Below it, onetrace-verify's own `decisions:` rows, each with its result and reason. Where the console loads a folder holding `decisions.jsonl` (with its `.sha256`) and `permit-issuers.json` beside the run folders, it keeps them with each run and passes them to the verifier as `--decisions` and `--permit-issuers`, for runs that declare a gated step or cite a decision only.
- **The verifier's `decisions:` and `nesting:` rows are about the run as a whole.** A FAIL in them is the run contradicting its record; a NOT-RUN is shown with its reason.
- **The span context, on a run's page and each step's page.** The traceparent the run recorded and each step's trace and span ids, "as the run recorded it; onetrace does not check it", or "ran outside any span". With `tracing.link` in the console's configuration (an http(s) address holding `{trace_id}`), each id opens in your tracing tool; with none, and on a public console, there is no link.
- **The app's spans at a comparison's first difference: the app's own report, shown as it reported it.** Beside the first difference, each run's spans for that step, from the trace file given beside the run (`traces/<run folder>.json`, OTLP/JSON) or, where none is given, `onetrace export otel` of the run, kept when it was checked; the panel names which. Only `gen_ai.*` and `onetrace.*` attributes are shown. Not checked by onetrace: it is a view of what the app says, beside the checked record.
- **Steps inside steps.** In a run's table of steps, a step's children are under it, in call order, each with its own result and "inside `<step>`"; a run a step started is a row under that step, "nested run <id>", with the chain head the step recorded and a link to its page where the console holds it ("not loaded" where it does not). A comparison's table does the same, for each run. In the graph, a step with steps inside it says how many ("2 steps inside"), and opens its step's page. A run started by another names that run and step, from its manifest, linked where the console holds it. A comparison that descends into an inner run says where the runs part, in onetrace's own words and order: "inside `agent_step`, into run `…` at `settle`", in the short answer and on its own.
- **"What changed?" on a run's page.** The comparison to open first, chosen by a stated rule and named: the nearest earlier run of the pipeline with the same recorded inputs; else the most recent earlier run whose final output differs; else the most recent earlier run. A local console opens it, or offers to make it. A public console, which compares nothing, takes the first of those runs whose comparison it holds, and says so ("the nearest earlier run with the same inputs that this demo compared"). The Runs page shows, under each run whose chosen comparison is held, that comparison's short answer.
- **An "i" beside each count that sums.** "N checks made" on a run and on each step, and a comparison's count of stages, each has a note saying what adds up to N, by the verifier's own rows; reachable by keyboard.
- **Model-call records, reading a draft format.** A step whose outputs hold `model_call.json` or `model_call.<N>.json` shows each record as written, labelled "Model-call record, draft format `model-call-record/0.1-draft`: shown as written; the format may change.", its fields grouped (the call, the model, the tokenizer, the engine and runtime, the batch context, the output fingerprints), each with its state and the record's own reason. The reader is strict: a record whose bytes do not match its receipt, or that is not that format or does not hold to its schema, is named with its reason and not shown. Records are shown, never compared: no verdict reads them. The demo's agent step writes two, invented example data.
- **Two more demo pipelines: the demo records 54 runs of 11 small example pipelines,** and stores 15 comparisons. P8's `approve_payment` is a gated step: each run cites the decision that allowed what it did, signed with a throwaway key made for the build, and two runs are broken on purpose (paid after a deny; a permit for another amount). P10 is an agent whose one step calls a sub-agent's run (P11); its two runs differ in an amount the sub-agent records, two levels down. Every demo run is recorded inside a span, with its trace beside it.
- **No path of the building machine in a built store.** The verifier's commands run from the run's own folder with relative names, and the interpreter is recorded as `python`.
- **A build from an earlier one reads only its runs and trust file** (`--runs-from`): the earlier build record's entries for anything else are not read, and need not be there.
- **The hosted demo's kept set is remade on onetrace 0.5.0 records:** its 54 runs and the four kept explanations, made once and served as files.

## [0.3.2]

- **A short answer at the top of every comparison page,** from the comparison's own records and no model, so it is the same every time. One sentence says where the two runs first differ and what differs there: a setting by its recorded name with both values ("The runs first differ at `split`, where `chunk_size` went from 1024 to 512."), "2 settings changed", an input ("where input `invoice` changed"), "its configuration changed" where only a configuration fingerprint differs, or "its output changed". A line under it says the stages before it are the same and counts what came after; a setting the records show changing at a later stage is said there as a plain fact. Runs whose outputs are all the same read "The two runs agree." only where nothing recorded differs; otherwise the setting, the configuration or the input that differs is named. On a graph-shaped pair the line gives counts only, and where the report names no first difference the sentence names the stages where differences begin. A strip shows each stage in order with its result in words, the first difference marked by more than its colour. The sections below it are unchanged, in their order.
- **The explanation, redrawn.** One heading, "What may have happened", and on every explanation "AI-generated, may be wrong" with its model. Each kept claim is a card: its kind as a badge (Lead (possible culprit), Ruled out, Note), its text, and its cites as chips naming the stage and the item, with both values where the records hold them, or whether the item differs, and "checked" where the console read that from the two runs' receipts. A check asked for more than once is listed once. On a local console, "Run" is offered for the checks the console runs and "Copy the command" for every other; a public console lists them as text. A footer counts the claims checked against the record and those left out, with the reasons a fold away; the record, its verify line and, on a local console, the step times are under it, dimmed. "Hide the details" folds the chips and the footer, with no script. Nothing is struck through. The kept explanations on the hosted demo are drawn this way from the same records, byte for byte.
- **A setup page for Explain, on a local console only,** at `/explain/setup`, linked from the Explain area and the sidebar. It is a guide in three steps, and changes nothing: the model onetrace-explain's configuration names (or that file's path, where none is named), an OpenAI-compatible model on this machine as a choice, what always stays with you and what is sent, the two flags that add text or hold a value back and that the Explain button passes neither, the three promises, and the steps you take yourself. It has no form and no button, and never shows the key, its variable's name, the endpoint or the request parameters. A public console has no setup page and no link to one.
- **The hosted demo shows four kept explanations.** `deploy/fly/kept/` holds the demo's runs and onetrace-explain's own records of four of its comparisons, made once and served as files; the hosted demo's image builds from them where the folder is there (`--runs-from` and `--explanations`), and as before where it is not. A changed byte in a kept run stops the build; one in a kept record is refused with its reason. The package is unchanged.

## [0.3.1]

- **Kept explanations on a public console, read-only.** A public console runs no command; it now shows the explanations its build kept, as it shows the drift reports its build kept: on the comparison's page, in the "Suggested explanation" section, each under the label the local console gives it, with its model, its claims with their cites linked into the record, the checks it names, and the claims dropped with the reason. It offers no Explain, Send, Run or "Show the packet" button. `onetrace-console demo --public --build` takes them with `--explanations`, as onetrace-explain's own records, and keeps one only where its record verifies, it reads as its record holds it, and the two runs it explains are a comparison the build holds; every other file is refused, with its reason printed, and never shown. Each build records the demo's runs anew, so `--runs-from` takes an earlier build's runs, where its build record vouches for every byte, and the explanations made of them. The build record vouches for each one kept. Without `--explanations`, the page says "Explanations are not set up on this demo." as before. The local console is unchanged.
- **Only the text, `for` and match checks get a Run button.** An explanation's checks of those three kinds, the match check on the baseline or the candidate, each have a button to run them on the local console; every other check is shown with "needs a file or runner you name". The 0.3.0 entry said each check had a button, which said more than that.
- **Two builds of one commit give the same sdist, byte for byte,** as they already gave the same wheel. Where SOURCE_DATE_EPOCH is set, every member of the sdist has that time and no owner, and its gzip header has that time too.
- **The public banner's install command ends its sentence:** "Install it: pip install onetrace-console. Its runs come from…", on every page the banner is on.
- **The drift page keeps a space after each run's name,** so the longest run name no longer meets the next column.
- **Two more demo pipelines: the demo records 48 runs of nine small example pipelines,** and stores 14 comparisons.
  - **P8, invoice match:** a supplier's invoice matched against its purchase order and goods receipt, with a price tolerance, to paying or holding it. Its runs: held at a 2% tolerance, paid at 5% (the comparison names `price_tolerance`, 2.00% to 5.00%, under "Settings that changed"), held with one line's quantity changed, and one declined at approval as over the approver's limit. The invoice is invented example data, kept and shown on the read-only demo as the support reply's and the cold-chain logger's are. The demo pays nothing and contacts no payment system.
  - **P9, wheel-bolt torque check:** a tightening tool's five bolt torques against a window, to passing the wheel or sending it to rework. Its runs: a baseline, the tool's firmware changed with the readings the same, and one bolt below the window. Its readings are invented example data, and the demo controls no equipment.
- **Explain and Send answer at once, and the panel says what is happening.** The press starts the work and the page stays usable; the panel says each step in plain words, with the time it started and the seconds since: preparing the comparison, sent to the model onetrace-explain is configured with (named as its configuration names it) and waiting for its reply, checking the reply, verifying the explanation's record. It draws itself again when the press ends. One press at a time per comparison: another, while one runs, is refused in words. A press still ends within 300 seconds, and says so when it reaches that.
- **Every failure says so.** Any exit but 0, or none (the limit reached, a command that could not start), shows that the command failed, its exit, and its last line of error output, each path of this machine shortened to its last two parts; never the whole output.
- **Each explanation is verified once,** its reading kept beside it by its record's chain head, and verified again only where the record changed.
- **Each press keeps its step times,** shown under its explanation: preparing, the model's reply, the post-check, verifying.
- **A Compare button on "Choose run B".** On a local console, each pair not compared yet has a Compare button beside its request: it sends that same `POST /compare`, with the session's CSRF token, and opens the comparison, or says the console's refusal on its own line under the request, ending in a full stop. The button takes the console's own look in both themes. The request is still shown, to send by hand. A public console has no button. Before, no page made a comparison.
- **A Compare press, a drawing of the pages and the public build each read the store once.** Every run and comparison record is read once in a request, a drawing or a build, and shared by every page it draws; a write to the store makes the next read fresh. Before, each page read every run again, and checked every object each run lists. Every page is the same, byte for byte.
- **The start-up line names the folder the store is in,** the one an explanation's paths are under.
- **Static files answer 200 under concurrent requests.** The access log is appended one entry at a time; two at once broke its chain, and on Windows a font answered 500 among 200s after a reload.

## [0.3.0]

- **The pins move to onetrace 0.4.0 and onetrace-verify 0.4.0,** from PyPI, each by its wheel's sha256. The verifier's signature extra pins the same versions as before.
- **Runs recorded in format 0.3.** onetrace 0.4.0 records its chains and receipts in format 0.3. The console stores, reads and checks them beside runs in the earlier formats, which read as before. A format the console does not name is still refused.
- **What format 0.3 adds, in the check's own rows.** Where a run leaves out stages it declares optional, "Nothing declared is missing" quotes the "run complete" row of a second check, asked whether every required step ran: "The check, asked whether every required step ran, says:". The verdict, the exit and every count stay the first check's. Where a step was held before running, the banner quotes the check's row for it: "The check says:". Where a run declares it keeps no output files, "Records agree" says "The check did not look at the run's output files. This page does not say the records agree. The check says:", followed by the check's row.
- **A drift page for each pipeline.** The console runs `onetrace drift` over a pipeline's stored runs, in the order it received them, and shows what it reports: a line for each run against the run it was compared with, then each node's verdict in each comparison, each naming its pair and linking to the pair's comparison, or to choosing it where none is held. The page reads the report against the first run or against the run before. It names the command and its exit; the console computes no verdict of its own. The pipeline's page links to it. A public console shows the drift reports its build kept and never runs the command.
- **A suggested explanation on a comparison page,** from the `onetrace-explain` command where it is installed (`pip install onetrace-explain`); the console does not depend on it. The local console's comparison page has a section titled "Suggested explanation", below the verdicts; each explanation in it is labelled "Suggested explanation — AI-generated, may be wrong", with its model. Explain is pressed per comparison. Before the command first sends a kind of item to an endpoint, it lists them, and the panel offers Send; "Show the packet" shows what would be sent, and sends nothing. Each explanation shows its claims with their cites linked into the record, the checks it names with a button to run each, and the claims dropped with the reason. The console marks no lead, and never merges explanations. A public console and the static export show the panel's place only, with no button. The command is looked for in the Python's scripts folder, then beside the Python, then on PATH.
- **A first send offers Send on every platform.** The console gives onetrace-explain, and each check it runs from an explanation, an empty input, never a terminal, so before a first send to an endpoint the command stops at its own question and the panel offers Send, on Windows as elsewhere.
- **On Windows, Explain needs a store folder of 140 characters or fewer with long paths off, and 195 or fewer with them on.** Where the folder is longer, the comparison's page says so in one line, naming the setting to turn on where that would help, and Explain does not run the command. Each comparison's explanations are kept in a short folder, `x/<first 16 hex of its key>/`, so that up to 140 characters every path they write fits, and up to 195 every program they start can start.

## [0.2.1]

- **Dark theme is now the default.** The sidebar switch still sets light, dark or follow the system, and a saved choice is kept.
- **The demo** records 41 runs of seven small example pipelines. Three are new, over invented physical readings: a pump's vibration to a maintenance work order, a camera frame of a bottle to a fill-level reject, and a temperature logger to releasing or quarantining a shipment. The demo records and compares; it controls no equipment.
- **Kept example inputs on the public demo.** The support reply and the cold-chain pipeline keep their inputs from outside the pipeline, invented example data. A public console shows such an input, and its download includes it, only where the demo's builder invented those exact bytes and the demo's build record vouches for every byte. Everything else on a public console keeps the rule: inputs from outside the pipeline are never shown.
- **Two run folders with the same chain head are read apart.** Each folder has its own reading and page. Where their files differ, an incident names both folders: "Two folders share a chain head but their contents differ".
- **A run that couldn't be checked never compares as Same.** A comparison with such a side says "Couldn't check" for it and shows no verdict.
- **"Ran as approved" with no path observed reads "Couldn't check"**, with the reason "no paths were observed", never "Yes".
- **A comparison with no recorded cause says so in one sentence**, naming the next stage with a recorded change, or saying there is none.
- **The "First recorded change" chip follows onetrace's sentence.** On a straight-line comparison that shows onetrace's no-recorded-cause sentence, the chip is on the step that sentence names: the first later step with a recorded setting that differs. "Settings that changed" lists that step's rows right under the first difference's own. Where no such sentence is shown, no step carries the chip.
- **A graph box's words are drawn whole.** A step's reading in the Proof graph wraps inside its box, and the box grows to hold it; "Checked — and the record …" is no longer cut at the box's edge. A report's quoted words keep their shortened line, with the whole text in its own title and in the page's table.
- **The graph comparison table** keeps an annotation and its "Each fingerprint in full" fold apart.
- **The Overview leads with its pipelines.** Four tiles: pipelines, runs, records agree with a bar of its states, and runs that need attention with each reason named. Then one card per pipeline: its stages, its run count, one mark per run telling its "Records agree" apart by shape as well as colour, and its states in one line; the card opens the pipeline's page. The Overview's sections follow as before. Changed vs baseline and incidents are counted on All counts and the Incidents page.
- **The Incidents page opens with the total of incidents raised:** "N incidents raised from K of M runs.", the number the Overview's Incidents card gave in 0.2.0. A run that trips two rules is counted once.
- **The public demo's way in.** Its Overview opens on the pipeline with the most runs whose every run's records agree, then "Then see what onetrace catches": each run the demo's builder broke on purpose that a reading flags, in a table of three columns: the run, what was done to it, and what its own page reads (its "Records agree" state, and its signing result where what was done is about signing); below it, "Also planted, and not flagged by any check:", the same table of the planted runs whose every reading is clean. On a phone each row stacks. A local console's Overview is unchanged.
- **A page for each pipeline.** Its declared stages as a chain, with under each stage how many of its stored comparisons first differ there; its runs as tiles, oldest first, each with its "Records agree" and its comparison; filters for the runs whose records agree and the runs that need attention; and a link to compare two of its runs.

## [0.2.0]

- **Kept input text.** onetrace 0.2.2 can keep a step's text inputs beside their digests. A step's page shows an input's text only when the step lists it as kept and the stored text matches its digest, with the digest beside it; long text is cut, its full size said. Otherwise it says "not kept" (with the reason the step recorded), "not kept: file missing" (removing kept text is supported; the digest still holds), or "text does not match its digest; not shown" with both digests. Files in a run's `inputs/` folder that no step lists are counted, never shown. The text diff shows kept text only where the console reads both runs' texts as listed and matching; otherwise each side's reading. A public console never shows an externally sourced input's kept text, on a step's page or in the text diff, and its downloaded records leave out kept inputs (the run verifies without them); the demo keeps none. A run recorded by an older onetrace has no kept inputs, whatever its settings are named. The console never writes in `inputs/`.
- **The pins move to onetrace 0.2.2 and onetrace-verify 0.2.1,** from PyPI, each by its wheel's sha256. The verifier's signature extra pins the same versions as before.
- **The demo** records 31 runs of four small example pipelines. The new one is a run of the support reply that asks for a refund window longer than the policy allows: its policy step declines it, records why, and the run stops there.
- **Runs stopped by a step.** A run whose last recorded step declined by its own rule shows "Declined at <step>" on its page and in the runs list, with the reason the step recorded and the declared steps left without a receipt. The Overview counts the runs stopped by a step. It is never shown as a failure: the check ran, and a rule declined.
- **Steps not reached.** On such a run, "Nothing declared is missing" reads "Not reached", names the step it stopped at and the declared steps after it, and is drawn in the declined outline, not red. The Overview counts these runs as "Stopped at a step", not as missing a declared stage. A step missing before the declining one, a run that stopped with no step declining, and a declined run with receipts for later steps still read No.
- **This step in the other runs.** Each step page lists the same step in the other runs of its pipeline: the outcome, and the settings, tool and outputs each recorded, with the values equal to this run's marked. Inputs are not compared across runs.
- **Choose two runs.** Under Comparisons, each pipeline lists its newest runs, and each run's page has a tab, "Choose as run A"; choosing one as run A opens a page of the other runs as run B, each linking to the comparison of the two where the console holds one, and otherwise saying "Not compared yet" with the request that makes it, both keys filled in. No page makes a comparison. A public console lists only the pairs it holds, and says so.
- **Other runs that recorded the same value** (before: "Other runs with the same change") now matches the setting that changed, and counts the pipeline's stored runs that recorded its value, the candidate among them: "<n> of <m> stored runs in P1 recorded chunk_size 512 at stage 2 · split, the candidate among them".
- **"Records agree" reads one way for each run, on every page.** A run's page decides it, and every other page and count says the same: the Runs list, the run's receipt, the Overview's Records agree card and its rung, the Pipelines table, Verdicts by day, All counts, Recent runs, Needs attention first, the comparison pages, and the list the console prints when it starts. Each state has its own words: records agree, contradicts its record, couldn't check, not checked, no verdict recorded. A run whose check held without its output files required is "Not checked (held without its output files required)" everywhere, where it was counted as verified in some places and not checked in others. "Verified", the verifier's word for its own result, is no longer used to count runs. Needs attention first lists runs not checked, and runs with no verdict recorded, in the order it states. A run whose check held, but whose check with its output files required failed, contradicts its record everywhere.
- **"Ran as approved"** is in the runs list, as each run's page reads it. Where the plan can't be decided, it says "Couldn't check".
- **A dark theme**, following the system setting, with a switch in the sidebar to choose light or dark for this browser, or to follow the system again. The choice stays in the browser; nothing is sent. The console's own fonts are in smaller files. The graph draws each step's whole name and its state as a label; the first difference is amber. Fingerprints show their first 12 characters, the whole value beside them.
- **Run names in the runs list** break only at their hyphens at desktop width; they broke every few characters.
- **README.** The three screenshots are retaken from this release's demo.
- **Paths in messages, as written.** Where a file can't be read or written, the access log, a run folder, a stored record and the viewer's own commands named its path with every backslash doubled on Windows. They name it as written.

## [0.1.2]

Fixes only. The pins are 0.1.1's: onetrace 0.2.1 and onetrace-verify 0.2.0.

- **A test that failed in the public repository.** On the `v0.1.1` tag, `tests/test_container_watch_step.py` read a workflow file the public repository doesn't hold, and the suite failed on Linux. That test is no longer in the public repository, and before each release every public test is checked to read only files the public repository holds. The 0.1.1 source distribution still contains the test.
- **The watched folder on Windows.** The line saying which folder is watched showed every backslash doubled. It shows the path as written.
- **Settings that changed, on a graph-shaped comparison.** The table said no recorded setting differs, while the step's note named a changed constant. It lists each setting the steps' notes name, with the value each run's receipt records.
- **The text diff's settings count.** Each step's "settings: N changed" is held to the rows the settings table lists for that step.
- **The demo's support reply.** The draft names the refund window in words; a later policy stage puts in the number of days. Until now the draft left a `{days}` placeholder, which the demo's pages showed.
- **README.** It documents live folder watching and the `--trust`, `--tsa-cert` and `--tsa-root` options. The three screenshots are retaken from the current demo.

## [0.1.1]

- **A richer demo.** `onetrace-console demo` now records 30 runs of four small example pipelines when you start it: a question-and-answer pipeline over an example shop's refund policy, the reference demo's coding agent, a support-ticket triage, and a support reply drafted by a stub whose wording varies from run to run. The draft leaves the refund window as `{days}` on purpose; a later policy stage fills in the number. They make no network calls and use no hosted model. Some are altered after recording on purpose, so the console has something to find.
- **One look on every page,** and one rule for colour: green when a check ran and held, red when it ran and failed, amber when it couldn't be done or wasn't done, grey when the evidence wasn't made. Every coloured label keeps its words. "Unsigned" and "Not anchored" are now their own states.
- **The Overview** has a one-line summary, a count and one line per card, and each definition behind a "?". Times show "2 h ago" beside the time.
- **The comparison page** opens with where the two runs first differ and the command that repeats it, draws a graph for runs recorded as a straight line too, lists the settings that changed, and says so when the two runs come from different pipelines.
- **The text diff** shows line numbers, coloured lines, struck-through removed words, and a count of lines removed and added.
- **Windows:** the console now reads the SDK's output correctly whatever the system's code page. Before, a text diff with an em dash or an accented letter couldn't be read.
- `--help` and `-h` print the usage and succeed; a stopped `demo --public` removes its temporary folder; the console has an icon; the port-in-use message names `--port`.

## [0.1.0]

The first release.

- **A local console for onetrace runs.** `onetrace-console <runs folder>` loads every run in a folder; `onetrace-console demo` loads the reference demo's two runs and compares them. It listens on 127.0.0.1 only and makes no network calls.
- **Each run, as the verifier reads it:** the result and every row, the stages, and the run's receipt, including whether it is signed and anchored.
- **Two runs compared** with the SDK's own `diff`, and the text that changed.
- **Counts with what they count,** each linking to the exact runs behind it.
- **A container for a team,** with sign-in, TLS and ingester tokens: see `OPERATOR_README.md`.
- **A read-only demo:** `onetrace-console demo --public` tries it on your machine, and a configuration with `"public": true` serves one, refusing every write.
- Requires `onetrace` 0.2.0 and `onetrace-verify` 0.2.0 with its `[crypto]` extra, on Python 3.12 or later.
