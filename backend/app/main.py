"""MatchLab FastAPI entrypoint with Redis lifespan wiring, strict CSP headers, and v1 routers."""
from __future__ import annotations

import logging
import time
from collections.abc import AsyncGenerator, Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1 import auth, chat, matches, profile, questionnaire, safety, swipes
from app.core.config import settings
from app.core.rate_limit import rate_limiter
from app.core.redis import close_redis_pool, init_redis_pool

logging.basicConfig(
    level=logging.INFO,
    format='{"ts":"%(asctime)s","level":"%(levelname)s","msg":"%(message)s"}',
)
logger = logging.getLogger("matchlab")


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncGenerator[None, None]:
    """Initialize async Redis pool on startup and wire into rate_limiter; close on shutdown."""
    redis_client = await init_redis_pool()
    rate_limiter.set_redis_client(redis_client)
    try:
        yield
    finally:
        rate_limiter.set_redis_client(None)
        await close_redis_pool()


def create_app() -> FastAPI:
    app = FastAPI(
        title=settings.app_name,
        version="1.0.0",
        description="18+ Compatibility-Matching API (DATING & FRIENDSHIP) powered by Vectorized NumPy",
        openapi_url=f"{settings.api_v1_prefix}/openapi.json",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-CSRF-Token"],
    )

    @app.middleware("http")
    async def security_headers_and_audit_log(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        t0 = time.perf_counter()
        response = await call_next(request)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        response.headers["Content-Security-Policy"] = (
            "default-src 'none'; frame-ancestors 'none';"
        )
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        # Log route path and latency only — never log query strings or PII
        logger.info(
            "method=%s path=%s status=%d latency_ms=%.2f",
            request.method,
            request.url.path,
            response.status_code,
            elapsed_ms,
        )
        return response

    @app.get("/health", tags=["health"])
    async def health_check() -> dict[str, str]:
        return {"status": "ok", "service": "matchlab-api", "version": "1.0.0"}

    prefix = settings.api_v1_prefix
    app.include_router(auth.router, prefix=prefix)
    app.include_router(profile.router, prefix=prefix)
    app.include_router(questionnaire.router, prefix=prefix)
    app.include_router(matches.router, prefix=prefix)
    app.include_router(swipes.router, prefix=prefix)
    app.include_router(chat.router, prefix=prefix)
    app.include_router(safety.router, prefix=prefix)

    return app


app = create_app()
