# Troubleshooting

Work from the lab directory. Start with `make doctor`, `make status` and `make logs`. Status needs the running dedicated cluster. Use the explicit read-only commands in the deployment guide.

| Symptom | What to inspect and do |
|---|---|
| Docker socket unavailable | Start the existing Docker application or ask the host administrator for access. Check `docker context ls`. Never send the lab to a remote daemon. |
| Port already in use or unknown lab label | Stop the setup. Check the owner and directory. Do not remove an unrelated container or change its ports. If .lab was lost, recover its original private files. |
| Missing k3d or invalid checksum | Check network access to the official release. Setup validates the binary against its pinned digest. A partial download must finish before it can run. |
| New cluster returns an empty response | Inspect kube-system events. First-run pulls can outlast the app rollout. Wait for CoreDNS, Traefik and the three Traefik service pods. Retry `make deploy` when ready. |
| Image import reports a missing digest | A multi-platform manifest can reference layers absent on this CPU. The monitoring loader exports the native platform explicitly. Check that Docker supports this option and all three nodes are running. |
| RLS returns no rows | A query without local workspace scope sees no protected rows. Run `make test-isolation` and check active membership. Never use the migration account to hide an authorization problem. |
| Attachment service exits | Check `docker logs --tail 40 mtb-lab-store`. The private file must belong to the container service UID. Setup copies it as UID 1000 with mode 0600. Retain the named volume. |
| 401, 403, 404 or 413 | Check session expiry, selected workspace, record visibility, 5 MiB upload limit and remaining quota respectively. Cross-tenant IDs can return 404. |
| Metrics pending or missing | Check `make status`. Metrics Server needs initial samples. The observer polls every five seconds. Prometheus needs two scrapes and real requests for rates. Light mode omits traffic history. |
| No scale-up | Look at HPA conditions, actual CPU, the 100m request, pod scheduling events, memory pressure and test length. A database-bound workload can stay under the target. Do not claim a scale event without evidence. |
| Many replicas after load | Wait for trailing samples and the 60 s downscale stabilization window. Do not start another two-replica baseline until it settles. |
| Test interrupted during worker stop | Inspect `docker ps -a` for the exact lab worker. Run `make restore-workers`, then `make status`. Use `make deploy` after an interrupted rollout or benchmark. |
| Missing browser | On Linux run `make dependencies`. On macOS use an existing Chrome installation. If system browser libraries are missing, ask before changing host packages. |
| Dependency issues after changing machines | Use the source archive on the new machine and run setup there. Never transfer local binaries, kubeconfig, node_modules or database volumes as a source bundle. |

During a database outage, first check the database container and its volume. Starting more API copies cannot recover durable state. Data recovery from media loss was outside the lab.
