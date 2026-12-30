"""Authentication, Argon2id hashing, JWT, email/password tokens, and HMAC CSRF verification."""
from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from fastapi import Cookie, Depends, Header, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.config import settings

try:
    from argon2 import PasswordHasher
    from argon2.exceptions import VerifyMismatchError

    _ph = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=4, hash_len=32, salt_len=16)
except ImportError:
    _ph = None  # type: ignore[assignment]
    VerifyMismatchError = Exception  # type: ignore[misc,assignment]

try:
    import jwt
except ImportError:
    jwt = None  # type: ignore[assignment]

bearer_scheme = HTTPBearer(auto_error=False)


def hash_password(password: str) -> str:
    """Hash a plaintext password using Argon2id (with scrypt fallback strictly for minimal test envs)."""
    if _ph is not None:
        return str(_ph.hash(password))
    salt = secrets.token_hex(16)
    digest = hashlib.scrypt(password.encode(), salt=salt.encode(), n=16384, r=8, p=1).hex()
    return f"$scrypt${salt}${digest}"


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a plaintext password against an Argon2id hash in constant time."""
    if _ph is not None and password_hash.startswith("$argon2"):
        try:
            return bool(_ph.verify(password_hash, plain_password))
        except VerifyMismatchError:
            return False
    if password_hash.startswith("$scrypt$"):
        parts = password_hash.split("$")
        if len(parts) != 4:
            return False
        _, _, salt, stored_hex = parts
        candidate = hashlib.scrypt(
            plain_password.encode(), salt=salt.encode(), n=16384, r=8, p=1
        ).hex()
        return hmac.compare_digest(candidate, stored_hex)
    return False


def _encode_jwt(payload: dict[str, Any]) -> str:
    if jwt is not None:
        return str(jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm))
    # Deterministic HMAC-SHA256 fallback if PyJWT is absent in minimal test container
    import base64
    import json

    body = base64.urlsafe_b64encode(json.dumps(payload, sort_keys=True).encode()).decode()
    sig = hmac.new(settings.jwt_secret_key.encode(), body.encode(), hashlib.sha256).hexdigest()
    return f"fallback.{body}.{sig}"


def _decode_jwt(token: str) -> dict[str, Any]:
    if jwt is not None and not token.startswith("fallback."):
        return dict(
            jwt.decode(token, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm])
        )
    if token.startswith("fallback."):
        import base64
        import json

        parts = token.split(".")
        if len(parts) != 3:
            raise ValueError("Malformed token")
        _, body, sig = parts
        expected = hmac.new(
            settings.jwt_secret_key.encode(), body.encode(), hashlib.sha256
        ).hexdigest()
        if not hmac.compare_digest(sig, expected):
            raise ValueError("Invalid token signature")
        data: dict[str, Any] = json.loads(base64.urlsafe_b64decode(body.encode()).decode())
        if int(data.get("exp", 0)) < int(datetime.now(tz=UTC).timestamp()):
            raise ValueError("Token expired")
        return data
    raise RuntimeError("PyJWT is required to decode tokens")


def create_access_token(user_id: UUID, role: str = "USER") -> str:
    """Mint a short-lived (15 min) JWT access token."""
    now = datetime.now(tz=UTC)
    expire = now + timedelta(minutes=settings.access_token_expire_minutes)
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "role": role,
        "type": "access",
        "iat": int(now.timestamp()),
        "exp": int(expire.timestamp()),
        "jti": secrets.token_urlsafe(12),
    }
    return _encode_jwt(payload)


def decode_access_token(token: str) -> dict[str, Any]:
    """Decode and validate a JWT access token."""
    try:
        decoded = _decode_jwt(token)
        if decoded.get("type") != "access":
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token type",
            )
        return decoded
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Expired or invalid access token",
        ) from exc


def create_email_verification_token(user_id: UUID, email: str) -> str:
    """Create a 24-hour signed token for verifying a user's email address."""
    now = datetime.now(tz=UTC)
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "email": email.lower(),
        "type": "email_verify",
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(hours=24)).timestamp()),
    }
    return _encode_jwt(payload)


def decode_email_verification_token(token: str) -> dict[str, Any]:
    """Verify and decode an email verification token."""
    try:
        decoded = _decode_jwt(token)
        if decoded.get("type") != "email_verify":
            raise ValueError("Invalid token purpose")
        return decoded
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired email verification token",
        ) from exc


def create_password_reset_token(user_id: UUID, current_password_hash: str) -> str:
    """Create a 30-minute single-use password reset token bound to current password hash."""
    now = datetime.now(tz=UTC)
    pw_fingerprint = hashlib.sha256(current_password_hash.encode("utf-8")).hexdigest()[:16]
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "pwf": pw_fingerprint,
        "type": "password_reset",
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=30)).timestamp()),
    }
    return _encode_jwt(payload)


def decode_password_reset_token(token: str, current_password_hash: str) -> UUID:
    """Verify a password reset token and ensure it has not already been used."""
    try:
        decoded = _decode_jwt(token)
        if decoded.get("type") != "password_reset":
            raise ValueError("Invalid token purpose")
        expected_fp = hashlib.sha256(current_password_hash.encode("utf-8")).hexdigest()[:16]
        if not hmac.compare_digest(str(decoded.get("pwf", "")), expected_fp):
            raise ValueError("Password reset token already used or superseded")
        return UUID(str(decoded["sub"]))
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid, expired, or already-used password reset token",
        ) from exc


def generate_refresh_token() -> tuple[str, str]:
    """Return (raw_token, sha256_token_hash) for rotating refresh tokens."""
    raw = secrets.token_urlsafe(48)
    token_hash = hashlib.sha256(raw.encode("utf-8")).hexdigest()
    return raw, token_hash


def hash_refresh_token(raw_token: str) -> str:
    """Hash a refresh token for database lookup."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def generate_csrf_token(session_subject: str) -> str:
    """Generate an HMAC-SHA256 signed CSRF token `subject.nonce.mac`."""
    nonce = secrets.token_urlsafe(16)
    msg = f"{session_subject}.{nonce}".encode("utf-8")
    mac = hmac.new(settings.csrf_secret_key.encode("utf-8"), msg, hashlib.sha256).hexdigest()
    return f"{session_subject}.{nonce}.{mac}"


def verify_csrf_token_hmac(token: str, expected_subject: str | None = None) -> bool:
    """Cryptographically recompute and verify the HMAC-SHA256 signature on a CSRF token."""
    parts = token.split(".")
    if len(parts) != 3:
        return False
    subject, nonce, provided_mac = parts
    if not subject or not nonce or len(provided_mac) != 64:
        return False
    if expected_subject is not None and not hmac.compare_digest(subject, expected_subject):
        return False
    msg = f"{subject}.{nonce}".encode("utf-8")
    expected_mac = hmac.new(
        settings.csrf_secret_key.encode("utf-8"), msg, hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(provided_mac, expected_mac)


def verify_csrf_double_submit(
    request: Request,
    x_csrf_token: str | None = Header(default=None, alias="X-CSRF-Token"),
    csrf_cookie: str | None = Cookie(default=None, alias="matchlab_csrf"),
) -> None:
    """Verify double-submit cookie equality AND cryptographic HMAC-SHA256 signature."""
    if request.method in ("GET", "HEAD", "OPTIONS"):
        return
    if not x_csrf_token or not csrf_cookie:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="CSRF token missing from header or cookie",
        )
    if not hmac.compare_digest(x_csrf_token, csrf_cookie):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="CSRF token mismatch between header and cookie",
        )
    if not verify_csrf_token_hmac(x_csrf_token):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="CSRF token HMAC signature invalid",
        )


async def get_current_user_claims(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> dict[str, Any]:
    """FastAPI dependency returning verified JWT claims."""
    if credentials is None or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing Bearer authentication credentials",
        )
    return decode_access_token(credentials.credentials)
