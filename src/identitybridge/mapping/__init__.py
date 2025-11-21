"""
identitybridge.mapping

Helpers for mapping resolved identity records into Epic-ready
identity schemas.

For now we only expose a simple functional interface:

    map_to_epic(df) -> DataFrame
"""

from __future__ import annotations

from .epic_mapper import map_to_epic

__all__ = ["map_to_epic"]
