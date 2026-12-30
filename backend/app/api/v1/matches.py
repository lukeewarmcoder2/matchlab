"""Match feed and mutual matches endpoints."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.redis import get_redis_client
from app.core.security import get_current_user_claims
from app.db.models import Match, User
from app.db.session import get_db_session
from app.schemas import MutualMatchResponse, PaginatedMatchFeedResponse
from app.services.matching import MatchingService, build_profile_response

router = APIRouter(prefix="/matches", tags=["matches"])


@router.get("", response_model=PaginatedMatchFeedResponse)
async def get_match_feed(
    cursor: str | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=50),
    claims: dict[str, Any] = Depends(get_current_user_claims),
    session: AsyncSession = Depends(get_db_session),
    redis_client: Any = Depends(get_redis_client),
) -> PaginatedMatchFeedResponse:
    """Return cursor-paginated ranked compatibility match cards for the authenticated user."""
    user_id = UUID(str(claims["sub"]))
    service = MatchingService(session, redis_client)
    return await service.get_ranked_matches(actor_id=user_id, cursor=cursor, limit=limit)


@router.get("/mutual", response_model=list[MutualMatchResponse])
async def list_mutual_matches(
    claims: dict[str, Any] = Depends(get_current_user_claims),
    session: AsyncSession = Depends(get_db_session),
) -> list[MutualMatchResponse]:
    """List all active mutual matches where chat is unlocked."""
    user_id = UUID(str(claims["sub"]))
    stmt = select(Match).where(
        and_(
            Match.is_active.is_(True),
            or_(Match.user1_id == user_id, Match.user2_id == user_id),
        )
    )
    matches = list((await session.execute(stmt)).scalars().all())
    results: list[MutualMatchResponse] = []
    for m in matches:
        partner_id = m.user2_id if m.user1_id == user_id else m.user1_id
        partner = (
            await session.execute(
                select(User)
                .where(User.id == partner_id)
                .options(selectinload(User.profile), selectinload(User.photos))
            )
        ).scalar_one_or_none()
        if partner is None or partner.profile is None:
            continue
        results.append(
            MutualMatchResponse(
                match_id=m.id,
                partner=build_profile_response(partner, is_self=False),
                compatibility_score=m.compatibility_score,
                breakdown=m.breakdown_json,
                matched_at=m.created_at,
            )
        )
    return results
