"""Matching orchestration service with Redis top-N read/write cache, cursor pagination, and race-safe swipes."""
from __future__ import annotations

import base64
import json
from datetime import date
from typing import Any
from uuid import UUID

from sqlalchemy import and_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.enums import SwipeActionEnum
from app.db.models import Match, Swipe, User
from app.repositories import MatchingRepository
from app.schemas import (
    CategoryBreakdownSchema,
    MatchCardResponse,
    PaginatedMatchFeedResponse,
    PhotoResponse,
    ProfileResponse,
    SwipeRequest,
    SwipeResponse,
)
from app.services.compatibility import score_candidates_vectorized


def build_profile_response(user: User, is_self: bool = False) -> ProfileResponse:
    """Serialize a User + Profile while enforcing height/weight privacy rules."""
    if user.profile is None:
        raise ValueError("User has no profile")
    p = user.profile
    today = date.today()
    age = (
        today.year
        - user.date_of_birth.year
        - ((today.month, today.day) < (user.date_of_birth.month, user.date_of_birth.day))
    )
    expose_metrics = is_self or p.share_height_weight
    photos = [
        PhotoResponse(
            id=ph.id,
            url=ph.url,
            position=ph.position,
            moderation_status=ph.moderation_status,
        )
        for ph in sorted(user.photos, key=lambda x: x.position)
    ]
    return ProfileResponse(
        user_id=user.id,
        display_name=p.display_name,
        age=age,
        gender=p.gender,
        interested_in=p.interested_in,
        intent=p.intent,
        city=p.city,
        bio=p.bio,
        is_hidden=p.is_hidden,
        photo_verified=p.photo_verified,
        height_cm=p.height_cm if expose_metrics else None,
        weight_kg=p.weight_kg if expose_metrics else None,
        share_height_weight=p.share_height_weight,
        photos=photos,
    )


class MatchingService:
    """Coordinates SQL hard filtering, NumPy scoring, Redis top-N read/write caching, and mutual matches."""

    def __init__(self, session: AsyncSession, redis_client: Any | None = None) -> None:
        self._session = session
        self._repo = MatchingRepository(session)
        self._redis = redis_client

    @staticmethod
    def _cache_key(user_id: UUID) -> str:
        return f"matchlab:top_matches:{user_id}"

    async def invalidate_user_cache(self, user_id: UUID) -> None:
        """Invalidate precomputed top-N match cache when questionnaire, preferences, or swipes change."""
        if self._redis is not None:
            await self._redis.delete(self._cache_key(user_id))

    async def get_ranked_matches(
        self, actor_id: UUID, cursor: str | None = None, limit: int = 20
    ) -> PaginatedMatchFeedResponse:
        """Return cursor-paginated ranked compatibility match cards, reading from Redis top-N cache first."""
        offset = 0
        if cursor:
            try:
                decoded = base64.urlsafe_b64decode(cursor.encode("ascii")).decode("utf-8")
                offset = max(0, int(decoded))
            except Exception:
                offset = 0

        cached_entries: list[dict[str, Any]] | None = None
        if self._redis is not None:
            raw_cached = await self._redis.get(self._cache_key(actor_id))
            if raw_cached:
                try:
                    cached_entries = json.loads(raw_cached)
                except Exception:
                    cached_entries = None

        if cached_entries is not None:
            total_cached = len(cached_entries)
            page_entries = cached_entries[offset : offset + limit]
            page_ids = [UUID(str(entry["candidate_id"])) for entry in page_entries]
            user_map = await self._repo.fetch_users_by_ids(page_ids)
            items: list[MatchCardResponse] = []
            for entry in page_entries:
                cid = UUID(str(entry["candidate_id"]))
                cand_user = user_map.get(cid)
                if cand_user is None:
                    continue
                items.append(
                    MatchCardResponse(
                        candidate=build_profile_response(cand_user, is_self=False),
                        compatibility=CategoryBreakdownSchema(**entry["compatibility"]),
                    )
                )
            next_offset = offset + limit
            next_cursor = (
                base64.urlsafe_b64encode(str(next_offset).encode("utf-8")).decode("ascii")
                if next_offset < total_cached
                else None
            )
            return PaginatedMatchFeedResponse(
                items=items,
                next_cursor=next_cursor,
                total_cached=total_cached,
            )

        # Cache miss: fetch full eligible candidate pool (up to candidate_pool_limit=10,000),
        # score and rank in NumPy, and cache top_n (200) in Redis.
        actor_vec, cand_vecs, user_map = await self._repo.fetch_hard_filtered_candidates(
            actor_id=actor_id, pool_limit=settings.candidate_pool_limit
        )
        tag_labels = await self._repo.get_tag_labels()
        breakdowns = score_candidates_vectorized(
            actor=actor_vec,
            candidates=cand_vecs,
            config=settings.scoring,
            tag_labels=tag_labels,
        )

        top_breakdowns = [
            b for b in breakdowns if b.final_score > 0.0
        ][: settings.match_top_n_cache_size]

        serializable_cache: list[dict[str, Any]] = []
        for b in top_breakdowns:
            comp_dict = {
                "final_score": b.final_score,
                "score_a_to_b": b.score_a_to_b,
                "score_b_to_a": b.score_b_to_a,
                "hobbies_score": b.hobbies_score,
                "activities_score": b.activities_score,
                "personality_score": b.personality_score,
                "values_score": b.values_score,
                "shared_hobbies": [
                    tag_labels.get(tid, f"Tag #{tid}") for tid in b.shared_hobby_tag_indices
                ],
                "shared_activities": [
                    tag_labels.get(tid, f"Tag #{tid}") for tid in b.shared_activity_tag_indices
                ],
                "why_you_match": b.why_you_match,
            }
            serializable_cache.append(
                {
                    "candidate_id": str(b.candidate_id),
                    "compatibility": comp_dict,
                }
            )

        if self._redis is not None:
            await self._redis.setex(
                self._cache_key(actor_id),
                settings.match_cache_ttl_seconds,
                json.dumps(serializable_cache),
            )

        page_slice = serializable_cache[offset : offset + limit]
        items = []
        for entry in page_slice:
            cid = UUID(str(entry["candidate_id"]))
            cand_user = user_map.get(cid)
            if cand_user is None:
                continue
            items.append(
                MatchCardResponse(
                    candidate=build_profile_response(cand_user, is_self=False),
                    compatibility=CategoryBreakdownSchema(**entry["compatibility"]),
                )
            )

        next_offset = offset + limit
        next_cursor = (
            base64.urlsafe_b64encode(str(next_offset).encode("utf-8")).decode("ascii")
            if next_offset < len(serializable_cache)
            else None
        )
        return PaginatedMatchFeedResponse(
            items=items,
            next_cursor=next_cursor,
            total_cached=len(serializable_cache),
        )

    async def record_swipe(self, actor_id: UUID, payload: SwipeRequest) -> SwipeResponse:
        """Verify target eligibility, record swipe idempotently, and create race-free mutual Match."""
        if actor_id == payload.target_user_id:
            raise ValueError("Cannot swipe on your own profile.")

        actor_user, target_user = await self._repo.verify_swipe_eligibility(
            actor_id=actor_id, target_id=payload.target_user_id
        )

        # Atomic idempotent swipe insert
        swipe_stmt = (
            pg_insert(Swipe)
            .values(
                actor_id=actor_id,
                target_id=payload.target_user_id,
                action=payload.action,
            )
            .on_conflict_do_nothing(constraint="uq_swipes_actor_target")
        )
        await self._session.execute(swipe_stmt)
        await self.invalidate_user_cache(actor_id)

        if payload.action != SwipeActionEnum.LIKE:
            return SwipeResponse(recorded=True, is_mutual_match=False)

        reverse_like = (
            await self._session.execute(
                select(Swipe.id).where(
                    and_(
                        Swipe.actor_id == payload.target_user_id,
                        Swipe.target_id == actor_id,
                        Swipe.action == SwipeActionEnum.LIKE,
                    )
                )
            )
        ).scalar_one_or_none()

        if reverse_like is None:
            return SwipeResponse(recorded=True, is_mutual_match=False)

        # Compute real compatibility score and breakdown via pure NumPy engine (never hardcoded)
        tag_labels = await self._repo.get_tag_labels()
        actor_vec = self._repo.to_scoring_vector(actor_user)
        target_vec = self._repo.to_scoring_vector(target_user)
        b = score_candidates_vectorized(
            actor_vec, [target_vec], settings.scoring, tag_labels=tag_labels
        )[0]
        breakdown_dict: dict[str, Any] = {
            "final_score": b.final_score,
            "score_a_to_b": b.score_a_to_b,
            "score_b_to_a": b.score_b_to_a,
            "hobbies_score": b.hobbies_score,
            "activities_score": b.activities_score,
            "personality_score": b.personality_score,
            "values_score": b.values_score,
            "shared_hobbies": [
                tag_labels.get(tid, f"Tag #{tid}") for tid in b.shared_hobby_tag_indices
            ],
            "shared_activities": [
                tag_labels.get(tid, f"Tag #{tid}") for tid in b.shared_activity_tag_indices
            ],
            "why_you_match": b.why_you_match,
        }

        u1, u2 = sorted([actor_id, payload.target_user_id], key=lambda u: u.int)
        # Race-safe ON CONFLICT DO NOTHING on uq_matches_user_pair
        match_insert = (
            pg_insert(Match)
            .values(
                user1_id=u1,
                user2_id=u2,
                compatibility_score=b.final_score,
                breakdown_json=breakdown_dict,
                is_active=True,
            )
            .on_conflict_do_nothing(constraint="uq_matches_user_pair")
        )
        await self._session.execute(match_insert)
        await self._session.flush()

        match_row = (
            await self._session.execute(
                select(Match).where(and_(Match.user1_id == u1, Match.user2_id == u2))
            )
        ).scalar_one()

        await self.invalidate_user_cache(payload.target_user_id)
        return SwipeResponse(
            recorded=True,
            is_mutual_match=True,
            match_id=match_row.id,
            compatibility_score=match_row.compatibility_score,
        )
