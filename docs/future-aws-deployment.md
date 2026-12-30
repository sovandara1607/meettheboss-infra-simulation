# A future cloud pilot

No AWS resources were created and no AWS credentials are needed for this lab. Student credits are a budget for a future approved experiment. Confirm eligibility, permitted services, credit expiry, region and current prices before creating anything. Use [AWS Budgets](https://docs.aws.amazon.com/cost-management/latest/userguide/budgets-managing-costs.html) for alerts. Alerts alone cannot guarantee a spending cap.

1. Agree on a pilot organization, consent, retention and access rules. Use synthetic data until the university approves real data. Define recovery time and acceptable data loss.
2. Start with a small container deployment. Consider ECS or a single controlled VM for a low-cost pilot. Choose EKS if Kubernetes itself is part of the approved research question and the team can pay for and maintain it. Compare the total cost of compute, networking, log retention, storage and backups.
3. Publish the static site over HTTPS. Put the API behind a TLS load balancer. Use private subnets for a managed PostgreSQL instance, limited security groups, secret rotation and encrypted connections. Exercise backup restore before considering [RDS Multi-AZ](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/Concepts.MultiAZ.html).
4. Replace SeaweedFS with private S3 and enable [Block Public Access](https://docs.aws.amazon.com/AmazonS3/latest/userguide/access-control-block-public-access.html). Use workload identities, file scanning, reconciliation and explicit retention. Avoid persistent access keys.
5. Remove diagnostic headers, lab routes, fixtures and shared passwords. Review sessions, MFA, account recovery, invitation expiry and tenant-level rate and connection limits. Add structured audit review, alerts and capacity tests.
6. Test independent hosts and availability zones with a separate load generator. Monitor the database and load balancer as well as API replicas. Compare against a simpler deployment. Publish evidence with the costs, exact workload, uncertainty and a teardown inventory.

Keep a student responsible for each resource. Verify that cost-bearing resources are stopped or removed after an approved pilot, including snapshots and public addresses. Never point the local fault scripts at AWS.
