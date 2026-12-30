"""Async Redis client lifecycle and FastAPI dependency injection."""
from __future__ import annotations

from typing import Any

from app.core.config import settings

try:
    import redis.asyncio as aioredis
except ImportError:
    aioredis = None  # type: ignore[assignment]

_redis_client: Any | None = None


async def init_redis_pool() -> Any | None:
    """Initialize global async Redis connection pool on application startup."""
    global _redis_client
    if aioredis is None:
        return None
    _redis_client = aioredis.from_url(
        settings.redis_url,
        encoding="utf-8",
        decode_responses=True,
    )
    return _redis_client


async def close_redis_pool() -> None:
    """Close global async Redis connection pool on application shutdown."""
    global _redis_client
    if _redis_client is not None:
        await _redis_client.close()
        _redis_client = None


def get_redis_client() -> Any | None:
    """FastAPI dependency returning the active async Redis client."""
    return _redis_client
