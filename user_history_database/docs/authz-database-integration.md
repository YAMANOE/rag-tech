# RegTech Authorization Database Integration Guide

This document explains what has been implemented for the RegTech PostgreSQL database, what data it owns, and how other teammates should integrate with it from frontend, backend, and other data stores. The database is intentionally limited to authorization, user directory data, and audit logging. It does not store regulation content itself and does not replace Nebula Graph.

## 1. What We Built

We created a local PostgreSQL database for the RegTech platform with the following responsibilities:

- Store platform users
- Store roles and permissions
- Assign roles to users
- Record audit logs for security-sensitive and regulation-related actions
- Support external authentication through `external_subject_id`
- Keep authorization data separate from Nebula Graph and any other team database

Current local setup:

- Docker service: `postgres`
- Database name: `regtech_authz`
- Database user: `regtech_admin`
- Port: `5432`

Files created:

- [`docker-compose.yml`](/Users/ahmadhasasneh/Desktop/9XAI/Reg-Tech/reg-tech/docker-compose.yml)
- [`database/init/001_authz_schema.sql`](/Users/ahmadhasasneh/Desktop/9XAI/Reg-Tech/reg-tech/database/init/001_authz_schema.sql)
- [`database/init/002_seed_authz.sql`](/Users/ahmadhasasneh/Desktop/9XAI/Reg-Tech/reg-tech/database/init/002_seed_authz.sql)
- [`database/README.md`](/Users/ahmadhasasneh/Desktop/9XAI/Reg-Tech/reg-tech/database/README.md)

## 2. Database Scope and Ownership

This PostgreSQL database owns:

- User records for this project only
- Authorization data for this project only
- Audit trail records for actions performed in this project

This PostgreSQL database does not own:

- Regulation text
- Regulation ontology
- Articles, obligations, amendments, repeals, and cross-references
- Conflict graph data
- RAG embeddings or vector indexes

That domain data should remain in Nebula Graph and any related search or document stores.

## 3. High-Level Data Model

Main tables:

- `authz.users`
- `authz.roles`
- `authz.permissions`
- `authz.user_roles`
- `authz.role_permissions`
- `authz.audit_logs`
- `authz.password_reset_tokens`

Relationship summary:

- One user can have many roles through `authz.user_roles`
- One role can have many permissions through `authz.role_permissions`
- Audit logs reference the acting user through `actor_user_id`
- Audit logs can reference Nebula Graph objects using `entity_id`, `nebula_space`, `nebula_tag`, and `graph_reference`

## 4. Current Roles and Permissions

Seeded roles:

- `admin`
- `viewer`

Seeded permissions:

- `regulation.upload`
- `regulation.metadata.update`
- `regulation.version.approve`
- `conflict.dashboard.read`
- `chatbot.query`
- `audit.read`
- `user.manage_roles`

Role behavior:

- `admin`: upload regulations, update metadata, approve versions, view conflicts, use chatbot, read audit logs, manage user roles
- `viewer`: read-only access to conflict dashboard and chatbot

## 5. Table-by-Table Reference

### `authz.users`

Purpose:

- Stores the project user identity needed for authorization and traceability

Important columns:

- `user_id`: UUID primary key
- `email`: unique email address, main personal identifier
- `password_hash`: optional local password hash
- `external_subject_id`: optional external IAM subject identifier
- `full_name`: optional display name
- `is_active`: active access flag
- `is_deleted`: soft delete flag
- `email_verified_at`
- `last_login_at`
- `created_at`, `updated_at`, `deleted_at`
- `created_by`, `updated_by`, `deleted_by`

Notes:

- A user must have either `password_hash` or `external_subject_id`
- Email is unique and case-insensitive via `citext`

### `authz.roles`

Purpose:

- Stores application roles

Important columns:

- `role_id`
- `role_code`
- `role_name`
- `description`

### `authz.permissions`

Purpose:

- Stores permission definitions

Important columns:

- `permission_id`
- `permission_code`
- `resource_type`
- `action_type`

### `authz.user_roles`

Purpose:

- Maps users to roles

Important columns:

- `user_id`
- `role_id`
- `assigned_at`
- `assigned_by`
- `revoked_at`
- `revoked_by`

Notes:

- A role assignment can be revoked without deleting historical evidence

### `authz.role_permissions`

Purpose:

- Maps roles to permissions

Important columns:

- `role_id`
- `permission_id`
- `granted_at`
- `granted_by`

### `authz.audit_logs`

Purpose:

- Stores immutable-style audit events for traceability

Important columns:

- `audit_log_id`
- `event_id`
- `actor_user_id`
- `actor_email`
- `actor_role_code`
- `action_code`
- `entity_type`
- `entity_id`
- `entity_label`
- `outcome`
- `event_timestamp`
- `request_id`
- `session_id`
- `ip_address`
- `user_agent`
- `reason`
- `details`
- `previous_values`
- `new_values`
- `nebula_space`
- `nebula_tag`
- `graph_reference`

Notes:

- Regulation-related actions should always write an audit log entry
- `entity_id` is an application or graph identifier, not a PostgreSQL foreign key to regulation data

### `authz.password_reset_tokens`

Purpose:

- Optional support for local password reset

Notes:

- If authentication is fully external, this table can remain unused

## 6. How Frontend Should Use This

The frontend should not connect directly to PostgreSQL. It should call backend APIs that read from this database.

Frontend should expect these capabilities from the backend:

- Current user profile endpoint
- Current user roles endpoint
- Current user permissions endpoint
- Admin user management endpoints
- Audit log viewing endpoint for admins

Recommended frontend models:

```ts
type CurrentUser = {
  userId: string;
  email: string;
  fullName: string | null;
  isActive: boolean;
  roles: string[];
  permissions: string[];
};

type AuditLogEntry = {
  eventId: string;
  actionCode: string;
  entityType: string;
  entityId: string;
  entityLabel: string | null;
  outcome: "success" | "failure" | "denied";
  eventTimestamp: string;
  actorEmail: string | null;
  reason: string | null;
  details: Record<string, unknown>;
};
```

Frontend authorization guidance:

- Use permissions for UI gating, not just roles
- Treat frontend permission checks as UX only
- Always enforce authorization in the backend as the source of truth

Examples:

- Show regulation approval button only if user has `regulation.version.approve`
- Show audit page only if user has `audit.read`
- Show chatbot page if user has `chatbot.query`

## 7. How Backend Should Use This

Backend services should use this database as the source of truth for:

- User lookup
- Role lookup
- Permission resolution
- Audit logging

Recommended backend flow after external authentication:

1. Validate token with external IAM
2. Read IAM subject from token
3. Find local user by `external_subject_id` or approved email
4. Resolve active roles
5. Resolve permissions through `role_permissions`
6. Authorize API access
7. Write audit log for important actions

Recommended permission resolution query:

```sql
SELECT DISTINCT p.permission_code
FROM authz.users u
JOIN authz.user_roles ur
  ON ur.user_id = u.user_id
JOIN authz.roles r
  ON r.role_id = ur.role_id
JOIN authz.role_permissions rp
  ON rp.role_id = r.role_id
JOIN authz.permissions p
  ON p.permission_id = rp.permission_id
WHERE u.user_id = $1
  AND u.is_active = TRUE
  AND u.is_deleted = FALSE
  AND ur.revoked_at IS NULL;
```

Recommended current user query:

```sql
SELECT
    u.user_id,
    u.email,
    u.full_name,
    u.is_active,
    ARRAY_AGG(DISTINCT r.role_code) FILTER (WHERE ur.revoked_at IS NULL) AS roles
FROM authz.users u
LEFT JOIN authz.user_roles ur
    ON ur.user_id = u.user_id
LEFT JOIN authz.roles r
    ON r.role_id = ur.role_id
WHERE u.user_id = $1
GROUP BY u.user_id, u.email, u.full_name, u.is_active;
```

Audit logging rule:

- Any create, update, approve, delete, revoke, or denied access event touching regulations or user administration should write to `authz.audit_logs`

## 8. How Other Databases and Services Should Connect

This project will likely have at least two data domains:

- PostgreSQL for authorization and audit
- Nebula Graph for regulatory knowledge and relationships

Integration rule:

- Connect at the application layer, not with cross-database foreign keys

Use this pattern:

1. Backend authorizes user against PostgreSQL
2. Backend fetches regulation graph data from Nebula Graph
3. Backend returns a merged response to frontend
4. Backend writes audit record in PostgreSQL with references to Nebula Graph objects

Example:

- User approves a regulation version
- Backend checks permission `regulation.version.approve` in PostgreSQL
- Backend updates the regulation version status in Nebula Graph
- Backend inserts an audit event in PostgreSQL with:
  - `entity_type = 'regulation_version'`
  - `entity_id = 'RG-2024-15-V3'`
  - `nebula_space = 'regulations_space'`
  - `nebula_tag = 'regulation_version'`
  - `graph_reference = 'vid:RG-2024-15-V3'`

This keeps both systems decoupled and easier to evolve.

## 9. Local Development Commands

Start database:

```bash
docker compose up -d
```

Check container status:

```bash
docker compose ps
```

Open PostgreSQL shell:

```bash
docker compose exec -T postgres psql -U regtech_admin -d regtech_authz
```

List users:

```bash
docker compose exec -T postgres psql -U regtech_admin -d regtech_authz -c "SELECT user_id, email, full_name, is_active, is_deleted FROM authz.users ORDER BY email;"
```

List users with roles:

```bash
docker compose exec -T postgres psql -U regtech_admin -d regtech_authz -c "SELECT u.email, r.role_code, ur.assigned_at, ur.revoked_at FROM authz.users u JOIN authz.user_roles ur ON ur.user_id = u.user_id JOIN authz.roles r ON r.role_id = ur.role_id ORDER BY u.email, r.role_code;"
```

List permissions per role:

```bash
docker compose exec -T postgres psql -U regtech_admin -d regtech_authz -c "SELECT r.role_code, p.permission_code FROM authz.roles r JOIN authz.role_permissions rp ON rp.role_id = r.role_id JOIN authz.permissions p ON p.permission_id = rp.permission_id ORDER BY r.role_code, p.permission_code;"
```

View audit logs:

```bash
docker compose exec -T postgres psql -U regtech_admin -d regtech_authz -c "SELECT event_timestamp, actor_email, action_code, entity_type, entity_id, outcome FROM authz.audit_logs ORDER BY event_timestamp DESC;"
```

## 10. PDPL and Security Notes

Personal data currently stored:

- `email`
- optional `full_name`
- IP address and user agent in audit logs when captured

Security expectations:

- Do not expose `password_hash` in frontend or general admin list APIs
- Restrict audit log access to admins or audit-authorized staff
- Use hashed passwords only if local authentication is enabled
- Prefer external IAM and populate `external_subject_id`
- Use soft deletes for users to preserve legal traceability

PDPL-related implementation notes:

- Email is the main personal identifier
- User lifecycle events should be auditable
- Corrections to user data should update the user record and generate an audit event
- Deletion requests should usually mean deactivation plus controlled redaction, not blind hard deletion

## 11. Current Seed Data

The local seed file creates:

- 2 roles
- 7 permissions
- 3 example users
- role assignments for those users
- 1 sample audit event

Example users:

- `admin1@regtech.gov.jo`
- `viewer1@regtech.gov.jo`
- `viewer2@regtech.gov.jo`

These are bootstrap records for development only.

## 12. Recommended Next Steps

For backend teammates:

- Add migration tooling
- Add repository or service functions for permission resolution
- Add append-only guardrails for audit logs
- Add API endpoints for current user, user list, role assignment, and audit search

For frontend teammates:

- Build auth-aware route guards based on returned permissions
- Build admin user list and role assignment screens
- Build audit log explorer for admins
- Build conflict dashboard and chatbot pages using permission-driven UI gating

For graph and data teammates:

- Standardize `entity_type` and `graph_reference` formats used in audit logs
- Define shared identifiers for regulation versions and graph objects
- Keep Nebula Graph updates and PostgreSQL audit writes in the same application workflow

## 13. Important Boundary

This database is not the whole platform database. It is the security and audit boundary for the application.

Other teammates should treat it as:

- the source of truth for who the user is inside this project
- the source of truth for what the user is allowed to do
- the source of truth for audit history of regulated operations

They should not treat it as:

- the source of truth for regulation content
- the source of truth for graph relationships
- a shared user database for unrelated projects
