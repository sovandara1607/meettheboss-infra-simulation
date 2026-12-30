# What the lab measured

These are observations from 30 December 2026 on one arm64 Mac with 16 GiB RAM. Docker had 10 CPUs and 5.78 GiB. K3s ran one server and two workers in that VM. The data, accounts and workload are synthetic. This is evidence about an infrastructure prototype for MeetTheBoss.

## RQ1. Can organizations use a shared deployment without seeing each other's data?

The baseline contained three organizations with 10 memberships, 100 meetings and two private objects each. SQL and API tests passed. Foreign meeting reads, updates, cancellations and file requests returned 404. An unapproved workspace header and a read-only account attempting creation returned 403. A member switched between two permitted workspaces. The database rejected a cross-tenant participant. Reusing a connection after commit and rollback cleared the context.

A separate registration took 50.345 ms inside the server before commit and 53.5 ms at the client. The workspace started with an owner, default preferences, no meetings and 10 MiB free. Workload UIDs stayed unchanged. One registration is a demonstration, not a latency distribution.

With a 12-byte quota, two of four concurrent 5-byte uploads succeeded and two returned 413. Deleting the accepted files changed used bytes from 10 to 5 to 0. Signed access to the six original samples worked. Anonymous S3 requests returned 403.

This supports the tested access rules. It cannot prove the absence of every data leak. CPU, connections and disk remain shared.

## RQ2. How does horizontal scaling affect latency and throughput?

The independent scaling scenario ran for 80 seconds, including reads, search, date filtering, reports and 22 authorized creations. It recorded 105,732 HTTP requests, zero HTTP failures, 1,320.86 requests/s and a 13.39 ms client P95. The first four ready pods were sampled at 37.92 s and five at 53.72 s. The minimum returned after 90.72 s of observed cooldown. The 60-second downscale window is only one part of this delay.

Two setup details matter. Monitoring finished starting during this standalone ramp. k6 also warned about an unrecognized startVUs option. The observed range was 1–100 VUs. The script was corrected to use vus before the comparison series. The standalone ramp is excluded from the comparison.

### Controlled comparison

Series 20261230T110153 used v1, 123 meetings in A, the same normalized meeting digest and five read routes. Every trial began with two pods, an 18 s quiet interval and 8 s warm-up. The 64 s measured profile ramped through 5, 25, 50 and 100 VUs, then held 100 for 32 s. Three pairs ran in fixed/HPA, HPA/fixed, fixed/HPA order. Writes were excluded to keep the dataset constant. Both groups used the same shared database, network, resources and monitoring. Raw checks reproduced counts, failures, means and percentiles.

| Metric, mean of three trials | Two fixed | HPA 2–5 |
|---|---:|---:|
| Mean HTTP time, ms | 9.85 | 6.19 |
| P95, ms | 36.16 | 19.10 |
| P99, ms | 52.06 | 39.96 |
| Requests/s | 1,200.57 | 1,285.91 |
| HTTP error rate | 0% | 0% |
| Sum of reporting backend CPU, mCPU | 394.08 | 542.68 |
| Sum of reporting backend memory, MiB | 34.03 | 43.13 |
| Ready copies | 2.00 | 3.29 |
| First sample above two, s | No change | 37.90 |

The six measured windows contain 477,861 requests. The average P95 was 47.17% lower and throughput 7.11% higher with HPA. Sampled CPU and memory rose 37.71% and 26.73% respectively. The P95s were 42.13, 33.32 and 33.03 ms fixed, against 21.62, 15.57 and 20.12 ms with HPA. Percentiles are averaged per run. They are not a pooled percentile. Lower tail latency came with additional resource consumption.

The initial request of 100m allows a 70m target per pod. Idle CPU was around 1m. The fixed group approached its combined 1,000m CPU limit. The HPA group added capacity without reaching the 192 MiB memory ceiling per pod. These measurements support keeping the original CPU settings for teaching. They do not establish an optimal production configuration.

A short spike can end before scaling helps. New copies take time, create additional connections and can increase database pressure. A saturated database or ingress can dominate latency. A closed-loop test sends fewer requests when responses slow down. Equal VU profiles do not imply equal arrival rates. A stronger study would use independent clients, fixed arrival rates, longer steady phases, more randomized pairs and instrument database waits.

## RQ3. What survives a failure or change?

- The first replacement was observed after 0.14 s and ready at 0.84 s. The 33 requests sampled during pod deletion all succeeded.
- The stopped worker became NotReady at 48.85 s. Its endpoint disappeared at 48.89 s. A replacement was ready by 68.98 s and the restored worker was Ready by 72.23 s. Of 176 probes, 154 succeeded and 22 failed. The first and last failed samples were 50.44 s apart, with successful calls between them. This is a **Partial** result. The gap between failed samples is not continuous downtime.
- v2 completed at 6.06 s. The rollback completed 16.06 s from the start, including the observation pause. All 113 sampled requests succeeded. The version change was intentionally limited to a visible build identifier.
- The first two-client Chrome test observed web-to-phone propagation in 3.314 s and the return edit in 2.304 s. An unrelated organization did not receive the notification. This run overlapped the end of worker recovery. The separate post-restart run observed 3.311 s and 2.813 s respectively.

The full stop took 10.37 s and startup took 73.01 s. The original session retrieved identical meeting and file hashes after restart. The lifecycle resource sampling window starts after service restoration, so use the explicit stop and start durations for this test.

One worker incident overlapped a monitoring image import attempt. These are demonstrations, not repeatable estimates of incident rates. Pod replacement and planned application restarts do not measure database recovery after data loss.

## RQ4. Does a busy tenant affect its neighbor?

Tenant B's P95 went from 6.14 ms with B alone to 6.66 ms with A ramping toward 50 VUs. Its P99 rose from 8.17 to 11.77 ms. Mean time fell from 4.39 to 3.20 ms. Neither B run had an HTTP failure. One 30 s pair with changing capacity is insufficient to isolate a cause. Repeat under a fixed arrival rate, test per-tenant limits and include database utilization.

## Reading the evidence

Use [the evidence index](../results/README.md), [paired measurements](../results/20261230T110153-comparison.csv), [scaling chart](../results/scaling.svg) and [raw verification](../results/raw-verification.json). The comparison uses backend pod totals from kubectl top. Early CPU readings can include traffic from a previous interval, and newly started pods may lack samples. Totals exclude nodes, PostgreSQL, S3 and other components. All nodes share a kernel and physical resources. No availability-zone independence, high availability, security certification or cloud capacity is demonstrated.
