"""Swipes endpoint: Like / Pass with rate limiting and mutual match detection."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rate_limit import rate_limit_dependency
from app.core.redis import get_redis_client
from app.core.security import get_current_user_claims, verify_csrf_double_submit
from app.db.session import get_db_session
from app.schemas import SwipeRequest, SwipeResponse
from app.services.matching import MatchingService

router = APIRouter(prefix="/swipes", tags=["swipes"])


@router.post(
    "",
    response_model=SwipeResponse,
    dependencies=[
        Depends(verify_csrf_double_submit),
        Depends(rate_limit_dependency("swipes", max_requests=60, window_seconds=60)),
    ],
)
async def submit_swipe(
    payload: SwipeRequest,
    claims: dict[str, Any] = Depends(get_current_user_claims),
    session: AsyncSession = Depends(get_db_session),
    redis_client: Any = Depends(get_redis_client),
) -> SwipeResponse:
    """Record a LIKE or PASS action; creates a mutual Match when both users LIKE each other."""
    user_id = UUID(str(claims["sub"]))
    service = MatchingService(session, redis_client)
    try:
        return await service.record_swipe(actor_id=user_id, payload=payload)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
