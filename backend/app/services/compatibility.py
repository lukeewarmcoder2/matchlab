"""Pure, vectorized NumPy compatibility engine for MatchLab.

Pipeline:
1. Candidate generation & SQL hard filtering happen upstream in MatchingRepository.
2. Vectorized scoring (0-100) over candidate batches in pure NumPy (zero I/O):
   directional_score(A->B) = 0.30*hobbies(A->B) + 0.25*personality + 0.25*values + 0.20*activities(A->B)
   directional_score(B->A) = 0.30*hobbies(B->A) + 0.25*personality + 0.25*values + 0.20*activities(B->A)
   where hobbies(X->Y) = sum(min(w_X, w_Y)) / sum(w_X) (coverage of viewer X's weighted tags by Y).
   final_score = sqrt(score(A->B) * score(B->A))
3. Missing optional category renormalization: if either user omits hobbies or activities
   (all-zero tag vector) or personality/values, available category weights are renormalized
   to sum to 1.0.
4. Dealbreaker enforcement: if candidate B violates any dealbreaker defined by A (or A
   violates any dealbreaker defined by B), the corresponding directional score is set to 0.0,
   causing the mutual geometric mean final_score to become 0.0.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from uuid import UUID

import numpy as np
from numpy.typing import NDArray

from app.core.config import ScoringWeightsConfig, settings

VALUE_DIMENSIONS: tuple[str, ...] = (
    "family_goals",
    "ambition",
    "religion_importance",
    "diet",
    "smoking",
    "drinking",
    "social_energy",
    "weekend_style",
    "financial_style",
)


@dataclass(frozen=True, slots=True)
class UserScoringVector:
    """Pure in-memory numerical representation of a user's questionnaire profile."""

    user_id: UUID
    hobbies_weights: NDArray[np.float64]  # shape: (T,), values in {0, 1, 2, 3}
    activities_weights: NDArray[np.float64]  # shape: (T,), values in {0, 1, 2, 3}
    personality: NDArray[np.float64] | None  # shape: (5,) [O, C, E, A, N] in [0, 1], or None
    values: NDArray[np.float64] | None  # shape: (9,) in [0, 1], or None
    dealbreaker_max_diff: NDArray[np.float64] = field(
        default_factory=lambda: np.full(len(VALUE_DIMENSIONS), np.inf, dtype=np.float64)
    )


@dataclass(frozen=True, slots=True)
class CategoryBreakdown:
    """Explainable per-category compatibility breakdown (all scores 0-100)."""

    candidate_id: UUID
    final_score: float
    score_a_to_b: float
    score_b_to_a: float
    hobbies_score: float
    activities_score: float
    personality_score: float
    values_score: float
    dealbreaker_triggered: bool
    shared_hobby_tag_indices: list[int]
    shared_activity_tag_indices: list[int]
    why_you_match: str


def normalize_likert_big_five(likert_20_items: list[int]) -> NDArray[np.float64]:
    """Convert 20 Likert items (1..5, 4 per trait O, C, E, A, N) into normalized [0, 1] traits."""
    if len(likert_20_items) != 20:
        raise ValueError("Big Five questionnaire requires exactly 20 Likert items (1-5).")
    arr = np.asarray(likert_20_items, dtype=np.float64)
    if np.any((arr < 1.0) | (arr > 5.0)):
        raise ValueError("All Likert responses must be between 1 and 5.")
    reshaped = arr.reshape(5, 4)
    trait_means = reshaped.mean(axis=1)
    return (trait_means - 1.0) / 4.0


def build_tag_vector(
    tag_weights: dict[int, int], num_tags: int = 60
) -> NDArray[np.float64]:
    """Build a dense 1D float64 vector of length num_tags from {tag_id (1-based): importance (1-3)}."""
    vec = np.zeros(num_tags, dtype=np.float64)
    for tag_id, importance in tag_weights.items():
        idx = tag_id - 1
        if 0 <= idx < num_tags and 1 <= importance <= 3:
            vec[idx] = float(importance)
    return vec


def build_dealbreaker_vector(
    dealbreakers: dict[str, float] | None,
) -> NDArray[np.float64]:
    """Convert a dictionary of dimension -> max_allowed_diff into a (9,) float64 threshold array."""
    vec = np.full(len(VALUE_DIMENSIONS), np.inf, dtype=np.float64)
    if not dealbreakers:
        return vec
    for idx, dim in enumerate(VALUE_DIMENSIONS):
        if dim in dealbreakers and dealbreakers[dim] is not None:
            vec[idx] = float(dealbreakers[dim])
    return vec


def compute_directional_tag_coverage_batch(
    actor_vec: NDArray[np.float64],
    candidates_matrix: NDArray[np.float64],
) -> tuple[NDArray[np.float64], NDArray[np.float64], NDArray[np.bool_]]:
    """Compute directional weighted tag coverage:
        cov(A->B) = sum(min(w_A, w_B)) / sum(w_A)
        cov(B->A) = sum(min(w_A, w_B)) / sum(w_B)
    This rewards candidates who cover the viewer's weighted tags and makes sqrt(S(A->B)*S(B->A))
    genuinely penalize one-sided tag profiles while remaining symmetric overall.
    """
    n = candidates_matrix.shape[0]
    actor_sum = float(actor_vec.sum())
    cand_sums: NDArray[np.float64] = candidates_matrix.sum(axis=1)

    valid_mask: NDArray[np.bool_] = (actor_sum > 0.0) & (cand_sums > 0.0)
    min_sum: NDArray[np.float64] = np.minimum(actor_vec[None, :], candidates_matrix).sum(axis=1)

    cov_a_to_b = np.zeros(n, dtype=np.float64)
    cov_b_to_a = np.zeros(n, dtype=np.float64)

    if actor_sum > 0.0:
        cov_a_to_b = np.where(valid_mask, min_sum / actor_sum, 0.0)
    cov_b_to_a = np.divide(
        min_sum,
        cand_sums,
        out=np.zeros(n, dtype=np.float64),
        where=valid_mask,
    )
    return cov_a_to_b, cov_b_to_a, valid_mask


def compute_personality_similarity_batch(
    actor_traits: NDArray[np.float64] | None,
    candidates_traits: NDArray[np.float64],
    candidates_valid_mask: NDArray[np.bool_],
    config: ScoringWeightsConfig,
) -> tuple[NDArray[np.float64], NDArray[np.bool_]]:
    """Compute Big Five compatibility in [0.0, 1.0] across candidate batch (N, 5)."""
    n_candidates = candidates_traits.shape[0]
    if actor_traits is None:
        return np.zeros(n_candidates, dtype=np.float64), np.zeros(n_candidates, dtype=np.bool_)

    diffs = np.abs(actor_traits[None, :] - candidates_traits)  # (N, 5)
    sim_o = 1.0 - diffs[:, 0]
    sim_c = 1.0 - diffs[:, 1]
    sim_a = 1.0 - diffs[:, 3]
    sim_n = 1.0 - diffs[:, 4]

    ideal_gap = config.traits.extraversion_ideal_gap
    denom = max(1e-6, 1.0 - ideal_gap)
    sim_e = np.clip(1.0 - (np.abs(diffs[:, 2] - ideal_gap) / denom), 0.0, 1.0)

    t_cfg = config.traits
    weight_vec = np.array(
        [
            t_cfg.openness,
            t_cfg.conscientiousness,
            t_cfg.extraversion,
            t_cfg.agreeableness,
            t_cfg.neuroticism,
        ],
        dtype=np.float64,
    )
    weight_sum = float(weight_vec.sum())
    weight_vec = weight_vec / weight_sum if weight_sum > 0.0 else np.full(5, 0.2, dtype=np.float64)

    stacked = np.column_stack((sim_o, sim_c, sim_e, sim_a, sim_n))
    scores: NDArray[np.float64] = stacked @ weight_vec
    scores = np.where(candidates_valid_mask, scores, 0.0)
    return scores, candidates_valid_mask.copy()


def compute_values_agreement_batch(
    actor_values: NDArray[np.float64] | None,
    actor_dealbreakers: NDArray[np.float64],
    candidates_values: NDArray[np.float64],
    candidates_dealbreakers: NDArray[np.float64],
    candidates_valid_mask: NDArray[np.bool_],
    config: ScoringWeightsConfig,
) -> tuple[NDArray[np.float64], NDArray[np.bool_], NDArray[np.bool_], NDArray[np.bool_]]:
    """Compute weighted values agreement in [0.0, 1.0] and directional dealbreaker masks."""
    n_candidates = candidates_values.shape[0]
    if actor_values is None:
        zeros_f = np.zeros(n_candidates, dtype=np.float64)
        zeros_b = np.zeros(n_candidates, dtype=np.bool_)
        return zeros_f, zeros_b, zeros_b, zeros_b

    diffs = np.abs(actor_values[None, :] - candidates_values)  # (N, 9)
    dim_sim = 1.0 - diffs

    v_cfg = config.values
    w_vec = np.array(
        [
            v_cfg.family_goals,
            v_cfg.ambition,
            v_cfg.religion_importance,
            v_cfg.diet,
            v_cfg.smoking,
            v_cfg.drinking,
            v_cfg.social_energy,
            v_cfg.weekend_style,
            v_cfg.financial_style,
        ],
        dtype=np.float64,
    )
    w_sum = float(w_vec.sum())
    w_vec = (
        w_vec / w_sum
        if w_sum > 0.0
        else np.full(len(VALUE_DIMENSIONS), 1.0 / len(VALUE_DIMENSIONS))
    )

    raw_scores: NDArray[np.float64] = dim_sim @ w_vec
    scores = np.where(candidates_valid_mask, raw_scores, 0.0)

    violated_a_to_b: NDArray[np.bool_] = candidates_valid_mask & np.any(
        diffs > actor_dealbreakers[None, :], axis=1
    )
    violated_b_to_a: NDArray[np.bool_] = candidates_valid_mask & np.any(
        diffs > candidates_dealbreakers, axis=1
    )
    return scores, candidates_valid_mask.copy(), violated_a_to_b, violated_b_to_a


def _extract_shared_tags_fast(
    actor_vec: NDArray[np.float64],
    cand_matrix: NDArray[np.float64],
) -> list[list[int]]:
    """Extract 1-based shared tag IDs for all N candidates using column-sliced nonzero."""
    n = cand_matrix.shape[0]
    result: list[list[int]] = [[] for _ in range(n)]
    actor_cols = np.flatnonzero(actor_vec > 0.0)
    if actor_cols.size == 0:
        return result
    sub_mask = cand_matrix[:, actor_cols] > 0.0
    rows, cols_local = np.nonzero(sub_mask)
    tag_ids = (actor_cols + 1).tolist()
    for r, c in zip(rows.tolist(), cols_local.tolist()):
        result[r].append(tag_ids[c])
    return result


def _build_explanation(
    final_score: float,
    hobbies_score: float,
    activities_score: float,
    personality_score: float,
    values_score: float,
    dealbreaker_triggered: bool,
    shared_hobby_ids: list[int],
    shared_activity_ids: list[int],
    tag_labels: dict[int, str] | None,
) -> str:
    """Create a concise human-readable 'why you match' summary string."""
    if dealbreaker_triggered:
        return "Core lifestyle or value dealbreaker threshold exceeded."
    if values_score < 80.0 and personality_score < 78.0 and not shared_hobby_ids:
        return f"Balanced compatibility ({int(final_score)}%) across lifestyle and interests."
    highlights: list[str] = []
    if values_score >= 80.0:
        highlights.append(f"strong alignment on core values ({int(values_score)}%)")
    if personality_score >= 78.0:
        highlights.append(f"complementary Big Five temperament ({int(personality_score)}%)")
    if shared_hobby_ids:
        if tag_labels is not None:
            named = [tag_labels.get(tid, f"Tag #{tid}") for tid in shared_hobby_ids[:3]]
            highlights.append(f"shared passion for {', '.join(named)}")
        else:
            highlights.append(f"{len(shared_hobby_ids)} shared high-priority hobbies")
    if shared_activity_ids and activities_score >= 60.0:
        highlights.append(f"{len(shared_activity_ids)} matching weekend activities")
    return "You match on " + ", ".join(highlights) + "."


def score_candidates_vectorized(
    actor: UserScoringVector,
    candidates: list[UserScoringVector],
    config: ScoringWeightsConfig | None = None,
    tag_labels: dict[int, str] | None = None,
) -> list[CategoryBreakdown]:
    """Score and rank a batch of candidates against actor using pure vectorized NumPy ops."""
    if not candidates:
        return []
    cfg = config or settings.scoring
    n = len(candidates)

    cand_hobbies = np.asarray([c.hobbies_weights for c in candidates], dtype=np.float64)
    cand_activities = np.asarray([c.activities_weights for c in candidates], dtype=np.float64)

    cand_pers_valid = np.fromiter(
        (c.personality is not None for c in candidates), dtype=np.bool_, count=n
    )
    z5 = np.zeros(5, dtype=np.float64)
    cand_pers = np.asarray(
        [c.personality if c.personality is not None else z5 for c in candidates],
        dtype=np.float64,
    )

    cand_val_valid = np.fromiter(
        (c.values is not None for c in candidates), dtype=np.bool_, count=n
    )
    z9 = np.zeros(len(VALUE_DIMENSIONS), dtype=np.float64)
    cand_vals = np.asarray(
        [c.values if c.values is not None else z9 for c in candidates],
        dtype=np.float64,
    )
    cand_dealbreakers = np.asarray([c.dealbreaker_max_diff for c in candidates], dtype=np.float64)

    hobbies_ab, hobbies_ba, hobbies_valid = compute_directional_tag_coverage_batch(
        actor.hobbies_weights, cand_hobbies
    )
    activities_ab, activities_ba, activities_valid = compute_directional_tag_coverage_batch(
        actor.activities_weights, cand_activities
    )
    pers_sim, pers_valid = compute_personality_similarity_batch(
        actor.personality, cand_pers, cand_pers_valid, cfg
    )
    vals_sim, vals_valid, violated_a_to_b, violated_b_to_a = compute_values_agreement_batch(
        actor.values,
        actor.dealbreaker_max_diff,
        cand_vals,
        cand_dealbreakers,
        cand_val_valid,
        cfg,
    )

    base_weights = np.array(
        [
            cfg.hobbies_weight,
            cfg.personality_weight,
            cfg.values_weight,
            cfg.activities_weight,
        ],
        dtype=np.float64,
    )
    valid_matrix = np.column_stack(
        (hobbies_valid, pers_valid, vals_valid, activities_valid)
    ).astype(np.float64)
    active_weights = valid_matrix * base_weights[None, :]
    weight_sums = active_weights.sum(axis=1, keepdims=True)
    norm_weights = np.divide(
        active_weights,
        weight_sums,
        out=np.zeros_like(active_weights),
        where=weight_sums > 0.0,
    )

    cat_matrix_ab = np.column_stack((hobbies_ab, pers_sim, vals_sim, activities_ab))
    cat_matrix_ba = np.column_stack((hobbies_ba, pers_sim, vals_sim, activities_ba))

    raw_ab = (cat_matrix_ab * norm_weights).sum(axis=1) * 100.0
    raw_ba = (cat_matrix_ba * norm_weights).sum(axis=1) * 100.0

    score_a_to_b = np.where(violated_a_to_b, 0.0, raw_ab)
    score_b_to_a = np.where(violated_b_to_a, 0.0, raw_ba)
    final_scores = np.round(np.sqrt(score_a_to_b * score_b_to_a), 2)

    hobbies_mutual = np.sqrt(hobbies_ab * hobbies_ba) * 100.0
    activities_mutual = np.sqrt(activities_ab * activities_ba) * 100.0

    score_ab_list: list[float] = np.round(score_a_to_b, 2).tolist()
    score_ba_list: list[float] = np.round(score_b_to_a, 2).tolist()
    final_list: list[float] = final_scores.tolist()
    h_list: list[float] = np.round(hobbies_mutual, 2).tolist()
    a_list: list[float] = np.round(activities_mutual, 2).tolist()
    p_list: list[float] = np.round(pers_sim * 100.0, 2).tolist()
    v_list: list[float] = np.round(vals_sim * 100.0, 2).tolist()
    db_list: list[bool] = (violated_a_to_b | violated_b_to_a).tolist()

    order: list[int] = np.argsort(-final_scores, kind="stable").tolist()
    shared_hobbies_all = _extract_shared_tags_fast(actor.hobbies_weights, cand_hobbies)
    shared_activities_all = _extract_shared_tags_fast(actor.activities_weights, cand_activities)

    results: list[CategoryBreakdown] = [
        CategoryBreakdown(
            candidate_id=candidates[i].user_id,
            final_score=final_list[i],
            score_a_to_b=score_ab_list[i],
            score_b_to_a=score_ba_list[i],
            hobbies_score=h_list[i],
            activities_score=a_list[i],
            personality_score=p_list[i],
            values_score=v_list[i],
            dealbreaker_triggered=db_list[i],
            shared_hobby_tag_indices=shared_hobbies_all[i],
            shared_activity_tag_indices=shared_activities_all[i],
            why_you_match=_build_explanation(
                final_score=final_list[i],
                hobbies_score=h_list[i],
                activities_score=a_list[i],
                personality_score=p_list[i],
                values_score=v_list[i],
                dealbreaker_triggered=db_list[i],
                shared_hobby_ids=shared_hobbies_all[i],
                shared_activity_ids=shared_activities_all[i],
                tag_labels=tag_labels,
            ),
        )
        for i in order
    ]
    return results
