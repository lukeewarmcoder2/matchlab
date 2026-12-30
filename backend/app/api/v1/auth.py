"""Auth endpoints: signup, login, refresh, logout, email verification, password reset."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Cookie, Depends, HTTPException, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.rate_limit import rate_limit_dependency
from app.core.security import verify_csrf_double_submit
from app.db.session import get_db_session
from app.schemas import (
    EmailVerificationRequest,
    LoginRequest,
    PasswordResetConfirmRequest,
    PasswordResetRequest,
    SignupRequest,
    TokenResponse,
)
from app.services.auth import AuthService

router = APIRouter(prefix="/auth", tags=["auth"])


def _set_auth_cookies(
    response: Response, access_token: str, refresh_token: str, csrf_token: str
) -> None:
    is_prod = settings.environment == "production"
    response.set_cookie(
        key="matchlab_refresh",
        value=refresh_token,
        httponly=True,
        secure=is_prod,
        samesite="strict",
        max_age=settings.refresh_token_expire_days * 86400,
        path="/api/v1/auth",
    )
    response.set_cookie(
        key="matchlab_access",
        value=access_token,
        httponly=True,
        secure=is_prod,
        samesite="strict",
        max_age=settings.access_token_expire_minutes * 60,
        path="/api/v1",
    )
    response.set_cookie(
        key="matchlab_csrf",
        value=csrf_token,
        httponly=False,
        secure=is_prod,
        samesite="strict",
        max_age=settings.refresh_token_expire_days * 86400,
        path="/",
    )


@router.post(
    "/signup",
    response_model=TokenResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit_dependency("signup", max_requests=10, window_seconds=60))],
)
async def signup(
    payload: SignupRequest,
    response: Response,
    session: AsyncSession = Depends(get_db_session),
) -> TokenResponse:
    """Create a new 18+ user account (is_verified=False) and issue verification token + cookies."""
    service = AuthService(session)
    token_resp, raw_refresh = await service.signup(payload)
    _set_auth_cookies(response, token_resp.access_token, raw_refresh, token_resp.csrf_token)
    return token_resp


@router.post(
    "/login",
    response_model=TokenResponse,
    dependencies=[Depends(rate_limit_dependency("login", max_requests=15, window_seconds=60))],
)
async def login(
    payload: LoginRequest,
    response: Response,
    session: AsyncSession = Depends(get_db_session),
) -> TokenResponse:
    """Authenticate user with Argon2id and issue short-lived JWT + rotating refresh cookie."""
    service = AuthService(session)
    token_resp, raw_refresh = await service.login(payload)
    _set_auth_cookies(response, token_resp.access_token, raw_refresh, token_resp.csrf_token)
    return token_resp


@router.post(
    "/refresh",
    response_model=TokenResponse,
    dependencies=[Depends(verify_csrf_double_submit)],
)
async def refresh_tokens(
    response: Response,
    refresh_cookie: str | None = Cookie(default=None, alias="matchlab_refresh"),
    session: AsyncSession = Depends(get_db_session),
) -> TokenResponse:
    """Rotate refresh token and issue a fresh 15-minute JWT access token."""
    if not refresh_cookie:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing refresh token cookie",
        )
    service = AuthService(session)
    token_resp, raw_refresh = await service.rotate_refresh_token(refresh_cookie)
    _set_auth_cookies(response, token_resp.access_token, raw_refresh, token_resp.csrf_token)
    return token_resp


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(verify_csrf_double_submit)],
)
async def logout(
    response: Response,
    refresh_cookie: str | None = Cookie(default=None, alias="matchlab_refresh"),
    session: AsyncSession = Depends(get_db_session),
) -> None:
    """Revoke active refresh token and clear cookies."""
    service = AuthService(session)
    await service.revoke_refresh_token(refresh_cookie)
    response.delete_cookie("matchlab_refresh", path="/api/v1/auth")
    response.delete_cookie("matchlab_access", path="/api/v1")
    response.delete_cookie("matchlab_csrf", path="/")


@router.post("/verify-email")
async def verify_email(
    payload: EmailVerificationRequest,
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    """Verify email address via signed token and update User.is_verified = True in DB."""
    service = AuthService(session)
    user = await service.verify_email_token(payload.token)
    return {"status": "verified", "user_id": str(user.id), "is_verified": user.is_verified}


@router.post(
    "/password-reset/request",
    dependencies=[Depends(rate_limit_dependency("pw_reset", max_requests=5, window_seconds=300))],
)
async def request_password_reset(
    payload: PasswordResetRequest,
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, str | None]:
    """Generate a single-use 30-minute password reset token."""
    service = AuthService(session)
    reset_token = await service.create_password_reset(payload.email)
    return {
        "status": "if_account_exists_reset_dispatched",
        "reset_token_dev": reset_token if settings.environment != "production" else None,
    }


@router.post("/password-reset/confirm")
async def confirm_password_reset(
    payload: PasswordResetConfirmRequest,
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, str]:
    """Verify single-use reset token, update Argon2id password hash, and revoke refresh tokens."""
    service = AuthService(session)
    await service.confirm_password_reset(payload.token, payload.new_password)
    return {"status": "password_updated"}
