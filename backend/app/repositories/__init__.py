"""Async SQLAlchemy 2.0 repositories using parameterized queries only."""
from __future__ import annotations

import math
from datetime import date
from typing import Any
from uuid import UUID

import numpy as np
from fastapi import HTTPException, status
from sqlalchemy import and_, exists, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.core.enums import (
    GenderEnum,
    IntentEnum,
    InterestedInEnum,
    TagKindEnum,
)
from app.db.models import (
    Block,
    Preference,
    Profile,
    Swipe,
    Tag,
    User,
)
from app.services.compatibility import (
    UserScoringVector,
    build_dealbreaker_vector,
    build_tag_vector,
)


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Compute great-circle distance in kilometers between two coarse coordinates."""
    r_earth = 6371.0
    d_lat = math.radians(lat2 - lat1)
    d_lon = math.radians(lon2 - lon1)
    a = (
        math.sin(d_lat / 2.0) ** 2
        + math.cos(math.radians(lat1))
        * math.cos(math.radians(lat2))
        * math.sin(d_lon / 2.0) ** 2
    )
    return 2.0 * r_earth * math.asin(min(1.0, math.sqrt(a)))


def _dob_cutoff_for_age(years: int) -> date:
    today = date.today()
    return date(today.year - years, today.month, min(today.day, 28))


def _compute_age(dob: date) -> int:
    today = date.today()
    return today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))


class MatchingRepository:
    """Repository executing indexed SQL hard filters and assembling NumPy scoring vectors."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_tag_labels(self) -> dict[int, str]:
        """Fetch {tag.id: tag.label} dictionary for explainable breakdowns."""
        stmt = select(Tag.id, Tag.label)
        rows = (await self._session.execute(stmt)).all()
        return {int(r[0]): str(r[1]) for r in rows}

    async def fetch_users_by_ids(self, user_ids: list[UUID]) -> dict[UUID, User]:
        """Hydrate User + Profile + Photos for a specific page of cached candidate IDs."""
        if not user_ids:
            return {}
        stmt = (
            select(User)
            .where(
                and_(
                    User.id.in_(user_ids),
                    User.is_active.is_(True),
                    User.is_verified.is_(True),
                    User.is_suspended.is_(False),
                )
            )
            .options(selectinload(User.profile), selectinload(User.photos))
        )
        rows = list((await self._session.execute(stmt)).scalars().all())
        return {u.id: u for u in rows if u.profile is not None and not u.profile.is_hidden}

    async def verify_swipe_eligibility(
        self, actor_id: UUID, target_id: UUID
    ) -> tuple[User, User]:
        """Verify both users exist, are active/verified/unblocked, and mutually eligible."""
        stmt = (
            select(User)
            .where(User.id.in_([actor_id, target_id]))
            .options(
                selectinload(User.profile),
                selectinload(User.preference),
                selectinload(User.user_tags),
                selectinload(User.personality),
                selectinload(User.values),
            )
        )
        users = {u.id: u for u in (await self._session.execute(stmt)).scalars().all()}
        actor = users.get(actor_id)
        target = users.get(target_id)
        if actor is None or actor.profile is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Actor profile is incomplete.",
            )
        if (
            target is None
            or target.profile is None
            or not target.is_active
            or not target.is_verified
            or target.is_suspended
            or target.profile.is_hidden
        ):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Target user is not available for matching.",
            )

        block_exists = (
            await self._session.execute(
                select(Block.id).where(
                    or_(
                        and_(Block.blocker_id == actor_id, Block.blocked_id == target_id),
                        and_(Block.blocker_id == target_id, Block.blocked_id == actor_id),
                    )
                )
            )
        ).scalar_one_or_none()
        if block_exists is not None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Cannot interact with a blocked profile.",
            )

        ap = actor.profile
        tp = target.profile
        actor_likes_target = ap.interested_in in (
            InterestedInEnum.BOTH,
            InterestedInEnum(tp.gender.value),
        )
        target_likes_actor = tp.interested_in in (
            InterestedInEnum.BOTH,
            InterestedInEnum(ap.gender.value),
        )
        intent_overlap = (
            ap.intent == IntentEnum.BOTH
            or tp.intent == IntentEnum.BOTH
            or ap.intent == tp.intent
        )
        if not (actor_likes_target and target_likes_actor and intent_overlap):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Target profile does not match gender or intent preferences.",
            )
        return actor, target

    async def fetch_hard_filtered_candidates(
        self, actor_id: UUID, pool_limit: int | None = None
    ) -> tuple[UserScoringVector, list[UserScoringVector], dict[UUID, User]]:
        """Execute SQL hard filters using indexed joins and return pure UserScoringVectors.

        Hard filters enforced in SQL:
        1. Both users active, verified, not suspended, profile not hidden
        2. Neither user has blocked the other
        3. Actor has not already swiped on target
        4. Gender / interested_in compatible in both directions
        5. Age within each user's preferred min/max range
        6. Coarse bounding-box & Haversine distance <= each user's max_distance_km
        7. Intent overlap (DATING / FRIENDSHIP / BOTH)
        8. Opt-in 5cm-bucketed height preference ranges (applied ONLY against profiles where
           share_height_weight = True so private heights cannot be binary-searched)
        """
        limit = pool_limit or settings.candidate_pool_limit
        actor_stmt = (
            select(User)
            .where(User.id == actor_id)
            .options(
                selectinload(User.profile),
                selectinload(User.preference),
                selectinload(User.user_tags),
                selectinload(User.personality),
                selectinload(User.values),
            )
        )
        actor = (await self._session.execute(actor_stmt)).scalar_one_or_none()
        if actor is None or actor.profile is None or actor.preference is None:
            raise ValueError("Actor profile and preferences must be completed first.")

        ap = actor.profile
        pref = actor.preference
        actor_age = _compute_age(actor.date_of_birth)

        max_dob = _dob_cutoff_for_age(pref.min_age)
        min_dob = _dob_cutoff_for_age(pref.max_age + 1)

        blocked_subq = select(Block.id).where(
            or_(
                and_(Block.blocker_id == actor_id, Block.blocked_id == User.id),
                and_(Block.blocker_id == User.id, Block.blocked_id == actor_id),
            )
        )
        swiped_subq = select(Swipe.id).where(
            and_(Swipe.actor_id == actor_id, Swipe.target_id == User.id)
        )

        allowed_target_genders: list[GenderEnum] = (
            [GenderEnum.MALE, GenderEnum.FEMALE]
            if ap.interested_in == InterestedInEnum.BOTH
            else [GenderEnum(ap.interested_in.value)]
        )
        allowed_target_interested_in: list[InterestedInEnum] = [
            InterestedInEnum(ap.gender.value),
            InterestedInEnum.BOTH,
        ]

        if ap.intent == IntentEnum.BOTH:
            allowed_intents = [IntentEnum.DATING, IntentEnum.FRIENDSHIP, IntentEnum.BOTH]
        else:
            allowed_intents = [ap.intent, IntentEnum.BOTH]

        deg_radius = float(pref.max_distance_km) / 111.0

        conditions = [
            User.id != actor_id,
            User.is_active.is_(True),
            User.is_verified.is_(True),
            User.is_suspended.is_(False),
            Profile.is_hidden.is_(False),
            ~exists(blocked_subq),
            ~exists(swiped_subq),
            Profile.gender.in_(allowed_target_genders),
            Profile.interested_in.in_(allowed_target_interested_in),
            Profile.intent.in_(allowed_intents),
            User.date_of_birth.between(min_dob, max_dob),
            Preference.min_age <= actor_age,
            Preference.max_age >= actor_age,
            Profile.coarse_lat.between(ap.coarse_lat - deg_radius, ap.coarse_lat + deg_radius),
            Profile.coarse_lon.between(ap.coarse_lon - deg_radius, ap.coarse_lon + deg_radius),
        ]

        # Height filter applies ONLY against opt-in shared height buckets (prevents side-channel probing)
        if pref.min_height_cm is not None:
            conditions.append(
                and_(
                    Profile.share_height_weight.is_(True),
                    Profile.height_cm.is_not(None),
                    Profile.height_cm >= pref.min_height_cm,
                )
            )
        if pref.max_height_cm is not None:
            conditions.append(
                and_(
                    Profile.share_height_weight.is_(True),
                    Profile.height_cm.is_not(None),
                    Profile.height_cm <= pref.max_height_cm,
                )
            )

        # Candidate's optional height preference checked against actor ONLY if actor opted in
        actor_shared_h = ap.height_cm if ap.share_height_weight else None
        conditions.append(
            or_(
                Preference.min_height_cm.is_(None),
                actor_shared_h >= Preference.min_height_cm if actor_shared_h is not None else False,
            )
        )
        conditions.append(
            or_(
                Preference.max_height_cm.is_(None),
                actor_shared_h <= Preference.max_height_cm if actor_shared_h is not None else False,
            )
        )

        stmt = (
            select(User)
            .join(Profile, Profile.user_id == User.id)
            .join(Preference, Preference.user_id == User.id)
            .where(and_(*conditions))
            .order_by(User.updated_at.desc(), User.id.asc())
            .limit(limit)
            .options(
                selectinload(User.profile),
                selectinload(User.photos),
                selectinload(User.preference),
                selectinload(User.user_tags),
                selectinload(User.personality),
                selectinload(User.values),
            )
        )

        raw_candidates = list((await self._session.execute(stmt)).scalars().all())
        candidate_users: list[User] = []
        for u in raw_candidates:
            if u.profile is None or u.preference is None:
                continue
            dist = haversine_km(
                ap.coarse_lat, ap.coarse_lon, u.profile.coarse_lat, u.profile.coarse_lon
            )
            if dist > min(pref.max_distance_km, u.preference.max_distance_km):
                continue
            candidate_users.append(u)

        actor_vec = self.to_scoring_vector(actor)
        cand_vecs = [self.to_scoring_vector(u) for u in candidate_users]
        user_map = {u.id: u for u in candidate_users}
        return actor_vec, cand_vecs, user_map

    @staticmethod
    def to_scoring_vector(user: User) -> UserScoringVector:
        hobbies_dict = {
            ut.tag_id: ut.importance
            for ut in user.user_tags
            if ut.kind == TagKindEnum.HOBBY
        }
        activities_dict = {
            ut.tag_id: ut.importance
            for ut in user.user_tags
            if ut.kind == TagKindEnum.ACTIVITY
        }
        pers_arr: np.ndarray[Any, np.dtype[np.float64]] | None = None
        if user.personality is not None:
            p = user.personality
            pers_arr = np.array(
                [
                    p.openness,
                    p.conscientiousness,
                    p.extraversion,
                    p.agreeableness,
                    p.neuroticism,
                ],
                dtype=np.float64,
            )

        vals_arr: np.ndarray[Any, np.dtype[np.float64]] | None = None
        if user.values is not None:
            v = user.values
            vals_arr = np.array(
                [
                    v.family_goals,
                    v.ambition,
                    v.religion_importance,
                    v.diet,
                    v.smoking,
                    v.drinking,
                    v.social_energy,
                    v.weekend_style,
                    v.financial_style,
                ],
                dtype=np.float64,
            )

        db_raw = user.preference.dealbreakers if user.preference else None
        return UserScoringVector(
            user_id=user.id,
            hobbies_weights=build_tag_vector(hobbies_dict),
            activities_weights=build_tag_vector(activities_dict),
            personality=pers_arr,
            values=vals_arr,
            dealbreaker_max_diff=build_dealbreaker_vector(db_raw),
        )
