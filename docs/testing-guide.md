# How to run an experiment

Use only the generated accounts and the loopback URL. Open a terminal in the simulation directory. Run `make start`, then `make status`. Wait for two ready backend pods and a numerical HPA percentage. Close extra clients for measurements. Run **one** fault or load command at a time. The monitoring and infrastructure pages are useful for showing a scenario but add traffic. The three-pair benchmark should run without viewers.

Use `make dependencies` once if Python cannot import requests and Playwright. The full suite uses Chrome on macOS or Playwright Chromium on Linux. k6 must already be on PATH. Commands below work from fish.

| ID | Command | What to check |
|---|---|---|
| 01 | `make test-normal` | One session reads an identical record 20 times. Inspect the two instance names in summary.json. |
| 02 | `make test-provisioning` | Compare pod and deployment UIDs. Check the new role, empty calendar, defaults, quota and both server and client times. |
| 03 | `make test-isolation` | A cannot read, edit or cancel B's meeting, request its file or substitute B's workspace. Compare the report to SQL. Switch a member between two permitted spaces. Exercise transaction reuse and composite foreign keys. |
| 04 | `make test-autoscaling` | Run a k6 ramp from one to 5, 25, 50 and 100 VUs in 10 s stages. Hold 100 for 40 s. Observe CPU and ready replicas. |
| 05 | Same command, automatic second phase | Continue observing after k6 stops until two replicas remain. A run that never scales cannot measure scale-down. |
| 06 | `make test-healing` | The script verifies the pod's ReplicaSet and Deployment UID, deletes one backend pod, times a new ready copy and checks a shared record continuously. |
| 07 | `make test-worker-failure` | Stops one owned worker hosting a backend. Follow NotReady, EndpointSlice changes, new pod and worker restart. The worker starts again in a finally block. |
| 08 | `make test-rolling-update` | Deploy the prebuilt v2 and undo to v1. Compare the header values and continuity in requests.csv. |
| 09 | `make test-storage` | A fresh 12-byte quota receives four concurrent 5-byte uploads. Two should return 200 and two 413. Download and delete the two permitted objects. |
| 10 | `make test-sync` | Headless Chrome signs in to separate pages. Web creates, mobile edits, B receives neither change. Check screenshots and measured wait times. |
| 11 | `make test-noisy-neighbor` | B runs for 30 s alone and 30 s alongside A. B ramps toward 2 VUs. A ramps to 25 then 50. Compare B's P95, P99 and errors. |
| 12 | `make benchmark` | Six v1 trials alternate the order by pair. HPA is removed for the fixed runs and restored on exit. Budget roughly 10 minutes after setup. |

## Other controls

- `make test` runs the direct database checks, Go integration test, normal API calls, provisioning, isolation, storage, import and two-client browser flow. It does not inject faults.
- `make test-import` sends the mixed and valid samples, edits participants, cancels a meeting and verifies CSV export. `make test-workspace` uses browser forms and checks downloaded files. `make test-monitoring` verifies the read-only observer, live metrics, four Grafana dashboards and highlighted pod.
- `make load-light`, `make load-medium` and `make load-heavy` stop at 5, 25 and 100 VUs. The load profile sends a creation from VU 1 every 60 iterations, including its first. It also lists meetings, searches, filters dates, requests upcoming events and aggregates reports. These writes stay visible. Tests create additional synthetic tenants. Prefer the read-only benchmark for comparisons.
- `make test-restart` deliberately stops the whole lab, starts it again and checks record and attachment hashes using the prior session. Keep other tests idle during this command.
- `make report` rebuilds the Markdown index and SVG charts. `make verify-evidence` recomputes raw counts, HTTP failures, mean, P95 and P99. `make export` packages the source and existing evidence locally, skipping local credentials, kubeconfig, binaries and dependencies.

## Evidence and interpretation

Every completed experiment writes a timestamped folder under `results/`. Read README.md first. configuration.json records the deployment and HPA configuration, environment.json records hardware and software, and summary.json includes UTC start and end times. resources.csv and pods.jsonl use sampled pod state. The events.json file contains namespace events still retained at collection time. Use timestamps to separate earlier activity. Requests during faults include errors with code 0 for client exceptions or timeouts. Each probe sleeps about 180 ms **after** the previous request. Slow requests reduce the number of observations.

The raw k6 points are compressed JSON lines. Metrics use real clients on this same laptop. The k6 HTTP failure threshold is below 2%. Read the actual count even on a passing run. Grafana uses a rolling one-minute estimate, while k6 measures the entire run from the client side. Their P95 values can differ. CPU is in millicores and memory in MiB. Newly ready pods may have no metrics yet. Short experiments may have only one resource sample.

For the comparative workload, each run starts with two ready copies, an 18 s quiet interval, an 8 s ramp to 5 VUs for warm-up and four 8 s stages to 5, 25, 50 and 100 VUs. The 32 s hold makes a 64 s measured trial. The five GET routes rotate in the same order with a 45 ms pause. The client count is controlled. Throughput changes as requests take longer. The harness compares the row count and hashes normalized meeting lists before and after each run. It excludes the time-derived phase and sorts participant IDs. Use fewer than 500 meetings for full list coverage. See the [k6 executor model](https://grafana.com/docs/k6/latest/using-k6/scenarios/executors/ramping-vus/).

If a command is interrupted, run `make status`. After a hard kill, use `make deploy` to restore v1 and HPA. The troubleshooting guide covers worker recovery. Never reset the entire Docker installation.
