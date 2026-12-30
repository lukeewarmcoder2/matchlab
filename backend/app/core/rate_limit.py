"""Redis sliding-window rate limiter and 15-minute observation window login lockout."""
from __future__ import annotations

import time
from collections.abc import Callable, Coroutine
from typing import Any

from fastapi import HTTPException, Request, status

SLIDING_WINDOW_LUA = """
local key = KEYS[1]
local now_ms = tonumber(ARGV[1])
local window_ms = tonumber(ARGV[2])
local max_requests = tonumber(ARGV[3])
local member = ARGV[4]

redis.call('ZREMRANGEBYSCORE', key, 0, now_ms - window_ms)
local current = redis.call('ZCARD', key)
if current >= max_requests then
    return 0
end
redis.call('ZADD', key, now_ms, member)
redis.call('PEXPIRE', key, window_ms)
return 1
"""

LOCKOUT_OBSERVATION_WINDOW_SECONDS = 900  # 15 minutes
LOCKOUT_THRESHOLD = 5


class SlidingWindowRateLimiter:
    """Redis-backed sliding window rate limiter with in-memory fallback for unit tests."""

    def __init__(self, redis_client: Any | None = None) -> None:
        self._redis = redis_client
        self._local_buckets: dict[str, list[float]] = {}
        # Maps key -> (attempts, window_expires_at, locked_until)
        self._failed_logins: dict[str, tuple[int, float, float]] = {}

    def set_redis_client(self, redis_client: Any | None) -> None:
        """Bind the live async Redis pool initialized during FastAPI lifespan."""
        self._redis = redis_client

    async def check_rate_limit(
        self, bucket_key: str, max_requests: int, window_seconds: int
    ) -> None:
        """Raise HTTP 429 if bucket_key exceeds max_requests within window_seconds."""
        now_ms = int(time.time() * 1000)
        window_ms = window_seconds * 1000
        if self._redis is not None:
            allowed = await self._redis.eval(
                SLIDING_WINDOW_LUA,
                1,
                f"rl:{bucket_key}",
                now_ms,
                window_ms,
                max_requests,
                f"{now_ms}:{id(self)}",
            )
            if not allowed:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Rate limit exceeded. Please try again shortly.",
                )
            return

        cutoff = now_ms - window_ms
        history = [ts for ts in self._local_buckets.get(bucket_key, []) if ts > cutoff]
        if len(history) >= max_requests:
            self._local_buckets[bucket_key] = history
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Rate limit exceeded. Please try again shortly.",
            )
        history.append(float(now_ms))
        self._local_buckets[bucket_key] = history

    async def check_login_lockout(self, account_identifier: str) -> None:
        """Enforce exponential backoff lockout when failed attempts >= 5 within 15-min window."""
        lock_key = f"lockout:block:{account_identifier}"
        now = time.time()
        if self._redis is not None:
            ttl = await self._redis.ttl(lock_key)
            if ttl and int(ttl) > 0:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail=f"Account temporarily locked due to failed logins. Retry in {ttl}s.",
                )
            return

        attempts, window_exp, locked_until = self._failed_logins.get(
            account_identifier, (0, 0.0, 0.0)
        )
        if now > window_exp:
            self._failed_logins.pop(account_identifier, None)
            return
        if attempts >= LOCKOUT_THRESHOLD and now < locked_until:
            remaining = max(1, int(locked_until - now))
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Account temporarily locked due to failed logins. Retry in {remaining}s.",
            )

    async def record_failed_login(self, account_identifier: str) -> None:
        """Increment failed login counter in a persistent 15-minute window and lock out at >=5."""
        count_key = f"lockout:count:{account_identifier}"
        lock_key = f"lockout:block:{account_identifier}"
        now = time.time()

        if self._redis is not None:
            attempts = int(await self._redis.incr(count_key))
            if attempts == 1:
                await self._redis.expire(count_key, LOCKOUT_OBSERVATION_WINDOW_SECONDS)
            if attempts >= LOCKOUT_THRESHOLD:
                backoff = min(900, 60 * (2 ** (attempts - LOCKOUT_THRESHOLD)))
                await self._redis.setex(lock_key, backoff, str(attempts))
                await self._redis.expire(
                    count_key, max(LOCKOUT_OBSERVATION_WINDOW_SECONDS, backoff)
                )
            return

        attempts, window_exp, locked_until = self._failed_logins.get(
            account_identifier, (0, 0.0, 0.0)
        )
        if now > window_exp:
            attempts = 0
            window_exp = now + LOCKOUT_OBSERVATION_WINDOW_SECONDS
            locked_until = 0.0

        attempts += 1
        if attempts >= LOCKOUT_THRESHOLD:
            backoff = min(900, 60 * (2 ** (attempts - LOCKOUT_THRESHOLD)))
            locked_until = now + backoff
            window_exp = max(window_exp, locked_until)
        self._failed_logins[account_identifier] = (attempts, window_exp, locked_until)

    async def clear_failed_login(self, account_identifier: str) -> None:
        """Reset failed login counter after successful authentication."""
        if self._redis is not None:
            await self._redis.delete(
                f"lockout:count:{account_identifier}",
                f"lockout:block:{account_identifier}",
            )
            return
        self._failed_logins.pop(account_identifier, None)


rate_limiter = SlidingWindowRateLimiter()


def rate_limit_dependency(
    scope: str, max_requests: int, window_seconds: int
) -> Callable[[Request], Coroutine[Any, Any, None]]:
    """Create a FastAPI route dependency enforcing a per-IP/user sliding window limit."""

    async def _enforce(request: Request) -> None:
        client_ip = request.client.host if request.client else "unknown"
        bucket = f"{scope}:{client_ip}"
        await rate_limiter.check_rate_limit(bucket, max_requests, window_seconds)

    return _enforce
