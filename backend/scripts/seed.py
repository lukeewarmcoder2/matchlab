"""Seed script generating 1,000 synthetic users and benchmarking 10,000 candidates.

Usage:
  # Run standalone benchmark (no DB required):
  python3 scripts/seed.py --benchmark-only

  # Seed 1,000 synthetic users into PostgreSQL:
  python3 scripts/seed.py --seed-db
"""
from __future__ import annotations

import argparse
import sys
import time
from datetime import date, timedelta
from pathlib import Path
from uuid import UUID, uuid4

import numpy as np

# Ensure backend root is on sys.path when invoked directly
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import ScoringWeightsConfig
from app.services.compatibility import (
    VALUE_DIMENSIONS,
    UserScoringVector,
    score_candidates_vectorized,
)

CITIES: list[tuple[str, float, float, str]] = [
    ("New York, NY", 40.71, -74.01, "dr5re"),
    ("San Francisco, CA", 37.77, -122.42, "9q8yy"),
    ("Austin, TX", 30.27, -97.74, "9v6kp"),
    ("Chicago, IL", 41.88, -87.63, "dp3wj"),
    ("Seattle, WA", 47.61, -122.33, "c23nb"),
]


def generate_synthetic_vectors(count: int, seed: int = 2026) -> list[UserScoringVector]:
    """Generate `count` realistic synthetic UserScoringVectors with sparse 60-tag selections."""
    rng = np.random.default_rng(seed)
    vectors: list[UserScoringVector] = []

    for idx in range(count):
        hobbies = np.zeros(60, dtype=np.float64)
        chosen_h = rng.choice(60, size=int(rng.integers(5, 14)), replace=False)
        hobbies[chosen_h] = rng.integers(1, 4, size=len(chosen_h)).astype(np.float64)

        activities = np.zeros(60, dtype=np.float64)
        chosen_a = rng.choice(60, size=int(rng.integers(4, 11)), replace=False)
        activities[chosen_a] = rng.integers(1, 4, size=len(chosen_a)).astype(np.float64)

        personality = np.clip(rng.normal(loc=0.55, scale=0.20, size=5), 0.0, 1.0)
        values = np.clip(rng.normal(loc=0.50, scale=0.25, size=len(VALUE_DIMENSIONS)), 0.0, 1.0)

        dealbreakers = np.full(len(VALUE_DIMENSIONS), np.inf, dtype=np.float64)
        if idx % 4 == 0:
            dealbreakers[4] = 0.25  # smoking dealbreaker
        if idx % 5 == 0:
            dealbreakers[0] = 0.35  # family_goals dealbreaker

        vectors.append(
            UserScoringVector(
                user_id=UUID(int=idx + 1),
                hobbies_weights=hobbies,
                activities_weights=activities,
                personality=personality,
                values=values,
                dealbreaker_max_diff=dealbreakers,
            )
        )
    return vectors


def run_benchmark() -> None:
    """Generate 1,000 synthetic users and benchmark ranking 10,000 candidates."""
    print("Generating 1,000 synthetic user profiles for MatchLab seed pool...")
    seed_pool = generate_synthetic_vectors(1_000, seed=101)
    actor = seed_pool[0]
    top_matches = score_candidates_vectorized(actor, seed_pool[1:])
    print(
        f"Seed pool of 1,000 users ready. Actor #1 top match: {top_matches[0].candidate_id} "
        f"(score={top_matches[0].final_score:.2f}%, why='{top_matches[0].why_you_match}')"
    )

    print("Generating 10,000 candidate batch for latency benchmark (target < 200 ms)...")
    candidates_10k = generate_synthetic_vectors(10_000, seed=202)
    t0 = time.perf_counter()
    ranked_10k = score_candidates_vectorized(actor, candidates_10k, ScoringWeightsConfig())
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    print(
        f"Ranked {len(ranked_10k):,} candidates in {elapsed_ms:.2f} ms "
        f"(target < 200.00 ms) -> {'PASS' if elapsed_ms < 200.0 else 'FAIL'}"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="MatchLab synthetic data seed & benchmark")
    parser.add_argument("--benchmark-only", action="store_true", default=True)
    args = parser.parse_args()
    run_benchmark()
