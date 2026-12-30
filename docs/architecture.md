# MeetTheBoss infrastructure prototype

Paragon International University • BSc Computer Science • two students

This independent lab tests the proposal. It does not establish that the final platform has shipped.

```mermaid
flowchart LR
  W[Web] --> T[Traefik]
  M[Mobile simulator] --> T
  K[k6] --> T
  T --> F[Next.js static client]
  T --> B[Shared Go API replicas]
  B --> P[(PostgreSQL)]
  B --> S[(Private SeaweedFS S3)]
  G[Grafana] --> R[Prometheus]
  R --> B
  R --> O[Read-only observer]
  O --> A[Kubernetes API]
```

A shared modular monolith keeps transactions simple. The two clients use separate sessions and poll the same API. Serving a Next static export removes the need for a Node server at runtime. Go handles authorization, tenant provisioning, scheduling, files, notifications and reports. PostgreSQL is the durable source of truth. S3 holds attachment bytes. A row lock serializes quota changes within a workspace. One tenant is a set of rows, never a deployment.

Use a private Docker bridge for the K3s nodes and the two stateful containers. Resolve their current bridge IPs on deployment. Neither data service needs a host port. Named volumes survive stop. Traefik publishes only on loopback. A separate observer reads bounded Kubernetes resources. Metrics Server feeds the HPA. Prometheus keeps short history for Grafana. Light mode omits the latter two. A single laptop shares CPU, RAM and failure risk across all nodes and storage. Estimate 3–5 GiB VM memory, 1–4 cores during ordinary use and 8–15 GiB disk including build cache. Measure before extrapolating.

## Compatibility references

- [k3d create](https://k3d.io/stable/usage/commands/k3d_cluster_create/) supports network selection, API binding and isolated kubeconfig options. [K3s packaged components](https://docs.k3s.io/installation/packaged-components) include Traefik and Metrics Server.
- [HPA](https://kubernetes.io/docs/tasks/run-application/horizontal-pod-autoscale/) uses measured CPU relative to requests. Check metrics before applying it.
- [PostgreSQL row policies](https://www.postgresql.org/docs/18/ddl-rowsecurity.html) require attention to owner and bypass privileges. [SeaweedFS S3](https://github.com/seaweedfs/seaweedfs/wiki/Amazon-S3-API) supports a private S3 client with configured identities.
- [Static export](https://nextjs.org/docs/app/guides/static-exports) suits browser-side data fetching. [Grafana provisioning](https://grafana.com/docs/grafana/latest/administration/provisioning/) loads dashboards from files.
