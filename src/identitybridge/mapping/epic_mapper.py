"""
identitybridge.mapping.epic_mapper

Map resolved IdentityBridge records into an Epic Identity flat-file schema.

The pipeline calls:

    from identitybridge.mapping.epic_mapper import map_to_epic
    epic_ready = map_to_epic(resolved)

Design goals (for this first cut):
  - No dependency on TRANSFORM_REGISTRY or other heavy machinery.
  - If config/epic_mapping.yaml is present, use it as a source→target
    column mapping.
  - If config is missing or incomplete, fall back gracefully and just
    return a copy of the input DataFrame.
"""

from __future__ import annotations

from typing import Any, Dict

import pandas as pd

from identitybridge.config import load_epic_mapping


def _normalize_mapping(raw: Dict[str, Any]) -> Dict[str, str]:
    """
    Normalize epic_mapping.yaml contents into a flat dict:

        {source_column: epic_column}

    Supported shapes in YAML:

        # Simple mapping
        LAST_NAME: PAT_NAME_LAST
        FIRST_NAME: PAT_NAME_FIRST

        # Or:
        source_to_epic:
          LAST_NAME: PAT_NAME_LAST
          FIRST_NAME: PAT_NAME_FIRST
    """
    if not raw:
        return {}

    # If there's a top-level `source_to_epic` key, prefer that
    if isinstance(raw.get("source_to_epic"), dict):
        mapping = raw["source_to_epic"]
    else:
        # Otherwise assume the dict itself is a mapping
        mapping = raw

    # Filter to string→string pairs only
    norm: Dict[str, str] = {}
    for k, v in mapping.items():
        if isinstance(k, str) and isinstance(v, str):
            norm[k] = v
    return norm


def map_to_epic(df: pd.DataFrame) -> pd.DataFrame:
    """
    Map a resolved IdentityBridge DataFrame into an Epic Identity schema.

    Parameters
    ----------
    df : pandas.DataFrame
        "Resolved" DataFrame from identitybridge.resolution.resolver.resolve_duplicates.

    Returns
    -------
    pandas.DataFrame
        DataFrame ready for export_epic_identity_file. For now:
          - Columns are renamed according to epic_mapping.yaml if present.
          - We do NOT drop extra columns (they remain as metadata).
    """
    epic_cfg = load_epic_mapping()
    mapping = _normalize_mapping(epic_cfg)

    # Start from a copy so we don't mutate upstream DataFrames
    out = df.copy()

    if mapping:
        # Only rename columns that actually exist
        rename_map = {src: tgt for src, tgt in mapping.items() if src in out.columns}
        if rename_map:
            out = out.rename(columns=rename_map)

        # Ensure all target columns exist, even if empty
        target_cols = set(mapping.values())
        for col in target_cols:
            if col not in out.columns:
                out[col] = ""

    # Future: reorder columns to a canonical Epic order using config
    # For now we just return the DataFrame with any new columns added above.
    return out


__all__ = ["map_to_epic"]
