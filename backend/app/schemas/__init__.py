"""Pydantic v2 request and response schemas with strict validation (compatible with v1/v2)."""
from __future__ import annotations

import re
from datetime import date, datetime
from types import SimpleNamespace
from typing import Any
from uuid import UUID

import pydantic
from pydantic import BaseModel, Field

from app.core.enums import (
    GenderEnum,
    IntentEnum,
    InterestedInEnum,
    ModerationStatusEnum,
    ReportStatusEnum,
    SwipeActionEnum,
)

PYDANTIC_V2 = int(pydantic.__version__.split(".")[0]) >= 2

if PYDANTIC_V2:
    from pydantic import ConfigDict, field_validator, model_validator
else:
    from pydantic import root_validator, validator

    def ConfigDict(**kwargs: Any) -> Any:  # type: ignore[misc]
        return kwargs

    def field_validator(*fields: str, **kwargs: Any) -> Any:  # type: ignore[misc]
        return validator(*fields, allow_reuse=True)

    def model_validator(*, mode: str = "after") -> Any:  # type: ignore[misc]
        def _decorator(fn: Any) -> Any:
            @root_validator(pre=(mode == "before"), allow_reuse=True)
            def _wrapped(cls: Any, values: dict[str, Any]) -> dict[str, Any]:
                obj = SimpleNamespace(**values)
                fn(obj)
                return vars(obj)

            return _wrapped

        return _decorator


EMAIL_REGEX = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")


def _clean_raw_text(value: str) -> str:
    """Strip ASCII control characters while storing raw UTF-8 text (escaping happens on output/render)."""
    return "".join(ch for ch in value.strip() if ch == "\n" or ord(ch) >= 32)


def bucket_height_cm(height_cm: int | None) -> int | None:
    """Quantize height_cm to nearest 5 cm bucket in [100, 250] to prevent binary-search side channels."""
    if height_cm is None:
        return None
    clamped = max(100, min(250, int(round(height_cm / 5.0) * 5)))
    return clamped


def _validate_email(value: str) -> str:
    cleaned = value.strip().lower()
    if len(cleaned) > 254 or not EMAIL_REGEX.match(cleaned):
        raise ValueError("Enter a valid email address.")
    return cleaned


class StrictBaseModel(BaseModel):
    """Base model forbidding unexpected mass-assignment fields across Pydantic v1 and v2."""

    if PYDANTIC_V2:
        model_config = ConfigDict(extra="forbid")
    else:

        class Config:
            extra = "forbid"
            orm_mode = True


class SignupRequest(StrictBaseModel):
    email: str
    password: str = Field(min_length=10, max_length=128)
    date_of_birth: date
    display_name: str = Field(min_length=2, max_length=80)
    gender: GenderEnum
    interested_in: InterestedInEnum | None = None
    intent: IntentEnum = IntentEnum.BOTH
    city: str = Field(min_length=2, max_length=120)
    coarse_lat: float = Field(ge=-90.0, le=90.0)
    coarse_lon: float = Field(ge=-180.0, le=180.0)

    @field_validator("email")
    @classmethod
    def check_email(cls, val: str) -> str:
        return _validate_email(val)

    @field_validator("date_of_birth")
    @classmethod
    def validate_minimum_age_18(cls, dob: date) -> date:
        today = date.today()
        age = today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))
        if age < 18:
            raise ValueError("Users must be at least 18 years old to join MatchLab.")
        if age > 110:
            raise ValueError("Invalid date of birth.")
        return dob

    @field_validator("display_name", "city")
    @classmethod
    def sanitize_strings(cls, val: str) -> str:
        return _clean_raw_text(val)

    @model_validator(mode="after")
    def default_opposite_sex_preference(self) -> SignupRequest:
        if getattr(self, "interested_in", None) is None:
            gender = getattr(self, "gender", GenderEnum.MALE)
            self.interested_in = (
                InterestedInEnum.FEMALE
                if gender == GenderEnum.MALE
                else InterestedInEnum.MALE
            )
        return self


class LoginRequest(StrictBaseModel):
    email: str
    password: str = Field(min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def check_email(cls, val: str) -> str:
        return _validate_email(val)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int = 900
    csrf_token: str
    user_id: UUID
    is_verified: bool = False
    verification_token: str | None = None


class EmailVerificationRequest(StrictBaseModel):
    token: str = Field(min_length=16, max_length=1024)


class PasswordResetRequest(StrictBaseModel):
    email: str

    @field_validator("email")
    @classmethod
    def check_email(cls, val: str) -> str:
        return _validate_email(val)


class PasswordResetConfirmRequest(StrictBaseModel):
    token: str = Field(min_length=16, max_length=1024)
    new_password: str = Field(min_length=10, max_length=128)


class PhotoResponse(BaseModel):
    if PYDANTIC_V2:
        model_config = ConfigDict(from_attributes=True)
    else:

        class Config:
            orm_mode = True

    id: UUID
    url: str
    position: int
    moderation_status: ModerationStatusEnum


class ProfileUpdateRequest(StrictBaseModel):
    display_name: str = Field(min_length=2, max_length=80)
    gender: GenderEnum
    interested_in: InterestedInEnum
    intent: IntentEnum
    city: str = Field(min_length=2, max_length=120)
    coarse_lat: float = Field(ge=-90.0, le=90.0)
    coarse_lon: float = Field(ge=-180.0, le=180.0)
    bio: str = Field(default="", max_length=500)
    is_hidden: bool = False
    height_cm: int | None = Field(default=None, ge=100, le=250)
    weight_kg: int | None = Field(default=None, ge=30, le=300)
    share_height_weight: bool = False

    @field_validator("display_name", "city", "bio")
    @classmethod
    def sanitize_profile_text(cls, val: str) -> str:
        return _clean_raw_text(val)

    @field_validator("height_cm")
    @classmethod
    def quantize_height_bucket(cls, val: int | None) -> int | None:
        return bucket_height_cm(val)


class ProfileResponse(BaseModel):
    user_id: UUID
    display_name: str
    age: int
    gender: GenderEnum
    interested_in: InterestedInEnum
    intent: IntentEnum
    city: str
    bio: str
    is_hidden: bool
    photo_verified: bool
    height_cm: int | None = None
    weight_kg: int | None = None
    share_height_weight: bool = False
    photos: list[PhotoResponse] = Field(default_factory=list)


class TagSelectionItem(StrictBaseModel):
    tag_id: int = Field(ge=1, le=60)
    importance: int = Field(default=2, ge=1, le=3)


class ValuesInputSchema(StrictBaseModel):
    family_goals: float = Field(ge=0.0, le=1.0)
    ambition: float = Field(ge=0.0, le=1.0)
    religion_importance: float = Field(ge=0.0, le=1.0)
    diet: float = Field(ge=0.0, le=1.0)
    smoking: float = Field(ge=0.0, le=1.0)
    drinking: float = Field(ge=0.0, le=1.0)
    social_energy: float = Field(ge=0.0, le=1.0)
    weekend_style: float = Field(ge=0.0, le=1.0)
    financial_style: float = Field(ge=0.0, le=1.0)


class PreferencesInputSchema(StrictBaseModel):
    min_age: int = Field(default=18, ge=18, le=99)
    max_age: int = Field(default=45, ge=18, le=99)
    max_distance_km: int = Field(default=50, ge=1, le=20000)
    min_height_cm: int | None = Field(default=None, ge=100, le=250)
    max_height_cm: int | None = Field(default=None, ge=100, le=250)
    dealbreakers: dict[str, float] = Field(default_factory=dict)

    @field_validator("min_height_cm", "max_height_cm")
    @classmethod
    def quantize_pref_height(cls, val: int | None) -> int | None:
        return bucket_height_cm(val)

    @model_validator(mode="after")
    def check_ranges(self) -> PreferencesInputSchema:
        min_age = getattr(self, "min_age", 18)
        max_age = getattr(self, "max_age", 45)
        if max_age < min_age:
            raise ValueError("max_age must be greater than or equal to min_age")
        min_h = getattr(self, "min_height_cm", None)
        max_h = getattr(self, "max_height_cm", None)
        if min_h is not None and max_h is not None and max_h < min_h:
            raise ValueError("max_height_cm must be >= min_height_cm")

        valid_dims = {
            "family_goals",
            "ambition",
            "religion_importance",
            "diet",
            "smoking",
            "drinking",
            "social_energy",
            "weekend_style",
            "financial_style",
        }
        for key, threshold in getattr(self, "dealbreakers", {}).items():
            if key not in valid_dims:
                raise ValueError(f"Unknown dealbreaker dimension: {key}")
            if not (0.0 <= float(threshold) <= 1.0):
                raise ValueError(f"Dealbreaker threshold for {key} must be between 0.0 and 1.0")
        return self


class QuestionnaireUpdateRequest(StrictBaseModel):
    hobbies: list[TagSelectionItem] = (
        Field(min_items=1, max_items=30) if not PYDANTIC_V2 else Field(min_length=1, max_length=30)
    )
    activities: list[TagSelectionItem] = (
        Field(min_items=1, max_items=30) if not PYDANTIC_V2 else Field(min_length=1, max_length=30)
    )
    big_five_likert: list[int] = (
        Field(min_items=20, max_items=20) if not PYDANTIC_V2 else Field(min_length=20, max_length=20)
    )
    values: ValuesInputSchema
    preferences: PreferencesInputSchema

    @field_validator("hobbies", "activities")
    @classmethod
    def deduplicate_tags(cls, items: list[TagSelectionItem]) -> list[TagSelectionItem]:
        deduped: dict[int, TagSelectionItem] = {}
        for item in items:
            deduped[item.tag_id] = item
        return list(deduped.values())

    @field_validator("big_five_likert")
    @classmethod
    def check_likert_bounds(cls, items: list[int]) -> list[int]:
        if len(items) != 20 or any(x < 1 or x > 5 for x in items):
            raise ValueError("Each Big Five Likert item must be an integer from 1 to 5 (20 items).")
        return items


class CategoryBreakdownSchema(BaseModel):
    final_score: float
    score_a_to_b: float
    score_b_to_a: float
    hobbies_score: float
    activities_score: float
    personality_score: float
    values_score: float
    shared_hobbies: list[str]
    shared_activities: list[str]
    why_you_match: str


class MatchCardResponse(BaseModel):
    candidate: ProfileResponse
    compatibility: CategoryBreakdownSchema


class PaginatedMatchFeedResponse(BaseModel):
    items: list[MatchCardResponse]
    next_cursor: str | None = None
    total_cached: int


class SwipeRequest(StrictBaseModel):
    target_user_id: UUID
    action: SwipeActionEnum


class SwipeResponse(BaseModel):
    recorded: bool
    is_mutual_match: bool
    match_id: UUID | None = None
    compatibility_score: float | None = None


class MutualMatchResponse(BaseModel):
    match_id: UUID
    partner: ProfileResponse
    compatibility_score: float
    breakdown: dict[str, Any]
    matched_at: datetime


class ChatMessageCreate(StrictBaseModel):
    content: str = Field(min_length=1, max_length=2000)

    @field_validator("content")
    @classmethod
    def sanitize_message_text(cls, val: str) -> str:
        sanitized = _clean_raw_text(val)
        if not sanitized:
            raise ValueError("Message content cannot be empty.")
        return sanitized


class ChatMessageResponse(BaseModel):
    id: UUID
    match_id: UUID
    sender_id: UUID
    content: str
    created_at: datetime
    read_at: datetime | None = None


class BlockCreateRequest(StrictBaseModel):
    blocked_user_id: UUID
    reason: str | None = Field(default=None, max_length=255)


class ReportCreateRequest(StrictBaseModel):
    reported_user_id: UUID
    reason: str = Field(min_length=3, max_length=120)
    details: str = Field(default="", max_length=1000)

    @field_validator("reason", "details")
    @classmethod
    def sanitize_report(cls, val: str) -> str:
        return _clean_raw_text(val)


class AdminReportUpdateRequest(StrictBaseModel):
    status: ReportStatusEnum
    admin_notes: str = Field(default="", max_length=1000)
    suspend_reported_user: bool = False
