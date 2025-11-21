"""
identitybridge.ingestion.loader

Thin wrapper around load_file so that imports like:

    from identitybridge.ingestion.loader import load_file

work as expected.

The actual implementation lives in load.py, which handles CSV/XLSX/JSON
(and later HL7/FHIR via dedicated parsers).
"""

from __future__ import annotations

from .load import load_file

__all__ = ["load_file"]
