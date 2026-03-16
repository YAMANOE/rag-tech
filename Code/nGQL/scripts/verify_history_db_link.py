from __future__ import annotations

import asyncio
import uuid

from sqlalchemy import text

from app.db.postgres import AsyncSessionLocal
from app.db.repository import (
    append_chat_exchange,
    get_session_messages,
    has_chatbot_query_permission,
)


async def main() -> None:
    async with AsyncSessionLocal() as db:
        query = text(
            """
            SELECT u.user_id
            FROM authz.users u
            JOIN authz.user_roles ur ON ur.user_id = u.user_id AND ur.revoked_at IS NULL
            JOIN authz.roles r ON r.role_id = ur.role_id
            JOIN authz.role_permissions rp ON rp.role_id = r.role_id
            JOIN authz.permissions p ON p.permission_id = rp.permission_id
            WHERE u.is_active = TRUE
              AND u.is_deleted = FALSE
              AND p.permission_code = 'chatbot.query'
            LIMIT 1
            """
        )
        result = await db.execute(query)
        user_id = str(result.scalar_one())

        can_query = await has_chatbot_query_permission(db, user_id)
        session_id = str(uuid.uuid4())

        await append_chat_exchange(
            db,
            session_id=session_id,
            user_id=user_id,
            user_message="history db link test",
            ai_reply="saved by nGQL repository",
        )
        await db.commit()

        history = await get_session_messages(db, session_id, user_id)

        print(f"user_id={user_id}")
        print(f"chatbot.query permission={can_query}")
        print(f"stored_messages={len(history)}")


if __name__ == "__main__":
    asyncio.run(main())
