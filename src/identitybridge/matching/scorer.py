"""
scorer.py
---------
Composite scoring + confidence tiers for QMTRY IdentityBridge™.

Inputs (per row, candidate pair):
    - deterministic_level: "strong" | "weak" | "none"   (from deterministic_match)
    - is_det_strong: bool
    - is_det_weak: bool
    - fuzzy_name_full:   0–100 (optional)
    - fuzzy_name_last:   0–100 (optional)
    - fuzzy_address1:    0–100 (optional)
    - fuzzy_email:       0–100 (optional)
    - fuzzy_phone:       0–100 (optional)

Outputs:
    - composite_score:   0–1
    - confidence_tier:   "auto_merge" | "high" | "medium" | "low" | "reject"
    - is_auto_merge:     bool
    - is_auto_reject:    bool
    - needs_review:      bool

Config-driven via thresholds.yaml:

thresholds:
  weights:
    deterministic_strong: 1.0
    deterministic_weak:   0.6
    name_full:            0.5
    name_last:            0.2
    address1:             0.15
    email:                0.1
    phone:                0.05

  confidence_buckets:
    auto_merge:
      min_score: 0.95
    high:
      min_score: 0.90
    medium:
      min_score: 0.80
    low:
      min_score: 0.60
    reject:
      max_score: 0.60

  auto_merge_rules:
    min_score: 0.95

  rejection_rules:
    max_score: 0.50

If any of these are missing, defaults are applied.
"""

from __future__ import annotations

from typing import Any, Dict, Optional, Union

import pandas as pd

try:
    import cudf  # type: ignore

    HAS_GPU = True
    CUDF_DF = cudf.DataFrame  # type: ignore[attr-defined]
except ImportError:  # pragma: no cover
    HAS_GPU = False
    cudf = None  # type: ignore
    CUDF_DF = object  # type: ignore

from identitybridge.config import get_config

DataFrameLike = Union[pd.DataFrame, "cudf.DataFrame"]


# ---------------------------------------------------------------------------
# Backend helpers: pandas vs cuDF
# ---------------------------------------------------------------------------

def _is_cudf_df(df: Any) -> bool:
    return HAS_GPU and isinstance(df, CUDF_DF)


def _to_pandas(df: DataFrameLike) -> pd.DataFrame:
    if _is_cudf_df(df):
        return df.to_pandas()  # type: ignore[no-any-return]
    if isinstance(df, pd.DataFrame):
        return df
    return pd.DataFrame(df)


def _from_pandas(pdf: pd.DataFrame, like: DataFrameLike) -> DataFrameLike:
    if _is_cudf_df(like):
        return cudf.from_pandas(pdf)  # type: ignore[no-any-return]
    return pdf


# ---------------------------------------------------------------------------
# Defaults & config helpers
# ---------------------------------------------------------------------------

def _default_weights() -> Dict[str, float]:
    """
    Default feature weights if thresholds.yaml doesn't define them.
    These should roughly reflect how much each feature contributes to identity.
    """
    return {
        "deterministic_strong": 1.0,
        "deterministic_weak": 0.6,
        "name_full": 0.5,
        "name_last": 0.2,
        "address1": 0.15,
        "email": 0.1,
        "phone": 0.05,
    }


def _load_weights(thresholds: Optional[Dict[str, Any]]) -> Dict[str, float]:
    if thresholds is None:
        return _default_weights()
    w = thresholds.get("weights", {}) or {}
    defaults = _default_weights()
    # Overlay provided weights on defaults
    merged = {**defaults, **{k: float(v) for k, v in w.items()}}
    return merged


def _default_confidence_buckets() -> Dict[str, Dict[str, float]]:
    return {
        "auto_merge": {"min_score": 0.95},
        "high": {"min_score": 0.90},
        "medium": {"min_score": 0.80},
        "low": {"min_score": 0.60},
        "reject": {"max_score": 0.60},
    }


def _load_confidence_buckets(thresholds: Optional[Dict[str, Any]]) -> Dict[str, Dict[str, float]]:
    defaults = _default_confidence_buckets()
    if thresholds is None:
        return defaults
    cfg = thresholds.get("confidence_buckets", {}) or {}
    out = defaults.copy()
    for tier, vals in cfg.items():
        if isinstance(vals, dict):
            merged = out.get(tier, {}).copy()
            for k, v in vals.items():
                try:
                    merged[k] = float(v)
                except Exception:
                    continue
            out[tier] = merged
    return out


def _load_cutoffs(thresholds: Optional[Dict[str, Any]], buckets: Dict[str, Dict[str, float]]) -> Dict[str, float]:
    """
    Derive key cutoffs for auto-merge & reject from thresholds or buckets.
    """
    auto_cfg = (thresholds or {}).get("auto_merge_rules", {}) if thresholds else {}
    rej_cfg = (thresholds or {}).get("rejection_rules", {}) if thresholds else {}

    auto_min = float(auto_cfg.get("min_score", buckets["auto_merge"].get("min_score", 0.95)))
    reject_max = float(rej_cfg.get("max_score", buckets["reject"].get("max_score", 0.50)))

    high_min = float(buckets["high"].get("min_score", 0.90))
    med_min = float(buckets["medium"].get("min_score", 0.80))
    low_min = float(buckets["low"].get("min_score", 0.60))

    return {
        "auto_min": auto_min,
        "reject_max": reject_max,
        "high_min": high_min,
        "med_min": med_min,
        "low_min": low_min,
    }


# ---------------------------------------------------------------------------
# Composite scorer
# ---------------------------------------------------------------------------

class CompositeScorer:
    """
    Combines deterministic and fuzzy scores into a single composite score
    and assigns confidence tiers.

    Typical usage:
        from identitybridge.matching import CompositeScorer
        from identitybridge.config import get_config

        conf = get_config()
        scorer = CompositeScorer(conf.thresholds.model_dump())
        pairs_scored = scorer.score(pairs_with_fuzzy_and_det)
    """

    def __init__(self, thresholds: Optional[Dict[str, Any]] = None) -> None:
        self._raw_thresholds = thresholds
        if thresholds is None:
            try:
                conf = get_config()
                thresholds = conf.thresholds.model_dump()  # type: ignore[attr-defined]
            except Exception:
                thresholds = None

        self.thresholds = thresholds or {}
        self.weights = _load_weights(self.thresholds)
        self.buckets = _load_confidence_buckets(self.thresholds)
        self.cutoffs = _load_cutoffs(self.thresholds, self.buckets)

    # ---------------------------------------------- #
    # Public API
    # ---------------------------------------------- #

    def score(self, pairs_df: DataFrameLike) -> DataFrameLike:
        """
        Add composite_score + confidence flags to a candidate-pairs DataFrame.

        Expects:
            is_det_strong, is_det_weak, deterministic_level,
            fuzzy_name_full, fuzzy_name_last, fuzzy_address1,
            fuzzy_email, fuzzy_phone  (any missing features are treated as 0).
        """
        pdf = _to_pandas(pairs_df).copy()
        idx = pdf.index

        # Deterministic features as 0/1
        if "is_det_strong" in pdf.columns:
            det_strong = pdf["is_det_strong"].astype(bool).astype(float)
        else:
            det_strong = pd.Series(0.0, index=idx)

        if "is_det_weak" in pdf.columns:
            det_weak = pdf["is_det_weak"].astype(bool).astype(float)
        else:
            det_weak = pd.Series(0.0, index=idx)

        # Helper for fuzzy features -> 0–1
        def norm_fuzzy(col: str) -> pd.Series:
            if col not in pdf.columns:
                return pd.Series(0.0, index=idx)
            return pdf[col].astype(float).fillna(0.0) / 100.0

        name_full = norm_fuzzy("fuzzy_name_full")
        name_last = norm_fuzzy("fuzzy_name_last")
        addr1 = norm_fuzzy("fuzzy_address1")
        email = norm_fuzzy("fuzzy_email")
        phone = norm_fuzzy("fuzzy_phone")

        # Weighted composite score
        feat_map: Dict[str, pd.Series] = {
            "deterministic_strong": det_strong,
            "deterministic_weak": det_weak,
            "name_full": name_full,
            "name_last": name_last,
            "address1": addr1,
            "email": email,
            "phone": phone,
        }

        num = pd.Series(0.0, index=idx)
        denom = 0.0

        for key, feature_series in feat_map.items():
            w = float(self.weights.get(key, 0.0))
            if w <= 0:
                continue
            num = num + w * feature_series
            denom += w

        if denom > 0:
            composite = num / denom
        else:
            composite = pd.Series(0.0, index=idx)

        pdf["composite_score"] = composite.clip(lower=0.0, upper=1.0)

        # Confidence tiering
        cut = self.cutoffs
        score = pdf["composite_score"]

        # Start with base tiers
        tier = pd.Series("low", index=idx)

        # Reject below low_min
        tier[score < cut["low_min"]] = "reject"
        # Medium
        tier[(score >= cut["med_min"]) & (score < cut["high_min"])] = "medium"
        # High
        tier[score >= cut["high_min"]] = "high"

        # Auto-merge: deterministic strong OR extremely high score
        det_strong_bool = det_strong.astype(bool)
        is_auto_merge = det_strong_bool | (score >= cut["auto_min"])
        tier[is_auto_merge] = "auto_merge"

        # Auto-reject: very low score (below rejection max)
        is_auto_reject = score <= cut["reject_max"]
        tier[is_auto_reject] = "reject"

        needs_review = ~(is_auto_merge | is_auto_reject)

        pdf["confidence_tier"] = tier
        pdf["is_auto_merge"] = is_auto_merge
        pdf["is_auto_reject"] = is_auto_reject
        pdf["needs_review"] = needs_review

        return _from_pandas(pdf, pairs_df)


# ---------------------------------------------------------------------------
# Convenience function
# ---------------------------------------------------------------------------

def compute_composite_scores(
    pairs_df: DataFrameLike,
    thresholds: Optional[Dict[str, Any]] = None,
) -> DataFrameLike:
    """
    Functional wrapper for CompositeScorer.score().
    """
    scorer = CompositeScorer(thresholds=thresholds)
    return scorer.score(pairs_df)
