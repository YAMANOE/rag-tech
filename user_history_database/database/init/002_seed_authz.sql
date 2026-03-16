INSERT INTO authz.roles (role_code, role_name, description)
VALUES
    ('super_admin', 'Super Administrator', 'Full platform administration including user provisioning and role control.'),
    ('admin', 'Administrator', 'Can upload regulations, edit metadata, approve versions, and access administrative functions.'),
    ('viewer', 'Viewer', 'Read-only access to conflict dashboards and the Arabic regulatory chatbot.')
ON CONFLICT (role_code) DO NOTHING;

INSERT INTO authz.permissions (permission_code, description, resource_type, action_type)
VALUES
    ('regulation.upload', 'Upload new regulation source documents and parsed content.', 'regulation', 'create'),
    ('regulation.metadata.update', 'Edit regulation metadata and classification fields.', 'metadata', 'update'),
    ('regulation.version.approve', 'Approve regulation versions for publication in the system.', 'regulation_version', 'approve'),
    ('conflict.dashboard.read', 'View detected conflicts and conflict dashboard analytics.', 'conflict', 'read'),
    ('chatbot.query', 'Use the Arabic-capable regulatory chatbot in read-only mode.', 'chatbot', 'query'),
    ('audit.read', 'View audit log records and trace system actions.', 'audit', 'read'),
    ('user.manage_roles', 'Assign or revoke user roles.', 'user', 'assign')
ON CONFLICT (permission_code) DO NOTHING;

INSERT INTO authz.role_permissions (role_id, permission_id)
SELECT r.role_id, p.permission_id
FROM authz.roles r
JOIN authz.permissions p
    ON (
        r.role_code = 'super_admin'
    )
    OR (
        r.role_code = 'admin'
        AND p.permission_code IN (
            'regulation.upload',
            'regulation.metadata.update',
            'regulation.version.approve',
            'conflict.dashboard.read',
            'chatbot.query',
            'audit.read',
            'user.manage_roles'
        )
    )
    OR (
        r.role_code = 'viewer'
        AND p.permission_code IN (
            'conflict.dashboard.read',
            'chatbot.query'
        )
    )
ON CONFLICT (role_id, permission_id) DO NOTHING;

INSERT INTO authz.users (email, password_hash, full_name, email_verified_at)
VALUES
    ('superadmin@regtech.gov.jo', 'scrypt$regtechsuperadminsalt$54b45d6a90e89cbf32865bf7cc17904475b1b9b97a818e117550d8e7c9550b9bcf2d1895ca0f7de08ebfda87d72775c8ef9dabbbb30714c2fc1f2fa6b1f94c91', 'Platform Super Admin', NOW()),
    ('admin1@regtech.gov.jo', 'scrypt$regtechadminsalt$5071100433028975d86f62ac28d811b45f8450b94e0494f9d0b57d09fbc970244ded53888671bf68f68a2b826fdee1ce835812736cf4f23c3480088bbc90156d', 'Platform Admin', NOW()),
    ('viewer1@regtech.gov.jo', 'scrypt$regtechvieweronesalt$5e8e36bb3e57a36836312d14410a9fa2686d6cc13c5107db01fc735db8aefbe374adcc0ddf4724644412e55d82a8df74760bc6ecc1cfa7adb68fcf1cb050d238', 'Legal Analyst One', NOW()),
    ('viewer2@regtech.gov.jo', 'scrypt$regtechviewertwosalt$63372ba4ce3aa71e34b532bdcbf0e8f1fe0ecef75e1c1ac08c037e3c6f7ae7456ceb40a8e50c7c4257441d8ee32e8768088297ff9b9cf2a9033839dc8f6557e4', 'Legal Analyst Two', NOW())
ON CONFLICT (email) DO NOTHING;

INSERT INTO authz.user_roles (user_id, role_id, assigned_at, assignment_reason)
SELECT u.user_id, r.role_id, NOW(), 'Initial system bootstrap'
FROM authz.users u
JOIN authz.roles r
    ON (u.email = 'superadmin@regtech.gov.jo' AND r.role_code = 'super_admin')
    OR (u.email = 'admin1@regtech.gov.jo' AND r.role_code = 'admin')
    OR (u.email = 'viewer1@regtech.gov.jo' AND r.role_code = 'viewer')
    OR (u.email = 'viewer2@regtech.gov.jo' AND r.role_code = 'viewer')
ON CONFLICT (user_id, role_id) DO NOTHING;

INSERT INTO authz.audit_logs (
    actor_user_id,
    actor_email,
    actor_role_code,
    action_code,
    entity_type,
    entity_id,
    entity_label,
    outcome,
    reason,
    details,
    nebula_space,
    nebula_tag,
    graph_reference
)
SELECT
    u.user_id,
    u.email,
    'admin',
    'regulation.version.approve',
    'regulation_version',
    'RG-2024-15-V3',
    'Official Gazette Regulation No. 15 of 2024 - Version 3',
    'success',
    'Approved after legal review',
    '{"source":"admin-console","notes":"Published after conflict review"}'::jsonb,
    'regulations_space',
    'regulation_version',
    'vid:RG-2024-15-V3'
FROM authz.users u
WHERE u.email = 'admin1@regtech.gov.jo'
  AND NOT EXISTS (
      SELECT 1
      FROM authz.audit_logs al
      WHERE al.action_code = 'regulation.version.approve'
        AND al.entity_id = 'RG-2024-15-V3'
  );
