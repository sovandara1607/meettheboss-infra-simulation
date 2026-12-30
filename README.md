# MeetTheBoss infrastructure simulation

**Paragon International University · BSc Computer Science · two-student capstone**

Independent, local teaching prototype for *MeetTheBoss: A Multi-Tenant SaaS Platform for Meeting Information Management and Report Analytics*. This is a simulation of the proposed architecture. It uses synthetic records. No production repository, cloud account or real personal data is needed.

## First five minutes

1. Start Docker Desktop or the existing local Docker Engine.
2. Open a terminal in this directory. On the verified Mac, use `cd /Users/dara/development/MeetTheBoss/meettheboss-infra-simulation`.
3. Run these commands one at a time. On a fresh machine allow time for the first downloads. The [deployment guide](docs/deployment-guide.md) lists prerequisites and the lighter profile.

```sh
make doctor
make start
make status
make accounts
```

4. Visit [the web client](http://127.0.0.1:18080/) as `owner@a.test`. Use the generated **demo password** printed by the last command. Keep that output private.
5. Open [the mobile simulator](http://127.0.0.1:18080/mobile/) in a second window as `user1@a.test`. Open Meetings on the web, create a future meeting with a unique title and search for it on mobile. Edit it there. Wait about one polling interval for web to refresh.
6. Open [infrastructure](http://127.0.0.1:18080/infra/) as `admin@lab.test`. Run `make test-normal` to see two copies serve one record. In [Grafana](http://127.0.0.1:18080/grafana/) sign in as `admin` with the **separate Grafana password**. Open Dashboards.
7. Use `make stop` when done. Your meetings and objects stay on disk. Run `make start` to resume.

Never reuse a real password. All local secrets are generated under the ignored .lab directory. Do not copy it into a report. The optional source and evidence archive excludes it.

## Accounts and workspaces

| Organization | Owner | Staff naming |
|---|---|---|
| Paragon Demo University | owner@a.test | user1@a.test through user9@a.test |
| Government Demo Institution | owner@b.test | user1@b.test through user9@b.test |
| Private Demo Company | owner@c.test | user1@c.test through user9@c.test |

Per workspace, users 1–2 are assistants, 3–4 executives and 5–9 regular members. All synthetic accounts use the demo password. Initially each organization has 100 meetings, participants, notifications and two sample files. Real test runs leave additional synthetic workspaces and records. To demonstrate an empty fourth organization, open [registration](http://127.0.0.1:18080/register/) in a fresh tab or sign out first. Use a new .test address and at least 12 password characters. Settings lets the owner add an existing account to a second workspace.

## What runs

One k3d cluster called meettheboss-lab has one K3s server and two workers. Traefik provides one loopback entry point. A static Next.js frontend serves both clients. The shared Go API scales from two to five copies, targeting 70% of requested CPU. PostgreSQL and private SeaweedFS S3 run on a separate Docker bridge shared with the nodes. A read-only observer, Metrics Server, Prometheus and Grafana expose measurements. All nodes share one physical machine.

| Layer | Verified versions |
|---|---|
| Docker / Kubernetes | Docker 29.9.3, k3d 5.9.0, K3s 1.36.8+k3s1, kubectl 1.36.1, Traefik 3.8.1, Metrics Server 0.9.1 |
| Backend and data | Go 1.26.5, Gin 1.13.0, pgx 5.14.1, PostgreSQL 18.7, SeaweedFS 4.59, MinIO Go SDK 7.4.1 |
| Frontend | Node 26.10.0, npm 11.19.1, Next.js 16.5.3, React 19.3.1, TypeScript 5.9.3, Tailwind 4.3.5 |
| Measurements | Prometheus 3.17.0, Grafana 13.0.16, k6 2.2.0, Python 3.14.7, Playwright 1.60.0 |

## Test and demonstrate

On a fresh system run `make dependencies` for test packages. Start with `make test` and `make test-workspace`. Follow the [12-scenario command table](docs/testing-guide.md) for the separate workload and failure tests. Run them sequentially. Worker failure can briefly interrupt service. `make benchmark` needs roughly ten minutes of quiet time and temporarily changes only the lab HPA.

- [Measured results](results/README.md) and [interpretation](docs/research-evaluation.md)
- [Comparison chart](results/comparison.html) and [scaling timeline](results/scaling.svg)
- [Ten-minute, two-presenter script](docs/demo-script.md) and [28 questions](docs/panel-questions.md)
- [Design and diagram](docs/architecture.md), [Kubernetes basics](docs/kubernetes-explained.md), [multi-tenancy](docs/multi-tenancy.md) and [SQL isolation](docs/database-isolation.md)
- [Environment](docs/environment-audit.md), [checklist](docs/implementation-plan.md), [troubleshooting](docs/troubleshooting.md) and [future AWS pilot](docs/future-aws-deployment.md)

Run `make export` after tests to regenerate and verify the local ZIP. The results folder is intentionally ignored by Git. The supplied archive includes the measured results. On a clean source-only checkout the chart and result links become available after running the corresponding experiments and `make report`.

## Boundaries

The browser simulator polls the same REST API. It does not implement native mobile delivery. Lists are capped at 500 meetings and 100 recent notifications. The lab uses local HTTP, global demo accounts and workspace-wide visibility. Monitoring history is disposable. A single database, storage container or laptop failure can interrupt service. The experiment does not establish production security, high availability or an AWS capacity estimate.
