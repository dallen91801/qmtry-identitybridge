"""
identitybridge.ingestion

Entry points for loading legacy source files into DataFrames.

We currently expose:
    - load_file() via loader.py

HL7/FHIR ingestion will be wired in later and should *not* block
core pipeline imports.
"""

from __future__ import annotations

from .loader import load_file

__all__ = ["load_file"]
