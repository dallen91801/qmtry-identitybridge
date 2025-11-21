"""
identitybridge.blocking.blocker

Blocking logic for IdentityBridge.

Goal:
    - Add one or more "blocking key" columns to the cleaned DataFrame
      so that downstream fuzzy matching can work on smaller candidate
      sets instead of doing N^2 comparisons.

For now this is intentionally simple and pandas-based:
    - We normalize key identity fields (LAST_NAME, DOB, ZIP, etc.) into
      a single BLOCK_KEY_1 column.
    - We *return a DataFrame* with that column, not an exotic structure,
      so that fuzzy_scorer can iterate/group however it wants.

Later we can:
    - Add a full cuDF (GPU) implementation for large datasets.
    - Add multiple blocking strategies (phonetic codes, Soundex, etc.).
"""

from __future__ import annotations

from typing import List, Optional

import pandas as pd

try:
    import cudf  # type: ignore
    _GPU_AVAILABLE = True
except Exception:
    cudf = None  # type: ignore
    _GPU_AVAILABLE = False


def _find_first_column(df: pd.DataFrame, candidates: List[str]) -> Optional[str]:
    """
    Return the first column name from `candidates` that exists in `df.columns`,
    or None if none are present.
    """
    for name in candidates:
        if name in df.columns:
            return name
    return None


def _build_block_key_pandas(df: pd.DataFrame) -> pd.DataFrame:
    """
    Build a simple BLOCK_KEY_1 using pieces of last name, birth year, and ZIP.

    This is intentionally conservative and only relies on columns that are
    commonly present in legacy identity feeds. If something is missing, we
    fall back gracefully.
    """
    df = df.copy()

    # Try to detect column names after standardization (upper, underscores)
    ln_col = _find_first_column(
        df,
        ["PAT_NAME_LAST", "LAST_NAME", "LNAME", "SURNAME"],
    )
    dob_col = _find_first_column(
        df,
        ["PAT_DOB", "DOB", "DATE_OF_BIRTH", "BIRTHDATE"],
    )
    zip_col = _find_first_column(
        df,
        ["PAT_ZIP", "ZIP", "ZIP_CODE", "POSTAL_CODE"],
    )

    # Last-name prefix
    if ln_col:
        ln_prefix = (
            df[ln_col]
            .astype("string")
            .str.upper()
            .str.strip()
            .str.slice(0, 3)
            .fillna("UNK")
        )
    else:
        ln_prefix = pd.Series(["UNK"] * len(df), index=df.index)

    # Birth year
    if dob_col:
        try:
            dob_year = pd.to_datetime(df[dob_col], errors="coerce").dt.year
            dob_year = dob_year.fillna(0).astype(int).astype(str)
        except Exception:
            dob_year = pd.Series(["0"] * len(df), index=df.index)
    else:
        dob_year = pd.Series(["0"] * len(df), index=df.index)

    # ZIP prefix
    if zip_col:
        zip_prefix = (
            df[zip_col]
            .astype("string")
            .str.strip()
            .str.slice(0, 3)
            .fillna("000")
        )
    else:
        zip_prefix = pd.Series(["000"] * len(df), index=df.index)

    df["BLOCK_KEY_1"] = ln_prefix + "|" + dob_year + "|" + zip_prefix
    return df


def create_blocks(df: pd.DataFrame, *, use_gpu: bool = True) -> pd.DataFrame:
    """
    Main entrypoint used by the pipeline.

    Parameters
    ----------
    df : pandas.DataFrame
        Cleaned input dataset (after standardize_gpu).
    use_gpu : bool, optional
        Placeholder flag for future cuDF-based implementation. For now,
        we always return a pandas DataFrame.

    Returns
    -------
    pandas.DataFrame
        Same DataFrame with an additional BLOCK_KEY_1 column.
    """
    # For now, we keep it simple and use the pandas path even if GPU is present.
    # Later we can branch to a cudf-based implementation for very large feeds.
    return _build_block_key_pandas(df)


__all__ = ["create_blocks"]
