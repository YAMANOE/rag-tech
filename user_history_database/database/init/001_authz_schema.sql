CREATE EXTENSION IF NOT EXISTS pgcrypto;
CREATE EXTENSION IF NOT EXISTS citext;

CREATE SCHEMA IF NOT EXISTS authz;
COMMENT ON SCHEMA authz IS 'Authorization, user directory, and audit logging for the RegTech platform.';

CREATE TABLE authz.users (
    user_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email CITEXT NOT NULL,
    password_hash TEXT,
    external_subject_id TEXT,
    full_name TEXT,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    is_deleted BOOLEAN NOT NULL DEFAULT FALSE,
    email_verified_at TIMESTAMPTZ,
    last_login_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    created_by UUID,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_by UUID,
    deleted_at TIMESTAMPTZ,
    deleted_by UUID,
    deletion_reason TEXT,
    CONSTRAINT uq_users_email UNIQUE (email),
    CONSTRAINT uq_users_external_subject UNIQUE (external_subject_id),
    CONSTRAINT chk_users_email_format CHECK (
        email ~* '^[A-Z0-9._%+\-]+@[A-Z0-9.\-]+\.[A-Z]{2,}$'
    ),
    CONSTRAINT chk_users_delete_consistency CHECK (
        (is_deleted = FALSE AND deleted_at IS NULL AND deleted_by IS NULL)
        OR
        (is_deleted = TRUE AND deleted_at IS NOT NULL)
    ),
    CONSTRAINT chk_users_password_or_external CHECK (
        password_hash IS NOT NULL OR external_subject_id IS NOT NULL
    )
);

COMMENT ON TABLE authz.users IS 'Platform users. Contains only minimal personal data required for authorization and traceability.';
COMMENT ON COLUMN authz.users.email IS 'Primary personal identifier under PDPL.';
COMMENT ON COLUMN authz.users.password_hash IS 'Password hash if local login fallback is enabled; store Argon2id or bcrypt hash only.';
COMMENT ON COLUMN authz.users.external_subject_id IS 'Stable subject identifier from external IAM or SSO provider.';

CREATE TABLE authz.roles (
    role_id SMALLSERIAL PRIMARY KEY,
    role_code VARCHAR(50) NOT NULL,
    role_name VARCHAR(100) NOT NULL,
    description TEXT NOT NULL,
    is_system_role BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_roles_code UNIQUE (role_code)
);

CREATE TABLE authz.permissions (
    permission_id SMALLSERIAL PRIMARY KEY,
    permission_code VARCHAR(100) NOT NULL,
    description TEXT NOT NULL,
    resource_type VARCHAR(50) NOT NULL,
    action_type VARCHAR(50) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_permissions_code UNIQUE (permission_code),
    CONSTRAINT chk_permissions_resource_type CHECK (
        resource_type IN ('regulation', 'regulation_version', 'metadata', 'conflict', 'chatbot', 'audit', 'user', 'role')
    ),
    CONSTRAINT chk_permissions_action_type CHECK (
        action_type IN ('create', 'read', 'update', 'delete', 'approve', 'assign', 'manage', 'query')
    )
);

CREATE TABLE authz.user_roles (
    user_id UUID NOT NULL,
    role_id SMALLINT NOT NULL,
    assigned_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    assigned_by UUID,
    revoked_at TIMESTAMPTZ,
    revoked_by UUID,
    assignment_reason TEXT,
    PRIMARY KEY (user_id, role_id),
    CONSTRAINT fk_user_roles_user FOREIGN KEY (user_id) REFERENCES authz.users(user_id),
    CONSTRAINT fk_user_roles_role FOREIGN KEY (role_id) REFERENCES authz.roles(role_id),
    CONSTRAINT fk_user_roles_assigned_by FOREIGN KEY (assigned_by) REFERENCES authz.users(user_id),
    CONSTRAINT fk_user_roles_revoked_by FOREIGN KEY (revoked_by) REFERENCES authz.users(user_id),
    CONSTRAINT chk_user_roles_revocation CHECK (
        (revoked_at IS NULL AND revoked_by IS NULL)
        OR
        (revoked_at IS NOT NULL AND revoked_by IS NOT NULL)
    )
);

CREATE TABLE authz.role_permissions (
    role_id SMALLINT NOT NULL,
    permission_id SMALLINT NOT NULL,
    granted_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    granted_by UUID,
    PRIMARY KEY (role_id, permission_id),
    CONSTRAINT fk_role_permissions_role FOREIGN KEY (role_id) REFERENCES authz.roles(role_id),
    CONSTRAINT fk_role_permissions_permission FOREIGN KEY (permission_id) REFERENCES authz.permissions(permission_id),
    CONSTRAINT fk_role_permissions_granted_by FOREIGN KEY (granted_by) REFERENCES authz.users(user_id)
);

CREATE TABLE authz.audit_logs (
    audit_log_id BIGSERIAL PRIMARY KEY,
    event_id UUID NOT NULL DEFAULT gen_random_uuid(),
    actor_user_id UUID,
    actor_email CITEXT,
    actor_role_code VARCHAR(50),
    action_code VARCHAR(100) NOT NULL,
    entity_type VARCHAR(100) NOT NULL,
    entity_id TEXT NOT NULL,
    entity_label TEXT,
    outcome VARCHAR(20) NOT NULL DEFAULT 'success',
    event_timestamp TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    source_system VARCHAR(50) NOT NULL DEFAULT 'regtech-platform',
    request_id UUID,
    session_id TEXT,
    ip_address INET,
    user_agent TEXT,
    reason TEXT,
    details JSONB NOT NULL DEFAULT '{}'::JSONB,
    previous_values JSONB,
    new_values JSONB,
    nebula_space TEXT,
    nebula_tag TEXT,
    graph_reference TEXT,
    CONSTRAINT fk_audit_logs_actor FOREIGN KEY (actor_user_id) REFERENCES authz.users(user_id),
    CONSTRAINT chk_audit_logs_outcome CHECK (
        outcome IN ('success', 'failure', 'denied')
    )
);

COMMENT ON TABLE authz.audit_logs IS 'Immutable audit trail for all security-sensitive and regulation-related actions.';
COMMENT ON COLUMN authz.audit_logs.graph_reference IS 'Nebula Graph VID, edge ID, or application-side graph object reference.';

CREATE TABLE authz.password_reset_tokens (
    token_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL,
    token_hash TEXT NOT NULL,
    expires_at TIMESTAMPTZ NOT NULL,
    used_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    created_ip INET,
    CONSTRAINT fk_password_reset_user FOREIGN KEY (user_id) REFERENCES authz.users(user_id),
    CONSTRAINT uq_password_reset_token_hash UNIQUE (token_hash)
);

CREATE TABLE authz.refresh_tokens (
    token_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL,
    token_hash TEXT NOT NULL,
    expires_at TIMESTAMPTZ NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_used_at TIMESTAMPTZ,
    rotated_at TIMESTAMPTZ,
    revoked_at TIMESTAMPTZ,
    CONSTRAINT fk_refresh_tokens_user FOREIGN KEY (user_id) REFERENCES authz.users(user_id) ON DELETE CASCADE,
    CONSTRAINT uq_refresh_tokens_hash UNIQUE (token_hash)
);

ALTER TABLE authz.users
    ADD CONSTRAINT fk_users_created_by FOREIGN KEY (created_by) REFERENCES authz.users(user_id),
    ADD CONSTRAINT fk_users_updated_by FOREIGN KEY (updated_by) REFERENCES authz.users(user_id),
    ADD CONSTRAINT fk_users_deleted_by FOREIGN KEY (deleted_by) REFERENCES authz.users(user_id);

CREATE OR REPLACE FUNCTION authz.set_updated_at()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_users_set_updated_at
BEFORE UPDATE ON authz.users
FOR EACH ROW
EXECUTE FUNCTION authz.set_updated_at();

CREATE TRIGGER trg_roles_set_updated_at
BEFORE UPDATE ON authz.roles
FOR EACH ROW
EXECUTE FUNCTION authz.set_updated_at();

CREATE INDEX idx_users_active_not_deleted
    ON authz.users (is_active, is_deleted)
    WHERE is_deleted = FALSE;

CREATE INDEX idx_users_created_at
    ON authz.users (created_at DESC);

CREATE INDEX idx_user_roles_user_active
    ON authz.user_roles (user_id, revoked_at);

CREATE INDEX idx_user_roles_role_active
    ON authz.user_roles (role_id, revoked_at);

CREATE INDEX idx_role_permissions_permission_role
    ON authz.role_permissions (permission_id, role_id);

CREATE INDEX idx_audit_logs_actor_time
    ON authz.audit_logs (actor_user_id, event_timestamp DESC);

CREATE INDEX idx_audit_logs_entity_time
    ON authz.audit_logs (entity_type, entity_id, event_timestamp DESC);

CREATE INDEX idx_audit_logs_action_time
    ON authz.audit_logs (action_code, event_timestamp DESC);

CREATE INDEX idx_audit_logs_request_id
    ON authz.audit_logs (request_id);

CREATE INDEX idx_audit_logs_event_timestamp
    ON authz.audit_logs (event_timestamp DESC);

CREATE INDEX idx_audit_logs_details_gin
    ON authz.audit_logs USING GIN (details);

CREATE INDEX idx_password_reset_user_expires
    ON authz.password_reset_tokens (user_id, expires_at);

CREATE INDEX idx_refresh_tokens_user_active
    ON authz.refresh_tokens (user_id, expires_at)
    WHERE revoked_at IS NULL;
