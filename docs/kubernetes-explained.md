# Kubernetes explained for the panel

Docker packages the executable and its files into an image. A container is a running copy of an image with isolated processes. In this project, Go and Next compile on the host to conserve VM resources. Multi-stage Dockerfiles copy only the Linux executable or static site into small runtime images.

Kubernetes compares the desired state with what is running and tries to close the gap. A **cluster** contains a control plane and machines called **nodes**. K3s packages Kubernetes into a small distribution. k3d starts K3s nodes as Docker containers on this laptop. The server runs control-plane components and can also run application pods. The two agents are workers. All three share one physical computer.

A **pod** is the smallest unit Kubernetes schedules. The backend pod holds one Go container. A **replica** is another copy of that template. A **Deployment** describes the image, replica count, resources and update rules. Its ReplicaSet maintains the number of copies. Namespaces group related resources.

```mermaid
flowchart TB
  subgraph K[meettheboss-lab]
    subgraph A[mtb-app]
      F[Frontend Deployment]
      B[Backend Deployment] --> P[2 to 5 API pods]
      H[HPA] --> B
    end
    subgraph M[mtb-monitoring]
      O[Observer]
      R[Prometheus] --> O
      G[Grafana] --> R
    end
    S[Metrics Server] --> H
    T[Traefik] --> F
    T --> P
  end
  P --> D[(PostgreSQL)]
  P --> X[(S3)]
```

A **Service** gives a stable name to a changing set of pods. **Ingress** defines HTTP routes. Traefik reads the rules and can send requests directly to the ready endpoints selected by a Service. The diagram shows the logical path. A connection does not have to pass through the Service IP.

```mermaid
flowchart LR
  C[Client] --> I[Traefik]
  I -->|API route| S[Backend Service endpoints]
  S --> A[Ready pod A]
  S --> B[Ready pod B]
  A --> DB[(Shared data)]
  B --> DB
```

**Load balancing** spreads calls across copies. It does not guarantee exactly equal counts or strict alternation. Session information and records must be shared because the next request may reach another pod. The lab returns X-Instance and X-Version so students can see the response source.

**Metrics Server** supplies recent CPU and memory usage. A **request** reserves scheduling capacity and provides the denominator for CPU utilization. A **limit** caps usage. A 100m CPU request means one tenth of one CPU core. At 70% the target is roughly 70m per backend pod. At 110%, the pod uses about 110m, well below the 500m limit. CPU above 100% of a request is possible.

```mermaid
flowchart LR
  L[Load] --> U[Pod CPU]
  U --> M[Metrics Server]
  M --> H[HPA compares mean to 70 percent]
  H --> D[Deployment desired replicas]
  D --> P[2 to 5 pods]
  P --> U
```

The Horizontal Pod Autoscaler (HPA) periodically calculates a desired count. With two pods at 110%, a simplified estimate is two times 110 divided by 70, rounded up to four. Tolerance, missing metrics, startup delays, rate limits and the stabilization window can change that decision. This lab uses a 60-second downscale window. It adds **application copies**. It never buys more machines or adds worker nodes.

A readiness probe determines whether a pod should receive traffic. A liveness probe detects a stuck process. The backend checks the database for readiness. It keeps liveness independent so that one database failure does not force every replica to restart.

```mermaid
flowchart LR
  D[Pod disappears] --> R[ReplicaSet sees shortfall]
  R --> S[Scheduler selects a node]
  S --> N[New container starts]
  N --> Q{Readiness passes}
  Q -->|Yes| E[Receives traffic]
  Q -->|Retry| N2[Wait for next check]
  N2 --> Q
```

Self-healing replaces lost copies. An unreachable node takes longer to detect than a deleted pod. A rolling update starts a new version before retiring old copies. The lab allows one extra copy and requests zero unavailable during rollout. A short pre-stop delay lets routing converge. Go then drains in-flight requests. Rollback restores the earlier image. Neither operation reverses database migrations.

If PostgreSQL stops, all replicas depend on it. Logins and business operations fail, and readiness eventually removes the pods from traffic. Storage loss affects attachments. Restoring an API pod cannot restore deleted rows, objects or a failed disk. Extra pods may even increase contention when a shared database, storage, ingress or the laptop is saturated.

Further reading includes the [Deployment guide](https://kubernetes.io/docs/concepts/workloads/controllers/deployment/) and [autoscaling algorithm](https://kubernetes.io/docs/tasks/run-application/horizontal-pod-autoscale/).
