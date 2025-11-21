"""
identitybridge.export.epic_flatfile

Export Epic Identity-ready rows to a pipe-delimited flat file.

The pipeline calls:

    from identitybridge.export.epic_flatfile import export_epic_identity_file
    export_epic_identity_file(epic_ready, output_path)

For now we assume:
    - `epic_ready` already has columns in the correct order and names
      expected by the Epic identity loader.
    - We just handle filesystem, NaN cleanup, and pipe-separated export.
"""

from __future__ import annotations

from pathlib import Path
from typing import Union

import pandas as pd


def export_epic_identity_file(df: pd.DataFrame, output_path: Union[str, Path]) -> str:
    """
    Write the given DataFrame to a pipe-delimited text file.

    Parameters
    ----------
    df : pandas.DataFrame
        Epic-ready identity rows (one per patient).
    output_path : str or pathlib.Path
        Target file path.

    Returns
    -------
    str
        String path to the written file.
    """
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)

    # Replace NaN with empty strings and ensure everything is string-typed
    out_df = df.fillna("").astype(str)

    out_df.to_csv(
        path,
        sep="|",
        index=False,
        lineterminator="\n",
    )

    return str(path)


__all__ = ["export_epic_identity_file"]
