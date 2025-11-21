"""
identitybridge.utils.gpu_utils

Small helper layer for GPU-aware DataFrame handling.

Goals:
- Detect whether cuDF / GPU are available.
- Provide helpers to convert pandas <-> cuDF safely.
- Give a single "which DF library should I use?" switch.
- Offer optional GPU memory introspection (if numba.cuda is present).

All functions are safe to import even on CPU-only machines:
they silently fall back to pandas.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, Optional, Tuple, Union

import pandas as pd

try:
    import cudf  # type: ignore
except Exception:  # pragma: no cover - handled gracefully
    cudf = None  # type: ignore

try:
    import numba.cuda as ncu  # type: ignore
except Exception:  # pragma: no cover - handled gracefully
    ncu = None  # type: ignore

log = logging.getLogger(__name__)

# Type alias for “either pandas or cuDF DF”
AnyFrame = Union[pd.DataFrame, "cudf.DataFrame"]


# ---------------------------------------------------------------------------
# GPU / cuDF detection
# ---------------------------------------------------------------------------

def is_gpu_available() -> bool:
    """
    Return True if cuDF is importable (and thus GPU acceleration is possible).

    Note: this doesn’t guarantee a healthy device, but is enough for
    “use cuDF if you can, else pandas”.
    """
    return cudf is not None


# convenient aliases (in case other modules use different names)
has_gpu = is_gpu_available
have_gpu = is_gpu_available


def is_cudf_frame(obj: Any) -> bool:
    """True if obj is a cuDF DataFrame."""
    if cudf is None:
        return False
    return isinstance(obj, cudf.DataFrame)


def is_pandas_frame(obj: Any) -> bool:
    """True if obj is a pandas DataFrame."""
    return isinstance(obj, pd.DataFrame)


# ---------------------------------------------------------------------------
# DataFrame conversions
# ---------------------------------------------------------------------------

def to_gpu_df(df: AnyFrame, *, copy: bool = True) -> AnyFrame:
    """
    Convert a pandas DataFrame to cuDF if available.
    If cuDF is not available, returns the input unchanged.

    Parameters
    ----------
    df : pandas.DataFrame or cudf.DataFrame
    copy : bool
        If True and df is already a cuDF DataFrame, returns a deep copy.

    Returns
    -------
    AnyFrame
        cuDF DataFrame if possible, else original DataFrame.
    """
    if not is_gpu_available():
        return df

    if is_cudf_frame(df):
        return df.copy(deep=True) if copy else df

    if is_pandas_frame(df):
        log.debug("Converting pandas DataFrame → cuDF (%d rows)", len(df))
        return cudf.from_pandas(df)  # type: ignore[attr-defined]

    raise TypeError(f"Unsupported type for to_gpu_df: {type(df)}")


def to_cpu_df(df: AnyFrame, *, copy: bool = True) -> pd.DataFrame:
    """
    Convert a cuDF DataFrame back to pandas.
    If df is already pandas, returns it (optionally copied).

    Parameters
    ----------
    df : pandas.DataFrame or cudf.DataFrame
    copy : bool
        If True and df is a pandas DataFrame, returns a copy.

    Returns
    -------
    pandas.DataFrame
    """
    if is_cudf_frame(df):
        log.debug("Converting cuDF DataFrame → pandas (%d rows)", len(df))
        return df.to_pandas()  # type: ignore[union-attr]

    if is_pandas_frame(df):
        return df.copy(deep=True) if copy else df

    raise TypeError(f"Unsupported type for to_cpu_df: {type(df)}")


def get_df_lib():
    """
    Return the active DataFrame library to use in GPU-aware code:

    - cudf module when available
    - pandas module otherwise

    Usage
    -----
    >>> df_lib = get_df_lib()
    >>> df = df_lib.DataFrame(...)
    """
    return cudf if is_gpu_available() else pd


# ---------------------------------------------------------------------------
# GPU memory helpers (optional, best-effort)
# ---------------------------------------------------------------------------

def gpu_memory_info() -> Optional[Dict[str, int]]:
    """
    Return basic GPU memory info (bytes) for the current device, if available.

    Returns
    -------
    dict or None
        {
            "total": <bytes>,
            "free": <bytes>,
            "used": <bytes>
        }
        or None if numba.cuda / device are not available.
    """
    if ncu is None:
        return None

    try:
        if not ncu.is_available():  # type: ignore[union-attr]
            return None

        dev = ncu.get_current_device()  # type: ignore[union-attr]
        mem = dev.get_memory_info()
        used = mem.total - mem.free
        return {
            "total": int(mem.total),
            "free": int(mem.free),
            "used": int(used),
        }
    except Exception as exc:  # pragma: no cover - safety net
        log.debug("gpu_memory_info() failed: %s", exc)
        return None


def log_gpu_memory(prefix: str = "GPU") -> None:
    """
    Log current GPU memory usage at DEBUG level (no-op if unavailable).
    """
    info = gpu_memory_info()
    if info is None:
        log.debug("%s memory: <no GPU / numba.cuda unavailable>", prefix)
        return

    log.debug(
        "%s memory: used=%0.2f GB free=%0.2f GB total=%0.2f GB",
        prefix,
        info["used"] / (1024**3),
        info["free"] / (1024**3),
        info["total"] / (1024**3),
    )
