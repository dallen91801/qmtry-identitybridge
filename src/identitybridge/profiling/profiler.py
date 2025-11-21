"""
identitybridge.profiling.profiler

Lightweight dataset profiler used by the IdentityBridge pipeline.

We keep this intentionally simple:
  - Basic shape info
  - Column list + dtypes
  - Missing values per column
  - Some identity-focused metrics if common columns exist (DOB, SSN, MRN, last name)
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

import pandas as pd


def _find_first_column(df: pd.DataFrame, candidates: List[str]) -> Optional[str]:
    """
    Return the first column name from `candidates` that exists in `df.columns`,
    or None if none are present.
    """
    for name in candidates:
        if name in df.columns:
            return name
    return None


def profile_dataset(df: pd.DataFrame) -> Dict[str, Any]:
    """
    Build a small profiling report for the given DataFrame.

    Parameters
    ----------
    df : pandas.DataFrame
        Input dataset.

    Returns
    -------
    dict
        JSON-serializable dictionary with basic profiling info.
    """
    report: Dict[str, Any] = {}

    # Basic shape
    report["row_count"] = int(len(df))
    report["column_count"] = int(df.shape[1])
    report["columns"] = list(df.columns)

    # Dtypes (stringified)
    report["dtypes"] = {col: str(dtype) for col, dtype in df.dtypes.items()}

    # Missing per column
    missing_by_col = {}
    for col in df.columns:
        try:
            missing_by_col[col] = int(df[col].isna().sum())
        except Exception:
            # Some exotic dtypes may not support isna cleanly; ignore.
            missing_by_col[col] = None
    report["missing_by_column"] = missing_by_col

    # Identity-focused metrics (only if columns exist)
    dob_col = _find_first_column(df, ["DOB", "BirthDate", "birth_date", "PAT_DOB"])
    ssn_col = _find_first_column(df, ["SSN", "SocialSecurityNumber", "ssn", "PAT_SSN"])
    mrn_col = _find_first_column(df, ["MRN", "MedicalRecordNumber", "mrn", "PAT_MRN"])
    ln_col = _find_first_column(df, ["LastName", "LAST_NAME", "last_name", "surname", "PAT_NAME_LAST"])

    if dob_col:
        report["missing_dob"] = int(df[dob_col].isna().sum())
    if ssn_col:
        report["missing_ssn"] = int(df[ssn_col].isna().sum())
    if mrn_col:
        report["duplicate_mrn"] = int(df[mrn_col].duplicated().sum())
    if ln_col:
        try:
            report["top_last_names"] = (
                df[ln_col].value_counts().head(10).to_dict()
            )
        except Exception:
            report["top_last_names"] = {}

    return report


__all__ = ["profile_dataset"]
# SPARKY_SYNC_TEST
