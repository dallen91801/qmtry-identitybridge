"""
name_cleaner.py
---------------
Name parsing and enhancement utilities for QMTRY IdentityBridge™.

Responsibilities:
    - Normalize full names (strip, collapse whitespace, upper-case)
    - Split full name strings into first / middle / last / suffix
    - Optionally generate phonetic keys (Soundex) for blocking:
        * soundex_first
        * soundex_last

Works with:
    - pandas.DataFrame
    - cudf.DataFrame (GPU) with safe conversions as needed

Public API (used via __init__.py):
    clean_name(df, full_name_col=None, first_name_col="FirstName", ...)

Lower-level utilities:
    normalize_whitespace(text)
    split_full_name(text)
    compute_soundex(text)
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Optional, Tuple, Union

import pandas as pd

try:
    import cudf  # type: ignore

    HAS_GPU = True
    CUDF_DF = cudf.DataFrame  # type: ignore[attr-defined]
    CUDF_SERIES = cudf.Series  # type: ignore[attr-defined]
except ImportError:  # pragma: no cover - environment without RAPIDS
    HAS_GPU = False
    cudf = None  # type: ignore
    CUDF_DF = object  # type: ignore
    CUDF_SERIES = object  # type: ignore

try:
    # 'soundex' package is listed in requirements.txt
    from soundex import Soundex

    _soundex = Soundex()
except Exception:  # pragma: no cover - if soundex not installed yet
    _soundex = None

DataFrameLike = Union[pd.DataFrame, "cudf.DataFrame"]


# ---------------------------------------------------------------------------
# Simple text utilities
# ---------------------------------------------------------------------------

def normalize_whitespace(text: Optional[str]) -> str:
    """Strip leading/trailing spaces and collapse internal whitespace."""
    if text is None:
        return ""
    return " ".join(str(text).strip().split())


def to_upper(text: Optional[str]) -> str:
    """Upper-case helper with None-handling."""
    return normalize_whitespace(text).upper()


# ---------------------------------------------------------------------------
# Name splitting logic
# ---------------------------------------------------------------------------

_SUFFIXES = {"JR", "SR", "II", "III", "IV", "V"}
_PREFIXES = {"MR", "MRS", "MS", "DR"}


@dataclass
class NameParts:
    first: Optional[str] = None
    middle: Optional[str] = None
    last: Optional[str] = None
    suffix: Optional[str] = None


def split_full_name(full_name: Optional[str]) -> NameParts:
    """
    Split a full name string into (first, middle, last, suffix).

    Rules of thumb (good enough for bulk conversion):
        - Normalize whitespace and upper-case.
        - If first token looks like a prefix (MR, MRS, DR), drop it.
        - If last token is a known suffix (JR, SR, III, etc.), pull it off.
        - First remaining token → first name.
        - Last remaining token → last name.
        - Anything in the middle → middle name (joined by single spaces).
    """
    norm = to_upper(full_name)
    if not norm:
        return NameParts()

    parts = norm.split(" ")

    # Strip prefix at the start
    if parts and parts[0] in _PREFIXES:
        parts = parts[1:]

    if not parts:
        return NameParts()

    suffix = None
    # Pull suffix from end if recognized
    if parts[-1] in _SUFFIXES:
        suffix = parts[-1]
        parts = parts[:-1]

    if not parts:
        return NameParts(suffix=suffix)

    if len(parts) == 1:
        # Single token → treat as last name (conservative)
        return NameParts(first=None, middle=None, last=parts[0], suffix=suffix)

    if len(parts) == 2:
        first, last = parts[0], parts[1]
        return NameParts(first=first, middle=None, last=last, suffix=suffix)

    # 3+ tokens: first / middle / last
    first = parts[0]
    last = parts[-1]
    middle = " ".join(parts[1:-1]) if len(parts) > 2 else None

    return NameParts(first=first, middle=middle, last=last, suffix=suffix)


# ---------------------------------------------------------------------------
# Soundex / phonetic helpers
# ---------------------------------------------------------------------------

def compute_soundex(name: Optional[str]) -> Optional[str]:
    """
    Compute Soundex code for a name if the `soundex` package is available.

    Returns:
        Soundex code (e.g., 'S530') or None.
    """
    if _soundex is None:
        return None
    norm = to_upper(name)
    if not norm:
        return None
    try:
        return _soundex.soundex(norm)
    except Exception:  # pragma: no cover - overly defensive
        return None


# ---------------------------------------------------------------------------
# Backend helpers: pandas/cuDF
# ---------------------------------------------------------------------------

def _is_cudf_df(df: Any) -> bool:
    return HAS_GPU and isinstance(df, CUDF_DF)


def _to_pandas(df: DataFrameLike) -> pd.DataFrame:
    if _is_cudf_df(df):
        return df.to_pandas()  # type: ignore[no-any-return]
    if isinstance(df, pd.DataFrame):
        return df
    # Last resort
    return pd.DataFrame(df)


def _from_pandas(pdf: pd.DataFrame, like: DataFrameLike) -> DataFrameLike:
    if _is_cudf_df(like):
        return cudf.from_pandas(pdf)  # type: ignore[no-any-return]
    return pdf


# ---------------------------------------------------------------------------
# Main function: clean_name
# ---------------------------------------------------------------------------

def clean_name(
    df: DataFrameLike,
    full_name_col: Optional[str] = None,
    first_name_col: str = "FirstName",
    last_name_col: str = "LastName",
    middle_name_col: str = "MiddleName",
    suffix_col: str = "Suffix",
    add_soundex: bool = True,
    soundex_first_col: str = "soundex_first",
    soundex_last_col: str = "soundex_last",
) -> DataFrameLike:
    """
    Clean and enrich name columns in a DataFrame.

    Behavior:
        - If `full_name_col` is provided, split it into first/middle/last/suffix
          where target columns are missing or empty.
        - Normalize whitespace and upper-case for first/middle/last/suffix.
        - Optionally generate Soundex codes for first/last names.

    Parameters
    ----------
    df:
        Input DataFrame (pandas or cuDF).
    full_name_col:
        Column containing full name (e.g., 'PatientName' or 'Name').
        If None, we only normalize existing first/last/middle/suffix columns.
    first_name_col, last_name_col, middle_name_col, suffix_col:
        Column names to use for respective components.
    add_soundex:
        Whether to create `soundex_first` and `soundex_last` columns.
    soundex_first_col, soundex_last_col:
        Column names for phonetic keys.

    Returns
    -------
    DataFrameLike:
        Updated DataFrame with cleaned/enriched name columns.
    """
    # Work mainly in pandas for name parsing, convert back to cuDF at the end.
    pdf = _to_pandas(df).copy()

    # Ensure columns exist
    for col in [first_name_col, last_name_col, middle_name_col, suffix_col]:
        if col not in pdf.columns:
            pdf[col] = None

    # If we have a full_name column, split it where first/last not already present
    if full_name_col and full_name_col in pdf.columns:
        full_series = pdf[full_name_col].astype("string")

        first_vals: list[Optional[str]] = []
        middle_vals: list[Optional[str]] = []
        last_vals: list[Optional[str]] = []
        suffix_vals: list[Optional[str]] = []

        for val in full_series:
            parts = split_full_name(val)
            first_vals.append(parts.first)
            middle_vals.append(parts.middle)
            last_vals.append(parts.last)
            suffix_vals.append(parts.suffix)

        # Only overwrite missing values in existing component columns
        pdf[first_name_col] = pdf[first_name_col].where(
            pdf[first_name_col].notna() & (pdf[first_name_col].astype(str).str.strip() != ""),
            pd.Series(first_vals, index=pdf.index),
        )

        pdf[middle_name_col] = pdf[middle_name_col].where(
            pdf[middle_name_col].notna() & (pdf[middle_name_col].astype(str).str.strip() != ""),
            pd.Series(middle_vals, index=pdf.index),
        )

        pdf[last_name_col] = pdf[last_name_col].where(
            pdf[last_name_col].notna() & (pdf[last_name_col].astype(str).str.strip() != ""),
            pd.Series(last_vals, index=pdf.index),
        )

        pdf[suffix_col] = pdf[suffix_col].where(
            pdf[suffix_col].notna() & (pdf[suffix_col].astype(str).str.strip() != ""),
            pd.Series(suffix_vals, index=pdf.index),
        )

    # Normalize all name components (upper-case, collapse whitespace)
    pdf[first_name_col] = pdf[first_name_col].map(
        lambda x: to_upper(x) if pd.notna(x) and str(x).strip() else None
    )
    pdf[middle_name_col] = pdf[middle_name_col].map(
        lambda x: to_upper(x) if pd.notna(x) and str(x).strip() else None
    )
    pdf[last_name_col] = pdf[last_name_col].map(
        lambda x: to_upper(x) if pd.notna(x) and str(x).strip() else None
    )
    pdf[suffix_col] = pdf[suffix_col].map(
        lambda x: to_upper(x) if pd.notna(x) and str(x).strip() else None
    )

    # Optional Soundex codes
    if add_soundex:
        if soundex_first_col not in pdf.columns:
            pdf[soundex_first_col] = None
        if soundex_last_col not in pdf.columns:
            pdf[soundex_last_col] = None

        pdf[soundex_first_col] = pdf[first_name_col].map(
            lambda x: compute_soundex(x) if x else None
        )
        pdf[soundex_last_col] = pdf[last_name_col].map(
            lambda x: compute_soundex(x) if x else None
        )

    # Convert back to original backend (pandas or cuDF)
    return _from_pandas(pdf, df)
