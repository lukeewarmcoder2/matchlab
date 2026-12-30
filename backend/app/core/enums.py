"""Pure domain enumerations decoupled from SQLAlchemy ORM."""
from __future__ import annotations

import enum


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
