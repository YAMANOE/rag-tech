INSERT INTO authz.chat_sessions (
    chat_session_id,
    user_id,
    session_title,
    metadata
)
SELECT
    '11111111-1111-1111-1111-111111111111',
    u.user_id,
    'استفسار حول تعارض التعليمات المعدلة',
    '{"channel":"web","language":"ar","purpose":"conflict-analysis"}'::jsonb
FROM authz.users u
WHERE u.email = 'viewer1@regtech.gov.jo'
ON CONFLICT (chat_session_id) DO NOTHING;

INSERT INTO authz.chat_sessions (
    chat_session_id,
    user_id,
    session_title,
    metadata
)
SELECT
    '22222222-2222-2222-2222-222222222222',
    u.user_id,
    'سؤال عن النسخة النافذة من النظام',
    '{"channel":"web","language":"ar","purpose":"version-check"}'::jsonb
FROM authz.users u
WHERE u.email = 'viewer2@regtech.gov.jo'
ON CONFLICT (chat_session_id) DO NOTHING;

INSERT INTO authz.chat_messages (
    message_id,
    chat_session_id,
    user_id,
    message_role,
    message_text,
    retrieval_context,
    created_at
)
SELECT
    '11111111-aaaa-aaaa-aaaa-111111111111',
    '11111111-1111-1111-1111-111111111111',
    u.user_id,
    'user',
    'ما هي المواد التي قد تتعارض مع التعديل الأخير على تعليمات الترخيص؟',
    '{"rag_query":"license amendment conflict search","sources":["RG-2024-15-V3"]}'::jsonb,
    '2026-03-12 08:00:00+00'
FROM authz.users u
WHERE u.email = 'viewer1@regtech.gov.jo'
ON CONFLICT (message_id, created_at) DO NOTHING;

INSERT INTO authz.chat_messages (
    message_id,
    chat_session_id,
    user_id,
    message_role,
    message_text,
    response_metadata,
    created_at
)
SELECT
    '11111111-bbbb-bbbb-bbbb-111111111111',
    '11111111-1111-1111-1111-111111111111',
    u.user_id,
    'assistant',
    'تم رصد تعارض محتمل بين المادة 7 المعدلة والمادة 12 من النسخة السابقة، مع وجود تعارض جزئي في متطلبات الترخيص.',
    '{"model":"regtech-rag-ar","citations":["RG-2024-15-V3","RG-2023-11-V2"]}'::jsonb,
    '2026-03-12 08:00:06+00'
FROM authz.users u
WHERE u.email = 'viewer1@regtech.gov.jo'
ON CONFLICT (message_id, created_at) DO NOTHING;

INSERT INTO authz.chat_messages (
    message_id,
    chat_session_id,
    user_id,
    message_role,
    message_text,
    retrieval_context,
    created_at
)
SELECT
    '11111111-cccc-cccc-cccc-111111111111',
    '11111111-1111-1111-1111-111111111111',
    u.user_id,
    'user',
    'اعرض لي ملخصا عربيا موجزا مع الإشارة إلى النسخة الأحدث.',
    '{"rag_query":"arabic summary latest version","sources":["RG-2024-15-V3","RG-2023-11-V2"]}'::jsonb,
    '2026-03-12 08:00:18+00'
FROM authz.users u
WHERE u.email = 'viewer1@regtech.gov.jo'
ON CONFLICT (message_id, created_at) DO NOTHING;

INSERT INTO authz.chat_messages (
    message_id,
    chat_session_id,
    user_id,
    message_role,
    message_text,
    response_metadata,
    created_at
)
SELECT
    '11111111-dddd-dddd-dddd-111111111111',
    '11111111-1111-1111-1111-111111111111',
    u.user_id,
    'assistant',
    'النسخة الأحدث هي RG-2024-15-V3، وهي تشدد شرط التحقق المسبق وتعدل نطاق الاستثناءات مقارنة بالنسخة السابقة.',
    '{"model":"regtech-rag-ar","citations":["RG-2024-15-V3"]}'::jsonb,
    '2026-03-12 08:00:24+00'
FROM authz.users u
WHERE u.email = 'viewer1@regtech.gov.jo'
ON CONFLICT (message_id, created_at) DO NOTHING;

INSERT INTO authz.chat_messages (
    message_id,
    chat_session_id,
    user_id,
    message_role,
    message_text,
    retrieval_context,
    created_at
)
SELECT
    '22222222-aaaa-aaaa-aaaa-222222222222',
    '22222222-2222-2222-2222-222222222222',
    u.user_id,
    'user',
    'ما هي النسخة النافذة حاليا من نظام الاعتماد المهني؟',
    '{"rag_query":"current effective version professional accreditation","sources":["RG-2025-04-V1"]}'::jsonb,
    '2026-03-12 09:15:00+00'
FROM authz.users u
WHERE u.email = 'viewer2@regtech.gov.jo'
ON CONFLICT (message_id, created_at) DO NOTHING;

INSERT INTO authz.chat_messages (
    message_id,
    chat_session_id,
    user_id,
    message_role,
    message_text,
    response_metadata,
    created_at
)
SELECT
    '22222222-bbbb-bbbb-bbbb-222222222222',
    '22222222-2222-2222-2222-222222222222',
    u.user_id,
    'assistant',
    'بحسب البيانات المفهرسة، النسخة النافذة حاليا هي RG-2025-04-V1 ولم يظهر لها إلغاء أو استبدال لاحق.',
    '{"model":"regtech-rag-ar","citations":["RG-2025-04-V1"]}'::jsonb,
    '2026-03-12 09:15:05+00'
FROM authz.users u
WHERE u.email = 'viewer2@regtech.gov.jo'
ON CONFLICT (message_id, created_at) DO NOTHING;
