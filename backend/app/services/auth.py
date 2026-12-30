"""Authentication service: signup (18+ gate, is_verified=False), login, rotating refresh tokens, and verification."""
from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from fastapi import HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.enums import InterestedInEnum
from app.core.rate_limit import rate_limiter
from app.core.security import (
     _decode_jwt,
    create_access_token,
    create_email_verification_token,
    create_password_reset_token,
    decode_email_verification_token,
    decode_password_reset_token,
    generate_csrf_token,
    generate_refresh_token,
    hash_password,
    hash_refresh_token,
    verify_password,
)
from app.db.models import Preference, Profile, RefreshToken, User
from app.schemas import LoginRequest, SignupRequest, TokenResponse


def encode_coarse_geohash(lat: float, lon: float) -> str:
    """Quantize latitude/longitude to coarse ~11km grid cell to protect exact user location."""
    q_lat = round(lat, 1)
    q_lon = round(lon, 1)
    return f"gh:{q_lat:+.1f}:{q_lon:+.1f}"


class AuthService:
    """Handles user registration, email verification, password reset, login lockout, and token rotation."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def signup(self, payload: SignupRequest) -> tuple[TokenResponse, str]:
        """Register a new 18+ user with is_verified=False, mint verification token, and issue session."""
        existing = (
            await self._session.execute(
                select(User).where(User.email == payload.email.lower())
            )
        ).scalar_one_or_none()
        if existing is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An account with this email already exists.",
            )

        user = User(
            email=payload.email.lower(),
            password_hash=hash_password(payload.password),
            date_of_birth=payload.date_of_birth,
            is_active=True,
            is_verified=False,
        )
        self._session.add(user)
        await self._session.flush()

        profile = Profile(
            user_id=user.id,
            display_name=payload.display_name,
            gender=payload.gender,
            interested_in=payload.interested_in or InterestedInEnum.FEMALE,
            intent=payload.intent,
            city=payload.city,
            coarse_lat=round(payload.coarse_lat, 1),
            coarse_lon=round(payload.coarse_lon, 1),
            geohash_5=encode_coarse_geohash(payload.coarse_lat, payload.coarse_lon),
            bio="",
        )
        preference = Preference(
            user_id=user.id,
            min_age=18,
            max_age=45,
            max_distance_km=50,
            dealbreakers={},
        )
        self._session.add_all([profile, preference])
        await self._session.flush()

        verify_token = create_email_verification_token(user.id, user.email)
        return await self._issue_token_pair(
            user, family_id=uuid.uuid4(), verification_token=verify_token
        )

    async def verify_email_token(self, token: str) -> User:
        """Decode signed email verification token and mark user as verified in DB."""
        decoded = decode_email_verification_token(token)
        user_id = UUID(str(decoded["sub"]))
        user = (
            await self._session.execute(select(User).where(User.id == user_id))
        ).scalar_one_or_none()
        if user is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
        user.is_verified = True
        await self._session.flush()
        return user

    async def create_password_reset(self, email: str) -> str | None:
        """Generate a single-use password reset token if the account exists and is active."""
        user = (
            await self._session.execute(select(User).where(User.email == email.lower()))
        ).scalar_one_or_none()
        if user is None or not user.is_active or user.is_suspended:
            return None
        return create_password_reset_token(user.id, user.password_hash)

    async def confirm_password_reset(self, token: str, new_password: str) -> None:
        """Verify single-use reset token, update Argon2id password hash, and revoke all refresh tokens."""
        try:
            unverified = _decode_jwt(token)
            user_id = UUID(str(unverified["sub"]))
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid or expired password reset token",
            ) from exc

        user = (
            await self._session.execute(select(User).where(User.id == user_id))
        ).scalar_one_or_none()
        if user is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

        # Verify token fingerprint matches current password_hash (single-use enforcement)
        decode_password_reset_token(token, user.password_hash)

        user.password_hash = hash_password(new_password)
        await self._session.execute(
            update(RefreshToken)
            .where(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=datetime.now(tz=UTC))
        )
        await self._session.flush()

    async def login(self, payload: LoginRequest) -> tuple[TokenResponse, str]:
        """Authenticate email + password with 15-minute observation window lockout protection."""
        email_key = payload.email.lower()
        await rate_limiter.check_login_lockout(email_key)

        user = (
            await self._session.execute(select(User).where(User.email == email_key))
        ).scalar_one_or_none()
        if user is None or not verify_password(payload.password, user.password_hash):
            await rate_limiter.record_failed_login(email_key)
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid email or password.",
            )

        if not user.is_active or user.is_suspended:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Account is suspended or deactivated.",
            )

        await rate_limiter.clear_failed_login(email_key)
        return await self._issue_token_pair(user, family_id=uuid.uuid4())

    async def rotate_refresh_token(self, raw_refresh_token: str) -> tuple[TokenResponse, str]:
        """Validate and rotate refresh token; commit family revocation BEFORE raising on reuse."""
        token_hash = hash_refresh_token(raw_refresh_token)
        record = (
            await self._session.execute(
                select(RefreshToken).where(RefreshToken.token_hash == token_hash)
            )
        ).scalar_one_or_none()

        if record is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid refresh token.",
            )

        now = datetime.now(tz=UTC)
        if record.revoked_at is not None:
            # Compromised token reuse detected: revoke entire family and COMMIT before raising!
            await self._session.execute(
                update(RefreshToken)
                .where(RefreshToken.family_id == record.family_id)
                .values(revoked_at=now)
            )
            await self._session.commit()
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Refresh token reuse detected; session family revoked.",
            )

        if record.expires_at < now:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Refresh token expired.",
            )

        record.revoked_at = now
        user = (
            await self._session.execute(select(User).where(User.id == record.user_id))
        ).scalar_one()
        return await self._issue_token_pair(user, family_id=record.family_id)

    async def revoke_refresh_token(self, raw_refresh_token: str | None) -> None:
        """Revoke refresh token on logout."""
        if not raw_refresh_token:
            return
        token_hash = hash_refresh_token(raw_refresh_token)
        await self._session.execute(
            update(RefreshToken)
            .where(RefreshToken.token_hash == token_hash)
            .values(revoked_at=datetime.now(tz=UTC))
        )

    async def _issue_token_pair(
        self,
        user: User,
        family_id: uuid.UUID,
        verification_token: str | None = None,
    ) -> tuple[TokenResponse, str]:
        access_token = create_access_token(user_id=user.id, role=user.role.value)
        raw_refresh, refresh_hash = generate_refresh_token()
        csrf_token = generate_csrf_token(str(user.id))

        rt = RefreshToken(
            user_id=user.id,
            token_hash=refresh_hash,
            family_id=family_id,
            expires_at=datetime.now(tz=UTC)
            + timedelta(days=settings.refresh_token_expire_days),
        )
        self._session.add(rt)
        await self._session.flush()

        return (
            TokenResponse(
                access_token=access_token,
                expires_in=settings.access_token_expire_minutes * 60,
                csrf_token=csrf_token,
                user_id=user.id,
                is_verified=user.is_verified,
                verification_token=verification_token,
            ),
            raw_refresh,
        )
