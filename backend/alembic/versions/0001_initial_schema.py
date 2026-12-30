"""Initial MatchLab schema with composite & partial indexes and 60 curated tags.

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-10-31 00:00:00.000000
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0001_initial_schema"
down_revision: str | None = None
branch_labels: tuple[str, ...] | None = None
depends_on: tuple[str, ...] | None = None

CURATED_60_TAGS: list[tuple[int, str, str, str]] = [
    # SPORTS (8)
    (1, "tennis", "Tennis", "SPORTS"),
    (2, "running", "Distance Running", "SPORTS"),
    (3, "bouldering", "Rock Climbing & Bouldering", "SPORTS"),
    (4, "swimming", "Swimming", "SPORTS"),
    (5, "yoga", "Yoga & Pilates", "SPORTS"),
    (6, "cycling", "Road & Gravel Cycling", "SPORTS"),
    (7, "basketball", "Basketball", "SPORTS"),
    (8, "martial-arts", "Martial Arts & Kickboxing", "SPORTS"),
    # MUSIC (8)
    (9, "indie-rock", "Indie & Alternative Rock", "MUSIC"),
    (10, "jazz-soul", "Jazz & Neo-Soul", "MUSIC"),
    (11, "classical", "Classical & Orchestra", "MUSIC"),
    (12, "electronic", "Electronic & House", "MUSIC"),
    (13, "live-concerts", "Live Concerts & Festivals", "MUSIC"),
    (14, "vinyl-collecting", "Vinyl Record Collecting", "MUSIC"),
    (15, "playing-guitar", "Playing Guitar / Piano", "MUSIC"),
    (16, "hip-hop-rnb", "Hip-Hop & R&B", "MUSIC"),
    # TECH (7)
    (17, "ai-ml", "AI & Machine Learning", "TECH"),
    (18, "open-source", "Open-Source Software", "TECH"),
    (19, "hardware-iot", "Robotics & Hardware Tinkering", "TECH"),
    (20, "cybersecurity", "Cybersecurity & Privacy", "TECH"),
    (21, "product-design", "UX & Product Design", "TECH"),
    (22, "data-viz", "Data Science & Visualization", "TECH"),
    (23, "startups", "Startups & Venture Building", "TECH"),
    # ARTS (8)
    (24, "photography", "Film & Street Photography", "ARTS"),
    (25, "oil-painting", "Painting & Illustration", "ARTS"),
    (26, "ceramics", "Pottery & Ceramics", "ARTS"),
    (27, "indie-cinema", "Arthouse & Indie Cinema", "ARTS"),
    (28, "theater", "Theater & Stand-up Comedy", "ARTS"),
    (29, "creative-writing", "Poetry & Creative Writing", "ARTS"),
    (30, "architecture", "Architecture & Design Museums", "ARTS"),
    (31, "dance", "Salsa & Contemporary Dance", "ARTS"),
    # OUTDOORS (7)
    (32, "alpine-hiking", "Alpine Hiking & Trekking", "OUTDOORS"),
    (33, "camping", "Backcountry Camping", "OUTDOORS"),
    (34, "kayaking", "Kayaking & Paddleboarding", "OUTDOORS"),
    (35, "stargazing", "Astronomy & Stargazing", "OUTDOORS"),
    (36, "surfing", "Surfing & Ocean Sports", "OUTDOORS"),
    (37, "skiing", "Skiing & Snowboarding", "OUTDOORS"),
    (38, "botanical-walks", "Botanical Gardens & Birding", "OUTDOORS"),
    # FOOD (8)
    (39, "specialty-coffee", "Specialty Coffee & Espresso", "FOOD"),
    (40, "sourdough-baking", "Artisan Baking & Pastry", "FOOD"),
    (41, "fermentation", "Home Cooking & Fermentation", "FOOD"),
    (42, "street-food", "Global Street Food Crawl", "FOOD"),
    (43, "wine-tasting", "Natural Wine & Craft Cocktails", "FOOD"),
    (44, "plant-based", "Plant-Based Gastronomy", "FOOD"),
    (45, "ramen-noodles", "Ramen & Regional Asian Cuisine", "FOOD"),
    (46, "farmers-markets", "Farmers Markets & Foraging", "FOOD"),
    # GAMING (7)
    (47, "board-games", "Strategy Board Games", "GAMING"),
    (48, "tabletop-rpg", "D&D & Tabletop RPGs", "GAMING"),
    (49, "chess", "Chess & Abstract Strategy", "GAMING"),
    (50, "indie-games", "Story-Driven Indie Games", "GAMING"),
    (51, "coop-pc", "Co-op PC & Console Gaming", "GAMING"),
    (52, "retro-arcade", "Retro Arcade & Pinball", "GAMING"),
    (53, "trivia-nights", "Pub Trivia & Puzzle Hunts", "GAMING"),
    # LIFESTYLE (7)
    (54, "book-clubs", "Sci-Fi & Non-Fiction Reading", "LIFESTYLE"),
    (55, "language-learning", "Language Learning & Exchange", "LIFESTYLE"),
    (56, "volunteering", "Community Volunteering", "LIFESTYLE"),
    (57, "slow-travel", "Slow Travel & Road Trips", "LIFESTYLE"),
    (58, "meditation", "Mindfulness & Breathwork", "LIFESTYLE"),
    (59, "animal-rescue", "Dog Fostering & Animal Welfare", "LIFESTYLE"),
    (60, "philosophy", "Philosophy & Deep Conversations", "LIFESTYLE"),
]


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("email", sa.String(255), nullable=False, unique=True),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("date_of_birth", sa.Date(), nullable=False),
        sa.Column(
            "role",
            sa.Enum("USER", "ADMIN", name="user_role_enum"),
            nullable=False,
            server_default="USER",
        ),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("is_verified", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("is_suspended", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("deletion_requested_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_users_email", "users", ["email"], unique=True)
    op.create_index(
        "ix_users_active_verified",
        "users",
        ["id"],
        postgresql_where=sa.text(
            "is_active = true AND is_verified = true AND is_suspended = false"
        ),
    )

    op.create_table(
        "profiles",
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("display_name", sa.String(80), nullable=False),
        sa.Column("gender", sa.Enum("MALE", "FEMALE", name="gender_enum"), nullable=False),
        sa.Column(
            "interested_in",
            sa.Enum("MALE", "FEMALE", "BOTH", name="interested_in_enum"),
            nullable=False,
        ),
        sa.Column(
            "intent",
            sa.Enum("DATING", "FRIENDSHIP", "BOTH", name="intent_enum"),
            nullable=False,
        ),
        sa.Column("city", sa.String(120), nullable=False),
        sa.Column("coarse_lat", sa.Float(), nullable=False),
        sa.Column("coarse_lon", sa.Float(), nullable=False),
        sa.Column("geohash_5", sa.String(12), nullable=False),
        sa.Column("bio", sa.String(500), nullable=False, server_default=""),
        sa.Column("is_hidden", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("photo_verified", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("height_cm", sa.SmallInteger(), nullable=True),
        sa.Column("weight_kg", sa.SmallInteger(), nullable=True),
        sa.Column(
            "share_height_weight", sa.Boolean(), nullable=False, server_default=sa.text("false")
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("char_length(bio) <= 500", name="ck_profiles_bio_max_500_chars"),
        sa.CheckConstraint(
            "height_cm IS NULL OR (height_cm >= 100 AND height_cm <= 250 AND height_cm % 5 = 0)",
            name="ck_profiles_valid_height_bucket_cm",
        ),
        sa.CheckConstraint(
            "weight_kg IS NULL OR (weight_kg >= 30 AND weight_kg <= 300)",
            name="ck_profiles_valid_weight_kg",
        ),
    )
    op.create_index("ix_profiles_gender", "profiles", ["gender"])
    op.create_index("ix_profiles_interested_in", "profiles", ["interested_in"])
    op.create_index("ix_profiles_intent", "profiles", ["intent"])
    op.create_index("ix_profiles_geohash_5", "profiles", ["geohash_5"])

    op.create_table(
        "photos",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("storage_key", sa.String(255), nullable=False, unique=True),
        sa.Column("url", sa.String(512), nullable=False),
        sa.Column("position", sa.SmallInteger(), nullable=False),
        sa.Column(
            "moderation_status",
            sa.Enum("PENDING", "APPROVED", "REJECTED", name="moderation_status_enum"),
            nullable=False,
            server_default="PENDING",
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("position >= 0 AND position < 6", name="ck_photos_position_0_to_5"),
        sa.UniqueConstraint("user_id", "position", name="uq_photos_user_position"),
    )
    op.create_index("ix_photos_user_id", "photos", ["user_id"])

    op.create_table(
        "tags",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("slug", sa.String(64), nullable=False, unique=True),
        sa.Column("label", sa.String(80), nullable=False),
        sa.Column(
            "category",
            sa.Enum(
                "SPORTS",
                "MUSIC",
                "TECH",
                "ARTS",
                "OUTDOORS",
                "FOOD",
                "GAMING",
                "LIFESTYLE",
                name="tag_category_enum",
            ),
            nullable=False,
        ),
    )

    op.create_table(
        "user_tags",
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "tag_id",
            sa.Integer(),
            sa.ForeignKey("tags.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "kind",
            sa.Enum("HOBBY", "ACTIVITY", name="tag_kind_enum"),
            primary_key=True,
        ),
        sa.Column("importance", sa.SmallInteger(), nullable=False, server_default="2"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("importance >= 1 AND importance <= 3", name="ck_user_tags_importance"),
    )
    op.create_index("ix_user_tags_tag_user", "user_tags", ["tag_id", "user_id"])

    op.create_table(
        "personality_scores",
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("openness", sa.Float(), nullable=False),
        sa.Column("conscientiousness", sa.Float(), nullable=False),
        sa.Column("extraversion", sa.Float(), nullable=False),
        sa.Column("agreeableness", sa.Float(), nullable=False),
        sa.Column("neuroticism", sa.Float(), nullable=False),
        sa.Column("raw_answers", postgresql.JSONB(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "value_answers",
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("family_goals", sa.Float(), nullable=False),
        sa.Column("ambition", sa.Float(), nullable=False),
        sa.Column("religion_importance", sa.Float(), nullable=False),
        sa.Column("diet", sa.Float(), nullable=False),
        sa.Column("smoking", sa.Float(), nullable=False),
        sa.Column("drinking", sa.Float(), nullable=False),
        sa.Column("social_energy", sa.Float(), nullable=False),
        sa.Column("weekend_style", sa.Float(), nullable=False),
        sa.Column("financial_style", sa.Float(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "preferences",
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("min_age", sa.SmallInteger(), nullable=False, server_default="18"),
        sa.Column("max_age", sa.SmallInteger(), nullable=False, server_default="99"),
        sa.Column("max_distance_km", sa.Integer(), nullable=False, server_default="50"),
        sa.Column("min_height_cm", sa.SmallInteger(), nullable=True),
        sa.Column("max_height_cm", sa.SmallInteger(), nullable=True),
        sa.Column("dealbreakers", postgresql.JSONB(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("min_age >= 18 AND max_age >= min_age", name="ck_preferences_valid_age_range"),
        sa.CheckConstraint("max_distance_km >= 1 AND max_distance_km <= 20000", name="ck_preferences_valid_radius"),
    )

    op.create_table(
        "swipes",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "actor_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "target_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("action", sa.Enum("LIKE", "PASS", name="swipe_action_enum"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("actor_id", "target_id", name="uq_swipes_actor_target"),
    )
    op.create_index("ix_swipes_actor_target", "swipes", ["actor_id", "target_id"])

    op.create_table(
        "matches",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user1_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user2_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("compatibility_score", sa.Float(), nullable=False),
        sa.Column("breakdown_json", postgresql.JSONB(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("user1_id", "user2_id", name="uq_matches_user_pair"),
    )
    op.create_index("ix_matches_user1_id", "matches", ["user1_id"])
    op.create_index("ix_matches_user2_id", "matches", ["user2_id"])

    op.create_table(
        "messages",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "match_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("matches.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "sender_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("content", sa.String(2000), nullable=False),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_messages_match_id", "messages", ["match_id"])

    op.create_table(
        "blocks",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "blocker_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "blocked_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("reason", sa.String(255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("blocker_id", "blocked_id", name="uq_blocks_pair"),
    )
    op.create_index("ix_blocks_blocker_id", "blocks", ["blocker_id"])
    op.create_index("ix_blocks_blocked_id", "blocks", ["blocked_id"])

    op.create_table(
        "reports",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "reporter_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "reported_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("reason", sa.String(120), nullable=False),
        sa.Column("details", sa.String(1000), nullable=False, server_default=""),
        sa.Column(
            "status",
            sa.Enum("OPEN", "REVIEWED", "ACTIONED", "DISMISSED", name="report_status_enum"),
            nullable=False,
            server_default="OPEN",
        ),
        sa.Column("admin_notes", sa.String(1000), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_reports_reported_id", "reports", ["reported_id"])
    op.create_index("ix_reports_status", "reports", ["status"])

    op.create_table(
        "refresh_tokens",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("token_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("family_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_refresh_tokens_user_id", "refresh_tokens", ["user_id"])
    op.create_index("ix_refresh_tokens_token_hash", "refresh_tokens", ["token_hash"], unique=True)
    op.create_index("ix_refresh_tokens_family_id", "refresh_tokens", ["family_id"])

    tags_table = sa.table(
        "tags",
        sa.column("id", sa.Integer),
        sa.column("slug", sa.String),
        sa.column("label", sa.String),
        sa.column("category", sa.String),
    )
    op.bulk_insert(
        tags_table,
        [
            {"id": tid, "slug": slug, "label": label, "category": cat}
            for tid, slug, label, cat in CURATED_60_TAGS
        ],
    )


def downgrade() -> None:
    op.drop_table("refresh_tokens")
    op.drop_table("reports")
    op.drop_table("blocks")
    op.drop_table("messages")
    op.drop_table("matches")
    op.drop_table("swipes")
    op.drop_table("preferences")
    op.drop_table("value_answers")
    op.drop_table("personality_scores")
    op.drop_table("user_tags")
    op.drop_table("tags")
    op.drop_table("photos")
    op.drop_table("profiles")
    op.drop_table("users")

    bind = op.get_bind()
    for enum_name in (
        "report_status_enum",
        "swipe_action_enum",
        "tag_kind_enum",
        "tag_category_enum",
        "moderation_status_enum",
        "intent_enum",
        "interested_in_enum",
        "gender_enum",
        "user_role_enum",
    ):
        sa.Enum(name=enum_name).drop(bind, checkfirst=True)
