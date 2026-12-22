# The console on Kubernetes, with its Helm chart

`deploy/helm/onetrace-console` runs the console on any cluster, with the database and the store named as inputs. CI's
deploy check installs it on a kind cluster with these steps, in this order (`.github/workflows/deploy-check.yml`, job
`kind`). Every name and secret is a placeholder in `<angle brackets>`.

## What you need first

- A cluster, `kubectl` and `helm` for it, and a namespace to install into.
- A PostgreSQL the cluster reaches, for the index, and its connection string.
- A volume claim for the store root: ReadWriteMany (EFS, Azure Files) for more than one replica; a single replica may
  use ReadWriteOnce, with a folder store (`storage.backend=folder`); the chart then replaces its pod with
  `strategy: Recreate`, the old one stopped before the new one starts, so two never hold the store root.
- The console's image, by digest, built from `deploy/service/Dockerfile`, and a TLS certificate and key for it.

## 1. The two Secrets

```
kubectl create secret tls <release>-tls --cert <cert.pem> --key <key.pem>
kubectl create secret generic <release>-index --from-literal=dsn=<index connection string>
```

## 2. Install

The chart's pre-install Job runs `onetrace-console init-store /data` once, before the console starts: it writes the
store's device key. Installing onto a store that already holds a key, add `--set initStore.enabled=false`.

```
helm install <release> deploy/helm/onetrace-console --timeout 10m \
  --set image.repository=<repository> --set image.digest=sha256:<digest> \
  --set data.claimName=<claim> --set tls.secretName=<release>-tls --set index.dsnSecret.name=<release>-index \
  --set replicaCount=1 --set storage.backend=folder
```

Further settings go under `settings`, each by its path (`values.yaml` says how). A setting that is a path, a name or
null, such as `audit.head_location`, takes its value as written: in a values file, `audit.head_location:
/audit-heads/heads.jsonl` under `settings:`, with a second volume claim for the heads as `auditHeads.claimName`, which
the chart mounts at `/audit-heads`. A quoted JSON string, `audit.head_location: '"/audit-heads/heads.jsonl"'`, as
charts for console 1.2 give it, is read as the same path. The console refuses heads on the store's
own volume, so never a path under `/data`.

The console is not ready until its index is built, so the install doesn't wait for it (no `--wait`). Once its pod is
running, build the index, empty on a new store:

```
kubectl exec deployment/<release> -- onetrace-console index rebuild
```

## 3. Check it

The init-store Job's log says it wrote the key; the console's rollout ends; its own health check answers.

```
kubectl logs job/<release>-init-store
kubectl rollout status deployment/<release> --timeout 5m
kubectl exec deployment/<release> -- python -c "import ssl, urllib.request as u; print(u.urlopen('https://127.0.0.1:8080/healthz', context=ssl._create_unverified_context()).status)"
```

## 4. The first account and an ingester token

The password is read from standard input only; the token is printed once. Never pass either on a command line.

```
kubectl exec -i deployment/<release> -- onetrace-console admin create <account>
kubectl exec deployment/<release> -- onetrace-console token create <principal>
```

## 5. A run delivered, checked and fetched

Reach the console (here by a port forward), send one finished run folder as `docs/intake.md` says, then sign in and
fetch its record back by the `run_key` the delivery answered with.

```
kubectl port-forward deployment/<release> 8443:8080
curl -sS --cacert <cert.pem> -X POST -H "Authorization: Bearer <token>" -H "Content-Type: application/x-tar" --data-binary @<run.tar> https://<console name>:8443/v1/runs
curl -sS --cacert <cert.pem> -c <jar> -b <jar> -o <signin.html> https://<console name>:8443/signin
curl -sS --cacert <cert.pem> -c <jar> -b <jar> --data-urlencode csrf_token=<the form's csrf_token> --data-urlencode username=<account> --data-urlencode password@<password file> https://<console name>:8443/signin
curl -sS --cacert <cert.pem> -b <jar> -o <record.tar> https://<console name>:8443/runs/<run_key>/record.tar
```

The delivery answers 200 with `accepted` true. The record holds the run's files, byte for byte.

## 6. Teardown

```
helm uninstall <release>
```

The Secrets and the volume claim are yours, and stay until you remove them.
