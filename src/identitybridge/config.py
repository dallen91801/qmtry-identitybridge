"""
identitybridge.config

Centralized YAML-based configuration loader for IdentityBridge.

We expect a project layout like:

    qmtry-identitybridge/
        config/
            thresholds.yaml
            blocking_keys.yaml
            epic_mapping.yaml
        src/
            identitybridge/
                config.py
                ...

This module exposes:

    - load_thresholds_config()
    - load_blocking_config()
    - load_epic_mapping()
    - get_config(section)

`get_config` is a simple convenience wrapper used by other modules
(e.g., deterministic matching rules).
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any, Dict

import yaml


# Project root: .../qmtry_id_bridge
ROOT_DIR = Path(__file__).resolve().parents[2]
CONFIG_DIR = ROOT_DIR / "config"


def _load_yaml(filename: str) -> Dict[str, Any]:
    """
    Load a YAML file from the top-level config/ directory.

    Parameters
    ----------
    filename : str
        Name of the YAML file (e.g., "thresholds.yaml").

    Returns
    -------
    dict
        Parsed YAML contents (empty dict if file missing or empty).
    """
    path = CONFIG_DIR / filename
    if not path.exists():
        # Fail soft: missing config yields an empty dict so the rest of
        # the pipeline can still run with hard-coded defaults.
        return {}

    with path.open("r", encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    if not isinstance(data, dict):
        # We only support mapping-style YAML here.
        return {}
    return data


@lru_cache(maxsize=None)
def load_thresholds_config() -> Dict[str, Any]:
    """
    Load thresholds.yaml — matching/fuzzy score thresholds, etc.
    """
    return _load_yaml("thresholds.yaml")


@lru_cache(maxsize=None)
def load_blocking_config() -> Dict[str, Any]:
    """
    Load blocking_keys.yaml — rules for blocking / candidate generation.
    """
    return _load_yaml("blocking_keys.yaml")


@lru_cache(maxsize=None)
def load_epic_mapping() -> Dict[str, Any]:
    """
    Load epic_mapping.yaml — source→Epic identity field mappings.
    """
    return _load_yaml("epic_mapping.yaml")


@lru_cache(maxsize=None)
def get_config(section: str) -> Dict[str, Any]:
    """
    Generic config accessor used by other modules.

    Examples
    --------
    get_config("thresholds")
    get_config("blocking")
    get_config("epic_mapping")
    """
    key = section.strip().lower()

    if key in {"thresholds", "matching", "scores"}:
        return load_thresholds_config()

    if key in {"blocking", "blocking_keys", "blocks"}:
        return load_blocking_config()

    if key in {"epic", "epic_mapping", "mapping"}:
        return load_epic_mapping()

    # Unknown section: return empty dict instead of exploding
    # so callers can apply their own defaults.
    return {}


__all__ = [
    "load_thresholds_config",
    "load_blocking_config",
    "load_epic_mapping",
    "get_config",
]
