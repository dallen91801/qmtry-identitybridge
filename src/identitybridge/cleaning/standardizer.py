"""
identitybridge.cleaning.standardizer

GPU-aware standardization / cleaning for identity data.

For now this is intentionally conservative:
  - Works entirely in pandas by default
  - Optionally uses cuDF if available (future optimization)
  - Normalizes column names
  - Trims string fields
  - Attempts basic normalization for DOB and gender if present

The pipeline calls:

    from identitybridge.cleaning.standardizer import standardize_gpu
    df_clean = standardize_gpu(df_raw)

so we expose a single entrypoint: standardize_gpu(df).
"""

from __future__ import annotations

from typing import Any

import pandas as pd

try:
    import cudf  # type: ignore
    _GPU_AVAILABLE = True
except Exception:
    cudf = None  # type: ignore
    _GPU_AVAILABLE = False


def _normalize_columns(df: pd.DataFrame) -> pd.DataFrame:
    """
    Normalize column names: strip, collapse spaces, upper-case.

    Example:
        " Patient Name " -> "PATIENT_NAME"
        "mrn" -> "MRN"
    """
    df = df.copy()
    df.columns = (
        df.columns
        .map(lambda c: str(c).strip())
        .map(lambda c: " ".join(c.split()))
        .map(lambda c: c.upper().replace(" ", "_"))
    )
    return df


def _trim_strings(df: pd.DataFrame) -> pd.DataFrame:
    """
    Trim leading/trailing whitespace from all object/string columns.
    """
    df = df.copy()
    for col in df.columns:
        if pd.api.types.is_object_dtype(df[col]) or pd.api.types.is_string_dtype(df[col]):
            df[col] = df[col].astype("string").str.strip()
    return df


def _normalize_dob_and_gender(df: pd.DataFrame) -> pd.DataFrame:
    """
    Best-effort normalization for DOB and gender columns, if present.
    We do not throw if parsing fails; we just leave columns unchanged.
    """
    df = df.copy()

    # DOB / BIRTHDATE
    dob_candidates = ["DOB", "DATE_OF_BIRTH", "BIRTHDATE", "BIRTH_DATE", "PAT_DOB"]
    dob_col = next((c for c in dob_candidates if c in df.columns), None)
    if dob_col:
        try:
            df[dob_col] = pd.to_datetime(df[dob_col], errors="coerce").dt.date
        except Exception:
            # If parsing fails, don't kill the pipeline
            pass

    # GENDER / SEX
    sex_candidates = ["SEX", "GENDER", "PAT_SEX"]
    sex_col = next((c for c in sex_candidates if c in df.columns), None)
    if sex_col:
        try:
            normalized = (
                df[sex_col]
                .astype("string")
                .str.strip()
                .str.upper()
                .map(
                    {
                        "M": "M",
                        "MALE": "M",
                        "F": "F",
                        "FEMALE": "F",
                        "OTHER": "O",
                        "O": "O",
                    }
                )
            )
            df[sex_col] = normalized
        except Exception:
            pass

    return df


def _standardize_pandas(df: pd.DataFrame) -> pd.DataFrame:
    """
    Pure pandas cleaning path (safe everywhere, including ARM).
    """
    df = _normalize_columns(df)
    df = _trim_strings(df)
    df = _normalize_dob_and_gender(df)
    return df


def standardize_gpu(df: pd.DataFrame, *, use_gpu: bool = True) -> pd.DataFrame:
    """
    Main entrypoint used by the pipeline.

    Parameters
    ----------
    df : pandas.DataFrame
        Raw input dataset.
    use_gpu : bool, optional
        If True and cuDF is available, a GPU-accelerated path may be used
        in future revisions. For now, we always return a pandas DataFrame.

    Returns
    -------
    pandas.DataFrame
        Cleaned DataFrame ready for blocking & matching.
    """
    # For now, even if GPU is available, we keep it simple and use pandas.
    # Later, we can add a cuDF path that mirrors _standardize_pandas.
    return _standardize_pandas(df)


__all__ = ["standardize_gpu"]
