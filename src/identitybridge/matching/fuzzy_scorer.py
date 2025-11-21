"""
identitybridge.matching.fuzzy_scorer

Fuzzy matching layer for IdentityBridge.

For now this is a minimal, pipeline-friendly implementation:

  - We assume the input DataFrame already contains a BLOCK_KEY_1
    column created by identitybridge.blocking.blocker.create_blocks.
  - We DO NOT yet compute real fuzzy scores. Instead, we:
      * Copy the DataFrame
      * Ensure a 'composite_score' column exists
      * Ensure a 'confidence' column exists (e.g., HIGH)

This lets the pipeline run end-to-end while we stabilize the rest
of the code. Later we can plug in RapidFuzz or GPU-accelerated scoring
without changing pipeline.py.
"""

from __future__ import annotations

from typing import Any

import pandas as pd

try:
    # RapidFuzz is in requirements; we don't actually need it for this stub,
    # but we import it to make future enhancements easier.
    from rapidfuzz import fuzz  # type: ignore  # noqa: F401
    _RAPIDFUZZ_AVAILABLE = True
except Exception:
    _RAPIDFUZZ_AVAILABLE = False


def fuzzy_score_blocks(df_blocks: pd.DataFrame) -> pd.DataFrame:
    """
    Minimal stub implementation used by the pipeline.

    Parameters
    ----------
    df_blocks : pandas.DataFrame
        Output from create_blocks(), expected to contain a BLOCK_KEY_1 column
        plus the cleaned identity columns.

    Returns
    -------
    pandas.DataFrame
        Same DataFrame with additional columns:
          - composite_score : float
          - confidence      : str  (e.g., 'HIGH')
    """
    df = df_blocks.copy()

    # Ensure blocking key exists; if not, create a default one
    if "BLOCK_KEY_1" not in df.columns:
        df["BLOCK_KEY_1"] = "UNBLOCKED"

    # For now, we don't compute real fuzzy similarity.
    # We just mark everything as high-confidence with a max score.
    if "composite_score" not in df.columns:
        df["composite_score"] = 100.0

    if "confidence" not in df.columns:
        df["confidence"] = "HIGH"

    return df


__all__ = ["fuzzy_score_blocks"]
