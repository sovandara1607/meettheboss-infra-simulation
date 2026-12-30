# Panel questions and short answers

1. **What did you build?** An independent prototype that runs small meeting workflows to test shared infrastructure. The full FYP remains proposed.
2. **Why Kubernetes instead of Docker Compose?** We need to observe scheduling, replica replacement, rolling updates and CPU-driven scaling. Compose would be simpler for basic local development.
3. **Is Kubernetes necessary for a small organization?** Often no. A small deployment can be enough until measurable reliability, scaling or operational needs justify the extra work.
4. **Why a modular monolith?** Two students can deploy and debug one API. Separate modules still give authentication, meetings and files clear responsibilities.
5. **What is a tenant?** An organization with its own membership, settings, meetings and quota.
6. **Why not create a pod for every tenant?** A lightly used organization would reserve unnecessary resources. Adding a workspace takes a database transaction. The API scales with combined demand.
7. **Why share PostgreSQL?** All replicas need the latest durable state. A shared schema also reduces the migration and backup work for a small team.
8. **How do you prevent leakage?** Validate sessions and membership, authorize actions, scope SQL and enforce row policies and composite foreign keys. Test both denied and authorized operations.
9. **What if someone changes the workspace header?** The server checks the selected workspace against the signed-in user's active membership. An unapproved selection gets 403.
10. **Can a pooled connection retain a tenant?** A permanent session setting could leak. Our transaction-local value clears on commit or rollback. We tested alternating tenants on one connection.
11. **How do you protect files?** Use a private bucket. The API checks scoped metadata before using a tenant and file UUID to retrieve the object.
12. **Can concurrent uploads bypass quota checks?** The conditional update locks one usage row and checks the remaining quota. Two parallel 5-byte files fit in 12 bytes. A third cannot fit.
13. **What happens if SQL succeeds but object deletion fails?** The file becomes inaccessible through its metadata. A private orphan can remain. Production needs durable retries and reconciliation.
14. **How do clients stay synchronized?** They poll the shared REST API. The meeting and notification commit together. This phone page does not test a native Flutter build or push delivery.
15. **What happens when a pod fails?** Its ReplicaSet creates another copy. Traffic should go to ready endpoints. Already running requests may still fail.
16. **Why was losing a worker worse?** The cluster had to detect missing heartbeats and withdraw endpoints. Some calls went to an unreachable pod during that period.
17. **What happens when the database fails?** Database-backed requests fail across all API copies. Readiness eventually drops. Restoring access requires database recovery or failover.
18. **How does Kubernetes know when to scale?** Metrics Server provides recent usage. The HPA compares mean CPU utilization against the 70% target and changes desired replicas between two and five.
19. **Why can utilization exceed 100%?** The percentage uses requested CPU. A pod using 200m with a 100m request is at 200% of its request.
20. **Why does scale-down take time?** The controller retains recent recommendations to avoid rapid reversals. Collection and controller timing add delay.
21. **How did you measure scalability?** We kept the meeting list, version, duration, hardware and read mix constant, compared three pairs, and collected throughput, latency, errors and resources.
22. **What does P95 mean?** About 95% of sampled request durations are at or below that value. The slowest 5% can still be much slower.
23. **Can adding replicas hurt performance?** Yes. Startup, extra connections, cache pressure and competition for the same database or laptop can outweigh extra capacity.
24. **Does tenant isolation guarantee equal performance?** No. Row policies separate access. Fair resource allocation requires measures like tenant-specific limits and queuing.
25. **Did you prove high availability?** No. The laptop, Docker VM, ingress, database and local storage are shared points of failure. We observed specific recovery mechanisms.
26. **How would this change on AWS?** Choose a deployment service based on cost and operational needs. Add HTTPS, managed PostgreSQL, private S3, workload identities, backups and independent-host tests before making reliability claims.
27. **How do you know the graphs are real?** Prometheus scrapes the API and observer. The exported charts use timestamped samples. We recompute k6 percentiles and counts from raw files.
28. **What is the biggest research limitation?** The load client and all services share one computer. The results describe these synthetic workloads and settings. They cannot predict production capacity.
