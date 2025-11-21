"""
identitybridge.matching.deterministic

Deterministic matching rules for IdentityBridge.

For now, we keep this intentionally simple:

  - Use exact MRN matches as a strong signal that records belong
    to the same patient.
  - Return a small DataFrame of cluster assignments and flags that
    downstream resolution can use.

The pipeline calls:

    from identitybridge.matching.deterministic import find_deterministic_matches
    deterministic_matches = find_deterministic_matches(df_clean)
"""

from __future__ import annotations

from typing import List, Optional

import pandas as pd

from identitybridge.config import get_config


def _find_first_column(df: pd.DataFrame, candidates: List[str]) -> Optional[str]:
    """
    Return the first column name from `candidates` that exists in `df.columns`,
    or None if none are present.
    """
    for name in candidates:
        if name in df.columns:
            return name
    return None


def find_deterministic_matches(df: pd.DataFrame) -> pd.DataFrame:
    """
    Apply simple deterministic rules to assign records to clusters.

    Current behavior:
      - If an MRN-like column exists, we use exact MRN as the cluster_id.
        Any MRN that appears more than once is considered a deterministic
        match and flagged as auto_merge=True.
      - If no MRN column is found, we fall back to treating each row as
        its own cluster (no auto_merge).

    Parameters
    ----------
    df : pandas.DataFrame
        Cleaned input dataset (after standardize_gpu).

    Returns
    -------
    pandas.DataFrame
        DataFrame indexed like `df` with:
          - cluster_id : str
          - auto_merge : bool (True if deterministic rule says "safe to merge")
          - rule       : str (name of the deterministic rule used)
    """
    # In the future we could read thresholds or rule toggles here
    _ = get_config("thresholds")

    mrn_col = _find_first_column(
        df,
        ["PAT_MRN", "MRN", "MEDICAL_RECORD_NUMBER", "MED_REC_NO"],
    )

    result = pd.DataFrame(index=df.index)

    if mrn_col and mrn_col in df.columns:
        # Normalize MRN to string
        cluster_id = (
            df[mrn_col]
            .astype("string")
            .str.strip()
            .fillna("NO_MRN")
        )
        result["cluster_id"] = cluster_id

        # Group size per MRN
        group_sizes = result.groupby("cluster_id")["cluster_id"].transform("size")

        # We consider any MRN with more than one record a deterministic "auto-merge"
        result["auto_merge"] = group_sizes > 1
        result["rule"] = ""
        result.loc[result["auto_merge"], "rule"] = "MRN_EXACT"
    else:
        # No MRN column found; no deterministic clustering possible
        result["cluster_id"] = df.index.astype(str)
        result["auto_merge"] = False
        result["rule"] = ""

    return result


__all__ = ["find_deterministic_matches"]
