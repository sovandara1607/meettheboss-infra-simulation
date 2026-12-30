# Deployment guide

## Before starting

The verified machine is an arm64 Mac using Docker Desktop. For Fedora 44, use an existing local Docker Engine with Linux containers, a working Unix socket, make, curl, kubectl, Go, Node with npm, Python 3.11 or later, and k6. The code handles x86_64 and arm64. Use Docker with BuildKit and platform-specific image export. Leave SELinux and firewalld enabled. This host had no fish interpreter, so fish compatibility follows from using ordinary Make commands without interactive shell assignments. Fedora execution remains unverified.

Start the local Docker engine first. k3d runs privileged **node containers** inside the existing Docker environment. There are no host package installations, sudo calls, AWS commands or firewall edits. If local policy blocks those containers, stop and ask the machine administrator. A remote Docker endpoint is refused. Do not substitute a production context. The lab needs loopback ports 18080 and 16443. Allow roughly 6 GiB of Docker memory and 20–25 GiB free disk for downloads, caches and results.

From the independent project directory run these commands, one line at a time.

```sh
make doctor
make start
make status
make urls
make accounts
```

The first run downloads images and packages. It can take many minutes. The final status should list three Ready nodes, two ready backend pods at idle and the frontend. Open http://127.0.0.1:18080/ and use a demo account. Run `make dependencies` once on a fresh machine before tests if the Python libraries and browser are missing. It creates an isolated Python environment and downloads Chromium on Linux. The verified Mac already had the Python packages and Chrome.

Use `make start LIGHT=1` to omit Prometheus and Grafana. The read-only observer, Metrics Server, HPA and core scenarios remain. Request statistics that require Prometheus will be pending. Use `make monitor` to reinstate full monitoring. Full mode provides Grafana under /grafana/ with a separate generated admin password. Raw Prometheus and Kubernetes credentials stay private.

## What start does

| Step | Action |
|---|---|
| `make setup` | Downloads checksum-verified k3d into .lab/bin. Creates labeled Docker resources and private credentials. Applies schema and first-run seed. |
| `make cluster` | Creates or starts meettheboss-lab. Saves a private kubeconfig and uses the exact lab context. Creates mtb-app and mtb-monitoring. |
| `make build` | Cross-compiles Linux binaries and builds v1, v2, observer and static frontend images. npm ci uses the lockfile on a clean installation. No registry push. |
| `make deploy` | Loads the images directly, reads current private service IPs, applies the app and waits for metrics before enabling HPA. Provisions monitoring. |
| `make seed` | Explicitly reruns the idempotent seed and checks sample files. This can restore missing demonstration attachments. |

`make stop` stops k3d and the database and object containers. It leaves the named volumes and private credentials. `make restart` stops and starts the lab. Monitoring history is ephemeral. Grafana dashboards are provisioned again automatically. `make cleanup` refuses deletion without a confirmation value. Only when permanently discarding lab data, run `make cleanup CONFIRM=DELETE-meettheboss-lab`. It keeps source, test exports and Docker build cache. Never share .lab. Keep it together with the volumes.

## Networking

The existing Docker network used by k3d is the lab-owned bridge mtb-lab-private. K3s nodes, mtb-lab-db and mtb-lab-store join this bridge. No host port is published for PostgreSQL, the SeaweedFS filer, S3 or Prometheus. Pods send traffic through the node to the database bridge address on 5432 and private S3 on 8333. The deployment script discovers both addresses each time, avoiding reliance on Docker name resolution inside pods. After independently recreating a data container use `make deploy` to refresh the Secret and restart the API.

The loopback k3d proxy sends port 18080 to Traefik port 80. Paths /api, /grafana and / go to the Go Service, Grafana and the static site respectively. /register/, /mobile/ and /infra/ are static frontend routes. Only the authenticated platform administrator can request live infrastructure state. The API never accepts arbitrary Kubernetes paths or shell instructions. Port 16443 is the separate, loopback-only Kubernetes control endpoint. Internal traffic uses the trusted local lab network. Do not put real meeting data here.

## Optional read-only inspection

```sh
kubectl --kubeconfig .lab/config --context k3d-meettheboss-lab get nodes
kubectl --kubeconfig .lab/config --context k3d-meettheboss-lab -n mtb-app get pods -o wide
kubectl --kubeconfig .lab/config --context k3d-meettheboss-lab -n mtb-app top pods
kubectl --kubeconfig .lab/config --context k3d-meettheboss-lab -n mtb-app describe hpa backend
kubectl --kubeconfig .lab/config --context k3d-meettheboss-lab -n mtb-monitoring get pods
```

Do not paste credentials, tokens or a kubeconfig into slides. Use `make accounts` privately before presenting.
