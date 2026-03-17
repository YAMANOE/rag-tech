from __future__ import annotations

import json
from typing import Any

from redis.asyncio import Redis

from app.core.config import settings


_redis_client: Redis | None = None


def _get_client() -> Redis:
    global _redis_client
    if _redis_client is None:
        _redis_client = Redis.from_url(settings.redis_url, decode_responses=True)
    return _redis_client


async def cache_get_json(key: str) -> dict[str, Any] | None:
    if settings.chat_cache_ttl_seconds <= 0:
        return None

    try:
        value = await _get_client().get(key)
        if not value:
            return None
        parsed = json.loads(value)
        if isinstance(parsed, dict):
            return parsed
    except Exception:
        return None
    return None


async def cache_set_json(key: str, value: dict[str, Any]) -> None:
    if settings.chat_cache_ttl_seconds <= 0:
        return

    try:
        payload = json.dumps(value, ensure_ascii=False)
        await _get_client().setex(key, settings.chat_cache_ttl_seconds, payload)
    except Exception:
        return
