"""Unit and benchmark tests for the pure NumPy compatibility engine.

Covers:
1. Identical users (~96-100 score; E has mild complementarity)
2. Opposite users (near-zero score)
3. Dealbreaker violation (sets directional and mutual score to 0.0)
4. Missing optional data (renormalizes category weights cleanly)
5. Symmetry: final_score(A, B) == final_score(B, A)
6. Determinism across repeated runs
7. Performance benchmark: rank 10,000 candidates in under 200 ms
"""
from __future__ import annotations

import time
import unittest
from uuid import UUID, uuid4

import numpy as np

from app.core.config import ScoringWeightsConfig
from app.services.compatibility import (
    UserScoringVector,
    build_dealbreaker_vector,
    build_tag_vector,
    normalize_likert_big_five,
    score_candidates_vectorized,
)


def _make_user(
    hobbies: dict[int, int] | None = None,
    activities: dict[int, int] | None = None,
    personality: list[float] | None = None,
    values: list[float] | None = None,
    dealbreakers: dict[str, float] | None = None,
    user_id: UUID | None = None,
) -> UserScoringVector:
    return UserScoringVector(
        user_id=user_id or uuid4(),
        hobbies_weights=build_tag_vector(hobbies or {}),
        activities_weights=build_tag_vector(activities or {}),
        personality=np.array(personality, dtype=np.float64) if personality is not None else None,
        values=np.array(values, dtype=np.float64) if values is not None else None,
        dealbreaker_max_diff=build_dealbreaker_vector(dealbreakers),
    )


class CompatibilityEngineTests(unittest.TestCase):
    """Comprehensive test suite for MatchLab compatibility engine."""

    def test_identical_users_score_near_perfect(self) -> None:
        """Identical users achieve 100% on hobbies, activities, values, and ~95%+ overall."""
        u1 = _make_user(
            hobbies={1: 3, 5: 2, 17: 3, 39: 3},
            activities={13: 3, 32: 2, 47: 3},
            personality=[0.8, 0.75, 0.6, 0.85, 0.25],
            values=[0.9, 0.8, 0.3, 0.7, 0.0, 0.4, 0.6, 0.7, 0.8],
        )
        u2 = _make_user(
            hobbies={1: 3, 5: 2, 17: 3, 39: 3},
            activities={13: 3, 32: 2, 47: 3},
            personality=[0.8, 0.75, 0.6, 0.85, 0.25],
            values=[0.9, 0.8, 0.3, 0.7, 0.0, 0.4, 0.6, 0.7, 0.8],
        )
        res = score_candidates_vectorized(u1, [u2])[0]
        self.assertEqual(res.hobbies_score, 100.0)
        self.assertEqual(res.activities_score, 100.0)
        self.assertEqual(res.values_score, 100.0)
        self.assertGreaterEqual(res.final_score, 96.0)
        self.assertFalse(res.dealbreaker_triggered)

    def test_opposite_users_score_very_low(self) -> None:
        """Users with disjoint tags and maximally opposite traits/values score near 0."""
        u1 = _make_user(
            hobbies={1: 3, 2: 3, 3: 3},
            activities={10: 3, 11: 3},
            personality=[1.0, 1.0, 1.0, 1.0, 1.0],
            values=[1.0] * 9,
        )
        u2 = _make_user(
            hobbies={50: 3, 51: 3, 52: 3},
            activities={58: 3, 59: 3},
            personality=[0.0, 0.0, 0.0, 0.0, 0.0],
            values=[0.0] * 9,
        )
        res = score_candidates_vectorized(u1, [u2])[0]
        self.assertEqual(res.hobbies_score, 0.0)
        self.assertEqual(res.activities_score, 0.0)
        self.assertEqual(res.values_score, 0.0)
        self.assertLessEqual(res.final_score, 5.0)

    def test_dealbreaker_violation_zeros_mutual_score(self) -> None:
        """Violating a dealbreaker in either direction zeroes the mutual geometric mean score."""
        non_smoker = _make_user(
            hobbies={1: 3, 5: 3},
            activities={13: 3},
            personality=[0.7, 0.7, 0.6, 0.8, 0.3],
            values=[0.8, 0.8, 0.5, 0.5, 0.0, 0.2, 0.5, 0.5, 0.8],
            dealbreakers={"smoking": 0.1},
        )
        heavy_smoker = _make_user(
            hobbies={1: 3, 5: 3},
            activities={13: 3},
            personality=[0.7, 0.7, 0.6, 0.8, 0.3],
            values=[0.8, 0.8, 0.5, 0.5, 1.0, 0.2, 0.5, 0.5, 0.8],
        )
        res_ab = score_candidates_vectorized(non_smoker, [heavy_smoker])[0]
        self.assertTrue(res_ab.dealbreaker_triggered)
        self.assertEqual(res_ab.score_a_to_b, 0.0)
        self.assertGreater(res_ab.score_b_to_a, 80.0)
        self.assertEqual(res_ab.final_score, 0.0)

        # Reverse direction: heavy_smoker viewing non_smoker still yields 0 mutual score
        res_ba = score_candidates_vectorized(heavy_smoker, [non_smoker])[0]
        self.assertTrue(res_ba.dealbreaker_triggered)
        self.assertEqual(res_ba.final_score, 0.0)

    def test_missing_optional_categories_renormalize_weights(self) -> None:
        """If activities or hobbies are omitted, remaining weights renormalize to 100%."""
        u1 = _make_user(
            hobbies={1: 3, 2: 3},
            activities={},  # Missing activities
            personality=None,  # Missing personality
            values=[0.5] * 9,
        )
        u2 = _make_user(
            hobbies={1: 3, 2: 3},
            activities={10: 3},
            personality=[0.5] * 5,
            values=[0.5] * 9,
        )
        res = score_candidates_vectorized(u1, [u2])[0]
        # Both hobbies and values are 100% identical, and missing categories are renormalized
        self.assertEqual(res.hobbies_score, 100.0)
        self.assertEqual(res.values_score, 100.0)
        self.assertEqual(res.final_score, 100.0)

    def test_one_sided_tag_coverage_punished_by_geometric_mean(self) -> None:
        """Directional tag coverage (sum(min)/sum(viewer)) makes score(A->B) != score(B->A) on asymmetric profiles."""
        narrow_user = _make_user(
            hobbies={1: 3, 2: 3},
            activities={10: 3},
            personality=[0.7, 0.7, 0.5, 0.8, 0.3],
            values=[0.8] * 9,
        )
        broad_user = _make_user(
            hobbies={1: 3, 2: 3, 3: 3, 4: 3, 5: 3, 6: 3, 7: 3, 8: 3, 9: 3, 10: 3},
            activities={10: 3, 11: 3, 12: 3, 13: 3, 14: 3},
            personality=[0.7, 0.7, 0.7, 0.8, 0.3],
            values=[0.8] * 9,
        )
        res_ab = score_candidates_vectorized(narrow_user, [broad_user])[0]
        res_ba = score_candidates_vectorized(broad_user, [narrow_user])[0]

        # narrow_user has 100% of their tags covered by broad_user, while broad_user has only 20% covered
        self.assertGreater(res_ab.score_a_to_b, res_ab.score_b_to_a + 20.0)
        self.assertAlmostEqual(res_ab.score_a_to_b, res_ba.score_b_to_a, places=2)
        self.assertAlmostEqual(res_ab.score_b_to_a, res_ba.score_a_to_b, places=2)
        # Geometric mean final_score is symmetric and strictly less than the arithmetic mean
        self.assertEqual(res_ab.final_score, res_ba.final_score)
        arith_mean = 0.5 * (res_ab.score_a_to_b + res_ab.score_b_to_a)
        self.assertLess(res_ab.final_score, arith_mean)

    def test_symmetry_and_determinism(self) -> None:
        """score(A, B) == score(B, A) and repeated evaluations produce identical rankings."""
        u_a = _make_user(
            hobbies={1: 3, 4: 2, 19: 1, 42: 3},
            activities={12: 2, 33: 3, 48: 2},
            personality=[0.65, 0.80, 0.45, 0.70, 0.30],
            values=[0.7, 0.85, 0.2, 0.6, 0.0, 0.3, 0.5, 0.6, 0.75],
            dealbreakers={"family_goals": 0.4},
        )
        u_b = _make_user(
            hobbies={1: 2, 4: 3, 25: 2, 42: 2},
            activities={12: 3, 33: 1, 55: 3},
            personality=[0.72, 0.68, 0.65, 0.78, 0.40],
            values=[0.8, 0.75, 0.3, 0.5, 0.1, 0.4, 0.6, 0.5, 0.70],
            dealbreakers={"smoking": 0.3},
        )
        ab = score_candidates_vectorized(u_a, [u_b])[0]
        ba = score_candidates_vectorized(u_b, [u_a])[0]
        self.assertEqual(ab.final_score, ba.final_score)
        self.assertEqual(ab.hobbies_score, ba.hobbies_score)
        self.assertEqual(ab.personality_score, ba.personality_score)
        self.assertEqual(ab.values_score, ba.values_score)

        # Determinism check
        run1 = [r.final_score for r in score_candidates_vectorized(u_a, [u_b, u_a])]
        run2 = [r.final_score for r in score_candidates_vectorized(u_a, [u_b, u_a])]
        self.assertEqual(run1, run2)

    def test_likert_20_item_normalization(self) -> None:
        """20 Likert responses (1..5) normalize accurately to [0.0, 1.0]."""
        vec = normalize_likert_big_five([5, 5, 5, 5, 1, 1, 1, 1, 3, 3, 3, 3, 4, 4, 4, 4, 2, 2, 2, 2])
        np.testing.assert_allclose(vec, np.array([1.0, 0.0, 0.5, 0.75, 0.25]))

    def test_benchmark_10k_candidates_under_200ms(self) -> None:
        """Rank 10,000 synthetic candidates in under 200 ms using vectorized NumPy."""
        rng = np.random.default_rng(42)
        actor_h = np.zeros(60, dtype=np.float64)
        actor_h[rng.choice(60, size=10, replace=False)] = rng.integers(1, 4, size=10)
        actor_a = np.zeros(60, dtype=np.float64)
        actor_a[rng.choice(60, size=8, replace=False)] = rng.integers(1, 4, size=8)
        actor = UserScoringVector(
            user_id=uuid4(),
            hobbies_weights=actor_h,
            activities_weights=actor_a,
            personality=rng.random(5, dtype=np.float64),
            values=rng.random(9, dtype=np.float64),
            dealbreaker_max_diff=np.array([0.5, np.inf, np.inf, np.inf, 0.2, np.inf, np.inf, np.inf, np.inf]),
        )
        n_cand = 10_000
        h_mat = rng.integers(0, 4, size=(n_cand, 60)).astype(np.float64)
        a_mat = rng.integers(0, 4, size=(n_cand, 60)).astype(np.float64)
        p_mat = rng.random((n_cand, 5), dtype=np.float64)
        v_mat = rng.random((n_cand, 9), dtype=np.float64)
        db_row = np.full(9, np.inf, dtype=np.float64)

        candidates = [
            UserScoringVector(
                user_id=UUID(int=i + 1),
                hobbies_weights=h_mat[i],
                activities_weights=a_mat[i],
                personality=p_mat[i],
                values=v_mat[i],
                dealbreaker_max_diff=db_row,
            )
            for i in range(n_cand)
        ]

        t0 = time.perf_counter()
        ranked = score_candidates_vectorized(actor, candidates, ScoringWeightsConfig())
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        print(f"\n[Benchmark] Ranked {len(ranked):,} candidates in {elapsed_ms:.2f} ms")
        self.assertEqual(len(ranked), n_cand)
        self.assertLess(elapsed_ms, 200.0, f"Expected < 200 ms, took {elapsed_ms:.2f} ms")


if __name__ == "__main__":
    unittest.main(verbosity=2)
