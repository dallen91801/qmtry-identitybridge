"""
identitybridge.resolution.resolver

Resolution logic for combining deterministic and fuzzy matches.

In this first-cut implementation, we keep resolution deliberately simple:

  - Start from the fuzzy_candidates DataFrame (which is basically the
    cleaned identity rows plus BLOCK_KEY_1, composite_score, confidence).
  - Join in deterministic match info (cluster_id, auto_merge, rule)
    on the DataFrame index.
  - Derive a 'needs_review' flag.

This gives the pipeline something concrete to work with and feeds the
QA summary builder in pipeline.py:

    resolved = resolve_duplicates(fuzzy_candidates, deterministic_matches)
"""

from __future__ import annotations

from typing import Any

import pandas as pd


def resolve_duplicates(
    fuzzy_candidates: pd.DataFrame,
    deterministic_matches: pd.DataFrame,
) -> pd.DataFrame:
    """
    Combine fuzzy candidates and deterministic matches into a single
    "resolved" DataFrame.

    Current behavior:
      - Use fuzzy_candidates as the base rows.
      - Left-join deterministic_matches on index to add:
            cluster_id, auto_merge, rule
      - If auto_merge is missing, default to False.
      - If composite_score is missing, default to 100.0.
      - If needs_review is missing, default to False.

    Parameters
    ----------
    fuzzy_candidates : pandas.DataFrame
        Output from fuzzy_score_blocks().
    deterministic_matches : pandas.DataFrame
        Output from find_deterministic_matches().

    Returns
    -------
    pandas.DataFrame
        DataFrame suitable for mapping to Epic identity and for QA summaries.
    """
    # Start from fuzzy candidates
    df = fuzzy_candidates.copy()

    # Align deterministic matches by index
    det = deterministic_matches.reindex(df.index)

    # Bring over known columns if they exist
    for col in ["cluster_id", "auto_merge", "rule"]:
        if col in det.columns:
            df[col] = det[col]

    # Ensure auto_merge is a boolean column
    if "auto_merge" not in df.columns:
        df["auto_merge"] = False
    else:
        df["auto_merge"] = df["auto_merge"].fillna(False).astype(bool)

    # Ensure composite_score exists
    if "composite_score" not in df.columns:
        df["composite_score"] = 100.0
    else:
        df["composite_score"] = df["composite_score"].fillna(100.0).astype(float)

    # needs_review: later we can derive this from score thresholds
    if "needs_review" not in df.columns:
        df["needs_review"] = False
    else:
        df["needs_review"] = df["needs_review"].fillna(False).astype(bool)

    return df


__all__ = ["resolve_duplicates"]
