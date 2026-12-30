# One application, many organizations

A tenant is an organization. A membership links a person to one tenant and one role. A user can have different roles in different workspaces. Choose a workspace in the sidebar. Changing it clears the client display and loads new data from the API.

| Role | Lab permissions |
|---|---|
| Platform administrator | Read infrastructure and global counts. No automatic workspace membership. |
| Owner | Manage meetings, participants and attachments, import and export, view reports and add existing accounts. |
| Administrative assistant | Same meeting, file and report actions. Cannot add workspace members. |
| Executive | Read the workspace, download authorized attachments and export reports. |
| Regular member | Read the workspace and reports. No write permission. |

Executives and members share read rights for this prototype. All active members see workspace-wide activity. Participant-only privacy and per-user read receipts are future work. There is no cross-workspace inbox.

```mermaid
sequenceDiagram
  participant Owner
  participant API
  participant DB as PostgreSQL
  Owner->>API: Submit organization and new account
  API->>API: Validate fields and hash password
  API->>DB: Begin transaction
  API->>DB: New inactive tenant and user
  API->>DB: Create four roles and owner membership
  API->>DB: Default settings and 10 MiB allowance
  API->>DB: Activate and issue session
  alt All steps succeed
    API->>DB: Commit
    API-->>Owner: Workspace and measured time
  else Invalid or duplicate
    API->>DB: Roll back
    API-->>Owner: Correct the form
  end
```

The new workspace starts with no meetings. Its timezone preference is Asia/Phnom_Penh and the saved reminder preference is 15 minutes. There is no reminder delivery service. The browser renders device-local meeting times. The database filters days in UTC. Use an unused email for registration. An owner adds an existing account under Settings for multi-workspace access. Kubernetes keeps serving the same deployment. A sustained traffic increase can separately trigger scaling.

```mermaid
sequenceDiagram
  participant Web
  participant API as Any API replica
  participant DB as Shared database
  participant Phone as Simulated phone
  Web->>API: Create a meeting
  API->>DB: Save meeting and notification together
  Phone->>API: Poll meetings and notifications
  API->>DB: Read using phone membership
  API-->>Phone: Current workspace records
  Phone->>API: Edit the meeting
  API->>DB: Update and notify
  Web->>API: Poll again
  API-->>Web: Updated record
```

The phone route is a responsive web simulation. It uses another login and the same REST API. Both clients refresh roughly every three seconds. Browser throttling, network delay and server load can extend the wait. The dashboard shows only the next five meetings. Use Meetings and search by title when many events overlap.
