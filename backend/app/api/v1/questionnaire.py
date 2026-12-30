"""Compatibility questionnaire endpoint (hobbies, activities, Big Five, values, preferences)."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.redis import get_redis_client
from app.core.security import get_current_user_claims, verify_csrf_double_submit
from app.db.models import (
    PersonalityScore,
    Preference,
    TagKindEnum,
    UserTag,
    ValueAnswer,
)
from app.db.session import get_db_session
from app.schemas import QuestionnaireUpdateRequest
from app.services.compatibility import normalize_likert_big_five
from app.services.matching import MatchingService

router = APIRouter(prefix="/questionnaire", tags=["questionnaire"])


@router.put(
    "",
    dependencies=[Depends(verify_csrf_double_submit)],
)
async def save_questionnaire(
    payload: QuestionnaireUpdateRequest,
    claims: dict[str, Any] = Depends(get_current_user_claims),
    session: AsyncSession = Depends(get_db_session),
    redis_client: Any = Depends(get_redis_client),
) -> dict[str, Any]:
    """Save hobbies, 'Things I love to do', 20-item Big Five, values, and preferences; invalidate cache."""
    user_id = UUID(str(claims["sub"]))

    # Replace existing user_tags
    await session.execute(delete(UserTag).where(UserTag.user_id == user_id))
    new_tags: list[UserTag] = []
    for item in payload.hobbies:
        new_tags.append(
            UserTag(
                user_id=user_id,
                tag_id=item.tag_id,
                kind=TagKindEnum.HOBBY,
                importance=item.importance,
            )
        )
    for item in payload.activities:
        new_tags.append(
            UserTag(
                user_id=user_id,
                tag_id=item.tag_id,
                kind=TagKindEnum.ACTIVITY,
                importance=item.importance,
            )
        )
    session.add_all(new_tags)

    # Normalize 20-item Big Five Likert into 5 traits [O, C, E, A, N] in [0.0, 1.0]
    traits = normalize_likert_big_five(payload.big_five_likert)
    pers = (
        await session.execute(
            select(PersonalityScore).where(PersonalityScore.user_id == user_id)
        )
    ).scalar_one_or_none()
    if pers is None:
        pers = PersonalityScore(
            user_id=user_id,
            openness=float(traits[0]),
            conscientiousness=float(traits[1]),
            extraversion=float(traits[2]),
            agreeableness=float(traits[3]),
            neuroticism=float(traits[4]),
            raw_answers=payload.big_five_likert,
        )
        session.add(pers)
    else:
        pers.openness = float(traits[0])
        pers.conscientiousness = float(traits[1])
        pers.extraversion = float(traits[2])
        pers.agreeableness = float(traits[3])
        pers.neuroticism = float(traits[4])
        pers.raw_answers = payload.big_five_likert

    # Upsert ValueAnswer
    vals = (
        await session.execute(select(ValueAnswer).where(ValueAnswer.user_id == user_id))
    ).scalar_one_or_none()
    v_in = payload.values
    if vals is None:
        vals = ValueAnswer(user_id=user_id, **v_in.model_dump())
        session.add(vals)
    else:
        for k, v in v_in.model_dump().items():
            setattr(vals, k, v)

    # Upsert Preference (including optional private height/weight ranges & dealbreakers)
    pref = (
        await session.execute(select(Preference).where(Preference.user_id == user_id))
    ).scalar_one_or_none()
    p_in = payload.preferences
    if pref is None:
        pref = Preference(user_id=user_id, **p_in.model_dump())
        session.add(pref)
    else:
        for k, v in p_in.model_dump().items():
            setattr(pref, k, v)

    await session.flush()

    matching_service = MatchingService(session, redis_client)
    await matching_service.invalidate_user_cache(user_id)

    return {
        "status": "saved",
        "normalized_big_five": {
            "openness": round(float(traits[0]), 3),
            "conscientiousness": round(float(traits[1]), 3),
            "extraversion": round(float(traits[2]), 3),
            "agreeableness": round(float(traits[3]), 3),
            "neuroticism": round(float(traits[4]), 3),
        },
    }
