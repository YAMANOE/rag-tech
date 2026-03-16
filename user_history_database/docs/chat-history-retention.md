## Chat History – Permanent Retention in Existing PostgreSQL Database

### Design Rationale

Chat history is stored in the same PostgreSQL database as users, roles, permissions, and audit logs because the chatbot is part of the same regulated platform boundary. Keeping this data together simplifies identity linkage, authorization checks, auditability, backup policy, and PDPL handling for user access and erasure requests.

Permanent retention was chosen deliberately. Chat sessions are not temporary application state. They are long-lived records that may be needed for continuity, legal review, operational traceability, and user reference. Automatic deletion is therefore not implemented.

### Schema (CREATE TABLE + partitioning)

Implementation files:

- [`database/init/003_chat_history.sql`](/Users/ahmadhasasneh/Desktop/9XAI/Reg-Tech/reg-tech/database/init/003_chat_history.sql)
- [`database/init/004_chat_history_sample_data.sql`](/Users/ahmadhasasneh/Desktop/9XAI/Reg-Tech/reg-tech/database/init/004_chat_history_sample_data.sql)

The design adds:

- `authz.chat_sessions`
- `authz.chat_messages`

Key points:

- `chat_sessions` stores one row per conversation
- `chat_messages` stores all user and assistant turns
- `chat_messages` is partitioned by `created_at` using monthly range partitions
- `user_id` is stored on both tables to support targeted PDPL erasure by user
- `related_audit_log_id` allows optional linkage to `authz.audit_logs`

Monthly partitioning is required because message volume will grow continuously and permanent retention would otherwise degrade query performance, maintenance time, and backup windows.

### Indexes

The main indexes support two operational paths:

- Load one session's messages in chronological order
- List one user's sessions by most recent activity

Implemented indexes:

- `idx_chat_messages_session_created_at`
- `idx_chat_messages_user_created_at`
- `idx_chat_sessions_user_last_activity`
- `idx_chat_sessions_status_last_activity`
- `idx_chat_messages_related_audit_log`

### Sample Data

The sample data creates:

- 2 chat sessions
- 6 messages total
- Arabic user and assistant turns aligned with the seeded users

Seeded users used:

- `viewer1@regtech.gov.jo`
- `viewer2@regtech.gov.jo`

### Example Queries

Retrieve full ordered session history:

```sql
SELECT
    message_id,
    message_role,
    message_text,
    retrieval_context,
    response_metadata,
    related_audit_log_id,
    created_at
FROM authz.chat_messages
WHERE chat_session_id = $1
ORDER BY created_at ASC, message_id ASC;
```

List a user's sessions with preview info:

```sql
SELECT
    cs.chat_session_id,
    cs.session_title,
    cs.session_status,
    cs.message_count,
    cs.last_message_preview,
    cs.started_at,
    cs.last_activity_at
FROM authz.chat_sessions cs
WHERE cs.user_id = $1
ORDER BY cs.last_activity_at DESC, cs.chat_session_id DESC;
```

### Retention & Scaling Notes

Expected long-term behavior:

- Session count will grow steadily
- Message count will grow much faster than session count
- Most high-frequency read traffic will target recent sessions and recent partitions

Monitoring needs:

- monitor partition count and future partition creation
- monitor row growth per month
- monitor index bloat on recent partitions
- monitor slow queries for session history retrieval
- monitor disk growth and backup duration

Scaling strategy:

- create monthly partitions ahead of time
- automate partition management with `pg_partman`
- keep recent partitions on primary fast storage
- detach very old partitions when needed for archival workflows
- move detached partitions to lower-cost cold storage if policy allows
- use read replicas for history-heavy reads and internal analytics

For this project, PostgreSQL remains the durable chat history store, while Nebula Graph remains the durable regulation knowledge store. They should be joined only in the application layer.
