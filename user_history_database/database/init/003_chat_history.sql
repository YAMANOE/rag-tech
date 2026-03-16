CREATE TABLE authz.chat_sessions (
    chat_session_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL,
    session_title TEXT,
    session_status VARCHAR(20) NOT NULL DEFAULT 'active',
    message_count INTEGER NOT NULL DEFAULT 0,
    last_message_preview TEXT,
    started_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_activity_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    metadata JSONB NOT NULL DEFAULT '{}'::JSONB,
    related_audit_log_id BIGINT,
    CONSTRAINT fk_chat_sessions_user
        FOREIGN KEY (user_id) REFERENCES authz.users(user_id) ON DELETE RESTRICT,
    CONSTRAINT fk_chat_sessions_related_audit_log
        FOREIGN KEY (related_audit_log_id) REFERENCES authz.audit_logs(audit_log_id) ON DELETE RESTRICT,
    CONSTRAINT chk_chat_sessions_status
        CHECK (session_status IN ('active', 'archived')),
    CONSTRAINT chk_chat_sessions_message_count
        CHECK (message_count >= 0)
);

COMMENT ON TABLE authz.chat_sessions IS 'Chat sessions for the regulatory RAG assistant. Sessions are retained permanently in the same PostgreSQL database as authorization and audit data.';
COMMENT ON COLUMN authz.chat_sessions.user_id IS 'Owning user. PDPL right-to-erasure should be handled via targeted administrative DELETE for the specific user_id when legally approved.';
COMMENT ON COLUMN authz.chat_sessions.last_activity_at IS 'Denormalized session activity timestamp used to list a user''s chat history efficiently.';
COMMENT ON COLUMN authz.chat_sessions.last_message_preview IS 'Denormalized preview of the latest message for fast chat history listing without scanning partitions.';

CREATE TABLE authz.chat_messages (
    message_id UUID NOT NULL DEFAULT gen_random_uuid(),
    chat_session_id UUID NOT NULL,
    user_id UUID NOT NULL,
    message_role VARCHAR(20) NOT NULL,
    message_text TEXT NOT NULL,
    retrieval_context JSONB NOT NULL DEFAULT '{}'::JSONB,
    response_metadata JSONB NOT NULL DEFAULT '{}'::JSONB,
    related_audit_log_id BIGINT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (message_id, created_at),
    CONSTRAINT fk_chat_messages_session
        FOREIGN KEY (chat_session_id) REFERENCES authz.chat_sessions(chat_session_id) ON DELETE RESTRICT,
    CONSTRAINT fk_chat_messages_user
        FOREIGN KEY (user_id) REFERENCES authz.users(user_id) ON DELETE RESTRICT,
    CONSTRAINT fk_chat_messages_related_audit_log
        FOREIGN KEY (related_audit_log_id) REFERENCES authz.audit_logs(audit_log_id) ON DELETE RESTRICT,
    CONSTRAINT chk_chat_messages_role
        CHECK (message_role IN ('user', 'assistant')),
    CONSTRAINT chk_chat_messages_text
        CHECK (length(btrim(message_text)) > 0)
) PARTITION BY RANGE (created_at);

COMMENT ON TABLE authz.chat_messages IS 'Partitioned long-term store for user and assistant messages. Permanent retention is the default policy; no automatic deletion job should be implemented.';
COMMENT ON COLUMN authz.chat_messages.user_id IS 'Owning user for the message record. This supports targeted PDPL erasure by user_id and exceptional legal deletions without cross-database joins.';
COMMENT ON COLUMN authz.chat_messages.related_audit_log_id IS 'Optional link to an audit event when a message or response is relevant to a traceable workflow.';
COMMENT ON COLUMN authz.chat_messages.created_at IS 'Partition key. Time-based partitioning is essential for long-term performance, backup efficiency, and controlled archival of old chat history.';

CREATE OR REPLACE FUNCTION authz.ensure_chat_partition_for(target_ts timestamptz)
RETURNS void
LANGUAGE plpgsql
AS $$
DECLARE
    month_start timestamptz := date_trunc('month', target_ts AT TIME ZONE 'UTC') AT TIME ZONE 'UTC';
    month_end timestamptz := month_start + interval '1 month';
    part_name text := format('chat_messages_%s', to_char(month_start, 'YYYY_MM'));
BEGIN
    PERFORM pg_advisory_xact_lock(hashtext('authz.' || part_name));
    EXECUTE format(
        'CREATE TABLE IF NOT EXISTS authz.%I PARTITION OF authz.chat_messages FOR VALUES FROM (%L) TO (%L)',
        part_name,
        month_start,
        month_end
    );
END;
$$;

CREATE OR REPLACE FUNCTION authz.sync_chat_session_activity()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    UPDATE authz.chat_sessions
    SET
        last_activity_at = NEW.created_at,
        updated_at = NOW(),
        message_count = message_count + 1,
        last_message_preview = LEFT(NEW.message_text, 240)
    WHERE chat_session_id = NEW.chat_session_id;

    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_chat_sessions_set_updated_at
BEFORE UPDATE ON authz.chat_sessions
FOR EACH ROW
EXECUTE FUNCTION authz.set_updated_at();

CREATE TRIGGER trg_chat_messages_sync_session_activity
AFTER INSERT ON authz.chat_messages
FOR EACH ROW
EXECUTE FUNCTION authz.sync_chat_session_activity();

CREATE INDEX idx_chat_sessions_user_last_activity
    ON authz.chat_sessions (user_id, last_activity_at DESC, chat_session_id);

CREATE INDEX idx_chat_sessions_status_last_activity
    ON authz.chat_sessions (session_status, last_activity_at DESC);

CREATE INDEX idx_chat_messages_session_created_at
    ON authz.chat_messages (chat_session_id, created_at ASC, message_id);

CREATE INDEX idx_chat_messages_user_created_at
    ON authz.chat_messages (user_id, created_at DESC);

CREATE INDEX idx_chat_messages_related_audit_log
    ON authz.chat_messages (related_audit_log_id)
    WHERE related_audit_log_id IS NOT NULL;

COMMENT ON INDEX authz.idx_chat_sessions_user_last_activity IS 'Supports listing a user''s sessions sorted by most recent activity.';
COMMENT ON INDEX authz.idx_chat_messages_session_created_at IS 'Supports ordered history loading for one chat session for RAG context and UI display.';

SELECT authz.ensure_chat_partition_for(NOW());
SELECT authz.ensure_chat_partition_for(NOW() + interval '1 month');
