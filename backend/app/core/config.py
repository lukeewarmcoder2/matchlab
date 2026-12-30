"""Typed application configuration and compatibility scoring weights."""
from __future__ import annotations

import os
from pydantic import BaseModel, Field

try:
    from pydantic_settings import BaseSettings, SettingsConfigDict
except ImportError:
    BaseSettings = BaseModel  # type: ignore[misc,assignment]
    SettingsConfigDict = dict  # type: ignore[misc,assignment]


class TraitWeightsConfig(BaseModel):
    """Relative weights for the Big Five personality dimensions (must sum to 1.0)."""

    openness: float = Field(default=0.20, ge=0.0, le=1.0)
    conscientiousness: float = Field(default=0.22, ge=0.0, le=1.0)
    extraversion: float = Field(default=0.18, ge=0.0, le=1.0)
    agreeableness: float = Field(default=0.25, ge=0.0, le=1.0)
    neuroticism: float = Field(default=0.15, ge=0.0, le=1.0)
    extraversion_ideal_gap: float = Field(
        default=0.20,
        ge=0.0,
        le=0.5,
        description="Mild complementarity sweet-spot gap |E_a - E_b| in [0, 1] normalized space.",
    )


class ValueDimensionWeights(BaseModel):
    """Relative importance weights for lifestyle and value questions."""

    family_goals: float = 0.18
    ambition: float = 0.12
    religion_importance: float = 0.14
    diet: float = 0.08
    smoking: float = 0.14
    drinking: float = 0.10
    social_energy: float = 0.08
    weekend_style: float = 0.08
    financial_style: float = 0.08


class ScoringWeightsConfig(BaseModel):
    """Top-level and nested weights for the compatibility scoring engine."""

    hobbies_weight: float = Field(default=0.30, ge=0.0, le=1.0)
    personality_weight: float = Field(default=0.25, ge=0.0, le=1.0)
    values_weight: float = Field(default=0.25, ge=0.0, le=1.0)
    activities_weight: float = Field(default=0.20, ge=0.0, le=1.0)
    num_tags: int = Field(default=60, ge=1)
    traits: TraitWeightsConfig = Field(default_factory=TraitWeightsConfig)
    values: ValueDimensionWeights = Field(default_factory=ValueDimensionWeights)


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    app_name: str = "MatchLab API"
    environment: str = Field(default_factory=lambda: os.getenv("ENVIRONMENT", "development"))
    api_v1_prefix: str = "/api/v1"

    database_url: str = Field(
        default_factory=lambda: os.getenv(
            "DATABASE_URL",
            "postgresql+asyncpg://matchlab:matchlab_secret@postgres:5432/matchlab",
        )
    )
    redis_url: str = Field(
        default_factory=lambda: os.getenv("REDIS_URL", "redis://redis:6379/0")
    )

    jwt_secret_key: str = Field(
        default_factory=lambda: os.getenv(
            "JWT_SECRET_KEY", "change-me-in-prod-super-secret-jwt-key-32bytes"
        )
    )
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 14
    csrf_secret_key: str = Field(
        default_factory=lambda: os.getenv(
            "CSRF_SECRET_KEY", "change-me-in-prod-csrf-secret-key-32bytes"
        )
    )
    field_encryption_key: str = Field(
        default_factory=lambda: os.getenv(
            "FIELD_ENCRYPTION_KEY",
            "WnZr4u7x!A%D*G-KaPdSgVkYp2s5v8y/",
        )
    )

    s3_endpoint_url: str = Field(
        default_factory=lambda: os.getenv("S3_ENDPOINT_URL", "http://minio:9000")
    )
    s3_bucket_name: str = Field(
        default_factory=lambda: os.getenv("S3_BUCKET_NAME", "matchlab-photos")
    )
    cors_origins: list[str] = Field(
        default_factory=lambda: ["http://localhost:3000"]
    )

    match_cache_ttl_seconds: int = 1800
    candidate_pool_limit: int = 10000
    match_top_n_cache_size: int = 200
    scoring: ScoringWeightsConfig = Field(default_factory=ScoringWeightsConfig)


settings = Settings()
