"""Complete SQLAlchemy 2.0 async models for MatchLab."""
from __future__ import annotations

import enum
import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.enums import (
    GenderEnum,
    IntentEnum,
    InterestedInEnum,
    ModerationStatusEnum,
    ReportStatusEnum,
    SwipeActionEnum,
    TagCategoryEnum,
    TagKindEnum,
    UserRoleEnum,
)
from app.db.base import Base, TimestampMixin


class GenderEnum(str, enum.Enum):
    MALE = "MALE"
    FEMALE = "FEMALE"


class InterestedInEnum(str, enum.Enum):
    MALE = "MALE"
    FEMALE = "FEMALE"
    BOTH = "BOTH"


class IntentEnum(str, enum.Enum):
    DATING = "DATING"
    FRIENDSHIP = "FRIENDSHIP"
    BOTH = "BOTH"


class TagCategoryEnum(str, enum.Enum):
    SPORTS = "SPORTS"
    MUSIC = "MUSIC"
    TECH = "TECH"
    ARTS = "ARTS"
    OUTDOORS = "OUTDOORS"
    FOOD = "FOOD"
    GAMING = "GAMING"
    LIFESTYLE = "LIFESTYLE"


class TagKindEnum(str, enum.Enum):
    HOBBY = "HOBBY"
    ACTIVITY = "ACTIVITY"


class SwipeActionEnum(str, enum.Enum):
    LIKE = "LIKE"
    PASS = "PASS"


class ReportStatusEnum(str, enum.Enum):
    OPEN = "OPEN"
    REVIEWED = "REVIEWED"
    ACTIONED = "ACTIONED"
    DISMISSED = "DISMISSED"


class ModerationStatusEnum(str, enum.Enum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"


class UserRoleEnum(str, enum.Enum):
    USER = "USER"
    ADMIN = "ADMIN"


class User(Base, TimestampMixin):
    """Core user account table with age gate (18+), verification, and GDPR deletion support."""

    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    date_of_birth: Mapped[date] = mapped_column(Date, nullable=False)
    role: Mapped[UserRoleEnum] = mapped_column(
        Enum(UserRoleEnum, name="user_role_enum"),
        default=UserRoleEnum.USER,
        nullable=False,
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_suspended: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    deletion_requested_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    profile: Mapped[Profile | None] = relationship(
        back_populates="user", uselist=False, cascade="all, delete-orphan"
    )
    photos: Mapped[list[Photo]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    user_tags: Mapped[list[UserTag]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    personality: Mapped[PersonalityScore | None] = relationship(
        back_populates="user", uselist=False, cascade="all, delete-orphan"
    )
    values: Mapped[ValueAnswer | None] = relationship(
        back_populates="user", uselist=False, cascade="all, delete-orphan"
    )
    preference: Mapped[Preference | None] = relationship(
        back_populates="user", uselist=False, cascade="all, delete-orphan"
    )

    __table_args__ = (
        Index(
            "ix_users_active_verified",
            "id",
            postgresql_where=text("is_active = true AND is_verified = true AND is_suspended = false"),
        ),
    )


class Profile(Base, TimestampMixin):
    """Public and opt-in private profile attributes."""

    __tablename__ = "profiles"

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
    )
    display_name: Mapped[str] = mapped_column(String(80), nullable=False)
    gender: Mapped[GenderEnum] = mapped_column(
        Enum(GenderEnum, name="gender_enum"), nullable=False, index=True
    )
    interested_in: Mapped[InterestedInEnum] = mapped_column(
        Enum(InterestedInEnum, name="interested_in_enum"), nullable=False, index=True
    )
    intent: Mapped[IntentEnum] = mapped_column(
        Enum(IntentEnum, name="intent_enum"),
        default=IntentEnum.BOTH,
        nullable=False,
        index=True,
    )
    city: Mapped[str] = mapped_column(String(120), nullable=False)
    coarse_lat: Mapped[float] = mapped_column(Float, nullable=False)
    coarse_lon: Mapped[float] = mapped_column(Float, nullable=False)
    geohash_5: Mapped[str] = mapped_column(String(12), nullable=False, index=True)
    bio: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    is_hidden: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    photo_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    # Height (bucketed to 5 cm) & weight are optional, private by default, never in compatibility score.
    # Height filter only applies against profiles where share_height_weight = True to prevent side-channel probing.
    height_cm: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    weight_kg: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    share_height_weight: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    user: Mapped[User] = relationship(back_populates="profile")

    __table_args__ = (
        CheckConstraint("char_length(bio) <= 500", name="bio_max_500_chars"),
        CheckConstraint(
            "height_cm IS NULL OR (height_cm >= 100 AND height_cm <= 250)",
            name="valid_height_cm",
        ),
        CheckConstraint(
            "weight_kg IS NULL OR (weight_kg >= 30 AND weight_kg <= 300)",
            name="valid_weight_kg",
        ),
    )


class Photo(Base, TimestampMixin):
    """Up to 6 profile photos per user, stripped of EXIF and moderated."""

    __tablename__ = "photos"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    storage_key: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    url: Mapped[str] = mapped_column(String(512), nullable=False)
    position: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    moderation_status: Mapped[ModerationStatusEnum] = mapped_column(
        Enum(ModerationStatusEnum, name="moderation_status_enum"),
        default=ModerationStatusEnum.PENDING,
        nullable=False,
    )

    user: Mapped[User] = relationship(back_populates="photos")

    __table_args__ = (
        CheckConstraint("position >= 0 AND position < 6", name="photo_position_0_to_5"),
        UniqueConstraint("user_id", "position", name="uq_photos_user_position"),
    )


class Tag(Base):
    """Curated 60-tag taxonomy across 8 categories."""

    __tablename__ = "tags"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    slug: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    label: Mapped[str] = mapped_column(String(80), nullable=False)
    category: Mapped[TagCategoryEnum] = mapped_column(
        Enum(TagCategoryEnum, name="tag_category_enum"), nullable=False, index=True
    )


class UserTag(Base, TimestampMixin):
    """User's selected tags for either HOBBY or ACTIVITY ('Things I love to do') with importance 1..3."""

    __tablename__ = "user_tags"

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
    )
    tag_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("tags.id", ondelete="CASCADE"),
        primary_key=True,
    )
    kind: Mapped[TagKindEnum] = mapped_column(
        Enum(TagKindEnum, name="tag_kind_enum"),
        primary_key=True,
    )
    importance: Mapped[int] = mapped_column(SmallInteger, default=2, nullable=False)

    user: Mapped[User] = relationship(back_populates="user_tags")
    tag: Mapped[Tag] = relationship()

    __table_args__ = (
        CheckConstraint("importance >= 1 AND importance <= 3", name="importance_1_to_3"),
        Index("ix_user_tags_tag_user", "tag_id", "user_id"),
    )


class PersonalityScore(Base, TimestampMixin):
    """Normalized Big Five traits in [0.0, 1.0] computed from 20 Likert (1-5) items."""

    __tablename__ = "personality_scores"

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
    )
    openness: Mapped[float] = mapped_column(Float, nullable=False)
    conscientiousness: Mapped[float] = mapped_column(Float, nullable=False)
    extraversion: Mapped[float] = mapped_column(Float, nullable=False)
    agreeableness: Mapped[float] = mapped_column(Float, nullable=False)
    neuroticism: Mapped[float] = mapped_column(Float, nullable=False)
    raw_answers: Mapped[list[int]] = mapped_column(JSONB, default=list, nullable=False)

    user: Mapped[User] = relationship(back_populates="personality")


class ValueAnswer(Base, TimestampMixin):
    """Normalized values/lifestyle answers in [0.0, 1.0] across 9 core dimensions."""

    __tablename__ = "value_answers"

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
    )
    family_goals: Mapped[float] = mapped_column(Float, nullable=False)
    ambition: Mapped[float] = mapped_column(Float, nullable=False)
    religion_importance: Mapped[float] = mapped_column(Float, nullable=False)
    diet: Mapped[float] = mapped_column(Float, nullable=False)
    smoking: Mapped[float] = mapped_column(Float, nullable=False)
    drinking: Mapped[float] = mapped_column(Float, nullable=False)
    social_energy: Mapped[float] = mapped_column(Float, nullable=False)
    weekend_style: Mapped[float] = mapped_column(Float, nullable=False)
    financial_style: Mapped[float] = mapped_column(Float, nullable=False)

    user: Mapped[User] = relationship(back_populates="values")


class Preference(Base, TimestampMixin):
    """Hard filter preferences (age, radius, optional height/weight) and value dealbreakers."""

    __tablename__ = "preferences"

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
    )
    min_age: Mapped[int] = mapped_column(SmallInteger, default=18, nullable=False)
    max_age: Mapped[int] = mapped_column(SmallInteger, default=99, nullable=False)
    max_distance_km: Mapped[int] = mapped_column(Integer, default=50, nullable=False)
    min_height_cm: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    max_height_cm: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    dealbreakers: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)

    user: Mapped[User] = relationship(back_populates="preference")

    __table_args__ = (
        CheckConstraint("min_age >= 18 AND max_age >= min_age", name="valid_age_range"),
        CheckConstraint("max_distance_km >= 1 AND max_distance_km <= 20000", name="valid_radius"),
    )


class Swipe(Base, TimestampMixin):
    """Directional Like/Pass action between actor and target."""

    __tablename__ = "swipes"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    actor_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    target_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    action: Mapped[SwipeActionEnum] = mapped_column(
        Enum(SwipeActionEnum, name="swipe_action_enum"), nullable=False
    )

    __table_args__ = (
        UniqueConstraint("actor_id", "target_id", name="uq_swipes_actor_target"),
        Index("ix_swipes_actor_target", "actor_id", "target_id"),
    )


class Match(Base, TimestampMixin):
    """Mutual match unlocked when both users LIKE each other (canonical ordering user1_id < user2_id)."""

    __tablename__ = "matches"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user1_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user2_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    compatibility_score: Mapped[float] = mapped_column(Float, nullable=False)
    breakdown_json: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    messages: Mapped[list[Message]] = relationship(
        back_populates="match", cascade="all, delete-orphan"
    )

    __table_args__ = (
        UniqueConstraint("user1_id", "user2_id", name="uq_matches_user_pair"),
    )


class Message(Base, TimestampMixin):
    """Text-only chat message within an active mutual Match."""

    __tablename__ = "messages"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    match_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("matches.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    sender_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    content: Mapped[str] = mapped_column(String(2000), nullable=False)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    match: Mapped[Match] = relationship(back_populates="messages")


class Block(Base, TimestampMixin):
    """Bidirectional safety block hiding profiles and revoking chat."""

    __tablename__ = "blocks"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    blocker_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    blocked_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    reason: Mapped[str | None] = mapped_column(String(255), nullable=True)

    __table_args__ = (
        UniqueConstraint("blocker_id", "blocked_id", name="uq_blocks_pair"),
    )


class Report(Base, TimestampMixin):
    """Safety report submitted against a user or chat message for Admin queue."""

    __tablename__ = "reports"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    reporter_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    reported_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    reason: Mapped[str] = mapped_column(String(120), nullable=False)
    details: Mapped[str] = mapped_column(String(1000), default="", nullable=False)
    status: Mapped[ReportStatusEnum] = mapped_column(
        Enum(ReportStatusEnum, name="report_status_enum"),
        default=ReportStatusEnum.OPEN,
        nullable=False,
        index=True,
    )
    admin_notes: Mapped[str | None] = mapped_column(String(1000), nullable=True)


class RefreshToken(Base, TimestampMixin):
    """Rotating refresh token family stored hashed in DB for revocation and reuse detection."""

    __tablename__ = "refresh_tokens"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    family_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
