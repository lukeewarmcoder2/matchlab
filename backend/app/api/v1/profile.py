"""Profile endpoints: GET/PUT /profile and photo upload with EXIF stripping and moderation."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.core.redis import get_redis_client
from app.core.security import get_current_user_claims, verify_csrf_double_submit
from app.db.models import Photo, Profile, User
from app.db.session import get_db_session
from app.schemas import PhotoResponse, ProfileResponse, ProfileUpdateRequest
from app.services.auth import encode_coarse_geohash
from app.services.matching import MatchingService, build_profile_response
from app.services.moderation import StubPhotoModerationService, sanitize_and_reencode_photo

router = APIRouter(prefix="/profile", tags=["profile"])


@router.get("", response_model=ProfileResponse)
async def get_my_profile(
    claims: dict[str, Any] = Depends(get_current_user_claims),
    session: AsyncSession = Depends(get_db_session),
) -> ProfileResponse:
    """Return authenticated user's profile including private 5cm-bucketed height/weight settings."""
    user_id = UUID(str(claims["sub"]))
    stmt = (
        select(User)
        .where(User.id == user_id)
        .options(selectinload(User.profile), selectinload(User.photos))
    )
    user = (await session.execute(stmt)).scalar_one_or_none()
    if user is None or user.profile is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Profile not found")
    return build_profile_response(user, is_self=True)


@router.put(
    "",
    response_model=ProfileResponse,
    dependencies=[Depends(verify_csrf_double_submit)],
)
async def update_my_profile(
    payload: ProfileUpdateRequest,
    claims: dict[str, Any] = Depends(get_current_user_claims),
    session: AsyncSession = Depends(get_db_session),
    redis_client: Any = Depends(get_redis_client),
) -> ProfileResponse:
    """Update profile fields, coarse location geohash, and optional 5cm-bucketed height."""
    user_id = UUID(str(claims["sub"]))
    stmt = (
        select(User)
        .where(User.id == user_id)
        .options(selectinload(User.profile), selectinload(User.photos))
    )
    user = (await session.execute(stmt)).scalar_one_or_none()
    if user is None or user.profile is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Profile not found")

    p: Profile = user.profile
    p.display_name = payload.display_name
    p.gender = payload.gender
    p.interested_in = payload.interested_in
    p.intent = payload.intent
    p.city = payload.city
    p.coarse_lat = round(payload.coarse_lat, 1)
    p.coarse_lon = round(payload.coarse_lon, 1)
    p.geohash_5 = encode_coarse_geohash(payload.coarse_lat, payload.coarse_lon)
    p.bio = payload.bio
    p.is_hidden = payload.is_hidden
    p.height_cm = payload.height_cm
    p.weight_kg = payload.weight_kg
    p.share_height_weight = payload.share_height_weight

    await session.flush()
    await MatchingService(session, redis_client).invalidate_user_cache(user_id)
    return build_profile_response(user, is_self=True)


@router.post(
    "/photos",
    response_model=PhotoResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_csrf_double_submit)],
)
async def upload_profile_photo(
    position: int = 0,
    file: UploadFile = File(...),
    claims: dict[str, Any] = Depends(get_current_user_claims),
    session: AsyncSession = Depends(get_db_session),
) -> PhotoResponse:
    """Validate, strip EXIF/GPS, re-encode to WebP, run moderation hook, and upsert photo slot."""
    if not (0 <= position < 6):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Photo position must be between 0 and 5 (maximum 6 photos).",
        )
    user_id = UUID(str(claims["sub"]))
    raw_bytes = await file.read()
    try:
        sanitized_bytes, storage_key = sanitize_and_reencode_photo(raw_bytes)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    moderator = StubPhotoModerationService()
    mod_status = await moderator.evaluate_photo(sanitized_bytes, storage_key)

    existing_photo = (
        await session.execute(
            select(Photo).where(Photo.user_id == user_id, Photo.position == position)
        )
    ).scalar_one_or_none()
    if existing_photo is not None:
        existing_photo.storage_key = storage_key
        existing_photo.url = f"{settings.s3_endpoint_url}/{settings.s3_bucket_name}/{storage_key}"
        existing_photo.moderation_status = mod_status
        photo = existing_photo
    else:
        photo = Photo(
            user_id=user_id,
            storage_key=storage_key,
            url=f"{settings.s3_endpoint_url}/{settings.s3_bucket_name}/{storage_key}",
            position=position,
            moderation_status=mod_status,
        )
        session.add(photo)
    await session.flush()
    return PhotoResponse.model_validate(photo) if hasattr(PhotoResponse, "model_validate") else PhotoResponse.from_orm(photo)
