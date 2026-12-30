# Database isolation and its boundary

PostgreSQL stores every workspace in the same schema. Each organization has a UUID. Tenant-owned rows contain that UUID. A workspace's root row uses its own id. A meeting has a composite key of tenant and meeting. An attachment or participant must refer to a meeting with the **same** tenant. Participants and organizers must also refer to a membership in that tenant. Database checks reject negative usage, invalid dates, invalid roles and duplicate meetings at the same start with the same title.

```mermaid
sequenceDiagram
  participant C as Client
  participant A as Go API
  participant P as PostgreSQL
  C->>A: Session and selected workspace
  A->>P: Begin and look up session digest
  A->>P: Set local actor and tenant
  A->>P: Verify active membership and active tenant
  alt Access allowed
    A->>P: Scoped query with row policies
    P-->>A: Only matching rows
    A->>P: Commit and release connection
  else No access
    A->>P: Roll back and release
    A-->>C: Access denied
  end
```

## Two levels of enforcement

1. Go looks up the session before trusting any workspace choice. Membership is checked inside each workspace transaction. Only owners and assistants can modify meetings or files. Owners manage enrollment. The development administrator gets aggregate measurements through a separate route.
2. PostgreSQL enables and forces row-level security (RLS) on all tenant-owned tables. Policies test both row visibility and proposed values against the local context. Go also filters by tenant. The `mtb_runtime` account owns no tables and has neither superuser nor BYPASSRLS rights. It receives selected table and column privileges. See the [PostgreSQL policy rules](https://www.postgresql.org/docs/18/ddl-rowsecurity.html).

A transaction uses `set_config('mtb.tenant', value, true)`. The last argument limits the value to that transaction. Empty or unset scope produces SQL NULL and no tenant matches. Commit and rollback both end the scope. This matters because pgx lends the same connection to different users. The integration test sets the pool size to one and alternates tenants. The [settings reference](https://www.postgresql.org/docs/18/functions-admin.html) explains the local flag.

## Global operations

Users and sessions are global so a person can join multiple organizations. Direct runtime access to these tables is revoked. Restricted functions with a fixed search path perform credential lookup, session issue and lookup, workspace listing, provisioning, enrollment, directory lookup and administrator totals. A generated 32-byte session token is returned to the client. The database stores its digest with an eight-hour expiry. The client stores separate web, phone and infrastructure tokens in session storage. Logout revokes the session. The lab hashes passwords with bcrypt cost 10 and limits new passwords to 12–72 bytes. Demo users share a random development password. Never use these credentials elsewhere.

The private migration account creates tables, policies and functions. It is used by the setup and seed jobs, never supplied to the running backend. Security-definer functions can see data across workspaces, so keep them narrow and review them closely. This design trusts the API process. A compromised runtime credential could choose a different database setting or call a privileged helper. RLS catches missing filters and many programming mistakes. It does not isolate a hostile database client that can set its own context. Production work should separate identity administration, reduce function privileges further and test authorization independently.

## Storage integrity

An upload reserves bytes using one conditional SQL update. Concurrent writers wait on the same tenant's usage row. When a waiter continues, PostgreSQL rechecks the quota condition. The transaction then inserts the scoped file metadata and sends the object to the private bucket under a tenant UUID and a file UUID. It commits only after upload. An error rolls SQL back and attempts to remove the new object. Deletion commits the metadata and usage change before removing bytes. The browser receives bytes through the API, never a public object URL.

SQL and S3 cannot share one atomic commit. A crash can leave a private orphan or cause disagreement after an ambiguous commit. Production needs durable cleanup work and reconciliation. The quota covers logical file sizes, not all disk blocks.

## How to check

Run `make gotest`, `make test-isolation` and `make test-storage`. Look in backend/tests/isolation.sql for foreign reads, writes, participant constraints and both connection-release paths. Test failures should stop the command. Inspect the actual HTTP statuses in the timestamped evidence.

During restart validation the application received a separate S3 identity scoped to read and write the attachment bucket. The seed job retains the bucket-administration key outside Kubernetes. The browser workflow then uploaded, downloaded, verified and deleted a sample through the runtime identity. The raw filer and administration ports stay inside the dedicated Docker network. This bridge is a trusted boundary for lab containers, not protection against a compromised node.
