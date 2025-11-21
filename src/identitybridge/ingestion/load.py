"""
loader.py
---------
Ingestion layer for QMTRY IdentityBridge™.

Responsibilities:
- Auto-detect input file type (CSV, TSV, XLSX, JSON, HL7).
- Handle healthcare-specific formats:
  * HL7 v2 messages (PID segments)
  * FHIR JSON (Patient resources, Bundles)
- Load data into a DataFrame-like object:
  * Prefer cuDF (GPU) when available.
  * Fall back to pandas if cuDF unavailable.

Public API:
    load_file(path: str, file_type: str | None = None) -> DataFrame

Where DataFrame is either:
    - cudf.DataFrame (GPU) when possible
    - pandas.DataFrame (CPU) fallback
"""

from __future__ import annotations

import json
import logging
import mimetypes
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd

try:
    import cudf  # type: ignore

    HAS_GPU = True
except ImportError:  # pragma: no cover - environment without RAPIDS
    cudf = None  # type: ignore
    HAS_GPU = False

from hl7apy.parser import parse_message

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Internal helpers: choose backend
# ---------------------------------------------------------------------------


def _to_gpu(df: pd.DataFrame):
    """Convert a pandas DataFrame to cuDF if GPU is available."""
    if not HAS_GPU:
        return df
    try:
        return cudf.from_pandas(df)  # type: ignore[arg-type]
    except Exception as exc:  # pragma: no cover - defensive
        logger.warning("Failed to convert DataFrame to cuDF, falling back to pandas: %s", exc)
        return df


# ---------------------------------------------------------------------------
# File type detection
# ---------------------------------------------------------------------------


def _detect_file_type(path: Path) -> str:
    """
    Detect file type from extension / mime-type.

    Returns one of:
        "csv", "tsv", "xlsx", "json", "hl7", "unknown"
    """
    suffix = path.suffix.lower()

    # Honor obvious extensions first
    if suffix in {".csv"}:
        return "csv"
    if suffix in {".tsv", ".txt"}:
        # Might be TSV, HL7, or just delimited text
        # We’ll treat ".txt" as "unknown" and sniff later.
        return "tsv" if suffix == ".tsv" else "unknown"
    if suffix in {".xls", ".xlsx"}:
        return "xlsx"
    if suffix in {".json"}:
        return "json"
    if suffix in {".hl7"}:
        return "hl7"

    # Fallback to MIME guess
    mime, _ = mimetypes.guess_type(str(path))
    if mime == "text/csv":
        return "csv"
    if mime == "application/json":
        return "json"

    return "unknown"


# ---------------------------------------------------------------------------
# CSV / TSV / XLSX loaders
# ---------------------------------------------------------------------------


def _load_csv_like(path: Path, sep: Optional[str] = None) -> Any:
    """
    Load CSV/TSV or delimited text into a DataFrame.

    :param path: Path to the file
    :param sep: Separator; if None, pandas will try to infer.
    """
    logger.info("Loading CSV-like file: %s", path)
    df = pd.read_csv(path, sep=sep)
    return _to_gpu(df)


def _load_xlsx(path: Path) -> Any:
    """Load Excel file into a DataFrame."""
    logger.info("Loading Excel file: %s", path)
    df = pd.read_excel(path)
    return _to_gpu(df)


# ---------------------------------------------------------------------------
# JSON / FHIR loaders
# ---------------------------------------------------------------------------


def _load_json(path: Path) -> Any:
    """
    Load JSON file.

    Supports:
    - Simple list[dict] → DataFrame
    - Dict with `resourceType: "Bundle"` → flattens Patient resources
    - Dict with `resourceType: "Patient"` → single-row DataFrame
    """
    logger.info("Loading JSON file: %s", path)
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)

    # Case 1: Already a list of records
    if isinstance(data, list):
        df = pd.json_normalize(data)
        return _to_gpu(df)

    # Case 2: FHIR Bundle
    if isinstance(data, dict) and data.get("resourceType") == "Bundle":
        entries = data.get("entry", [])
        resources: List[Dict[str, Any]] = []
        for entry in entries:
            resource = entry.get("resource", {})
            if resource.get("resourceType") == "Patient":
                resources.append(_flatten_fhir_patient(resource))
        df = pd.json_normalize(resources)
        return _to_gpu(df)

    # Case 3: Single FHIR Patient resource
    if isinstance(data, dict) and data.get("resourceType") == "Patient":
        flat = _flatten_fhir_patient(data)
        df = pd.json_normalize([flat])
        return _to_gpu(df)

    # Fallback: single dict → one-row DataFrame
    if isinstance(data, dict):
        df = pd.json_normalize([data])
        return _to_gpu(df)

    raise ValueError(f"Unsupported JSON structure in file: {path}")


def _flatten_fhir_patient(resource: Dict[str, Any]) -> Dict[str, Any]:
    """
    Flatten key FHIR Patient fields into a simple dict.

    This is intentionally conservative and opinionated for demographic conversion:
    - name
    - birthDate
    - gender
    - telecom
    - address
    - identifiers (MRN, external IDs)
    """
    flat: Dict[str, Any] = {
        "id": resource.get("id"),
        "resourceType": resource.get("resourceType"),
        "birthDate": resource.get("birthDate"),
        "gender": resource.get("gender"),
    }

    # Name (take first human name entry)
    names = resource.get("name") or []
    if names:
        name0 = names[0]
        flat["LastName"] = (name0.get("family") or "").upper()
        given = name0.get("given") or []
        if given:
            flat["FirstName"] = str(given[0]).upper()
        if len(given) > 1:
            flat["MiddleName"] = str(given[1]).upper()

    # Telecom: pull first of each type
    telecom = resource.get("telecom") or []
    for t in telecom:
        system = (t.get("system") or "").lower()
        value = t.get("value")
        if not value:
            continue
        if system == "phone" and "HomePhone" not in flat:
            flat["HomePhone"] = value
        elif system == "phone" and "MobilePhone" not in flat:
            flat["MobilePhone"] = value
        elif system == "email" and "Email" not in flat:
            flat["Email"] = value

    # Address: take first
    addresses = resource.get("address") or []
    if addresses:
        addr0 = addresses[0]
        line = addr0.get("line") or []
        flat["Address1"] = line[0] if line else None
        if len(line) > 1:
            flat["Address2"] = line[1]
        flat["City"] = addr0.get("city")
        flat["State"] = addr0.get("state")
        flat["Zip"] = addr0.get("postalCode")
        flat["Country"] = addr0.get("country")

    # Identifier: try to pull some MRN-like / external IDs
    identifiers = resource.get("identifier") or []
    for ident in identifiers:
        value = ident.get("value")
        system = (ident.get("system") or "").lower()
        if not value:
            continue

        # Very rough heuristics; can be extended or made configurable:
        if "mrn" in system or "medicalrecord" in system:
            flat.setdefault("MRN", value)
        elif "ssn" in system:
            flat.setdefault("SSN", value)
        elif "member" in system or "subscriber" in system:
            flat.setdefault("SubscriberID", value)
        else:
            # Fallback external id (only if none set yet)
            flat.setdefault("ExternalID", value)

    return flat


# ---------------------------------------------------------------------------
# HL7 v2 loader
# ---------------------------------------------------------------------------


def _load_hl7(path: Path) -> Any:
    """
    Load HL7 v2 messages from a file and extract PID-like fields
    into a DataFrame.

    Assumes one or more HL7 messages separated in the file.
    """
    logger.info("Loading HL7 file: %s", path)
    text = path.read_text(encoding="utf-8", errors="ignore")

    # Very simple split: in real life we might use MLLP framing or segment-based splitting.
    # For now, split on known-separators like line breaks + "MSH".
    raw_messages = _split_hl7_messages(text)
    records: List[Dict[str, Any]] = []

    for raw in raw_messages:
        try:
            msg = parse_message(raw, find_groups=False)
            pid = msg.segment("PID")
        except Exception as exc:
            logger.warning("Skipping invalid HL7 message: %s", exc)
            continue

        record: Dict[str, Any] = {}
        # PID-3: Patient Identifier List → MRN / external
        pid3 = pid.pid_3 if hasattr(pid, "pid_3") else None
        if pid3:
            try:
                # This can be repeating; we take the first one for now.
                cx0 = pid3[0]
                record["MRN"] = str(cx0.cx_1 or "").strip()
            except Exception:  # pragma: no cover - defensive
                pass

        # PID-5: Patient Name
        pid5 = pid.pid_5 if hasattr(pid, "pid_5") else None
        if pid5:
            try:
                xpn0 = pid5[0]
                record["LastName"] = str(xpn0.xpn_1 or "").strip()
                record["FirstName"] = str(xpn0.xpn_2 or "").strip()
                record["MiddleName"] = str(xpn0.xpn_3 or "").strip()
            except Exception:
                pass

        # PID-7: DOB
        try:
            record["DOB"] = str(pid.pid_7.ts_1 or "").strip()
        except Exception:
            pass

        # PID-8: Sex
        try:
            record["Gender"] = str(pid.pid_8 or "").strip()
        except Exception:
            pass

        # PID-11: Address
        try:
            xad = pid.pid_11[0]
            record["Address1"] = str(xad.xad_1 or "").strip()
            record["City"] = str(xad.xad_3 or "").strip()
            record["State"] = str(xad.xad_4 or "").strip()
            record["Zip"] = str(xad.xad_5 or "").strip()
            record["Country"] = str(xad.xad_6 or "").strip()
        except Exception:
            pass

        # PID-13: Phone
        try:
            record["HomePhone"] = str(pid.pid_13[0].xtn_1 or "").strip()
        except Exception:
            pass

        # PID-14: Business Phone
        try:
            record["WorkPhone"] = str(pid.pid_14[0].xtn_1 or "").strip()
        except Exception:
            pass

        records.append(record)

    if not records:
        raise ValueError(f"No valid HL7 messages found in file: {path}")

    df = pd.DataFrame.from_records(records)
    return _to_gpu(df)


def _split_hl7_messages(text: str) -> List[str]:
    """
    Naive HL7 message splitter.

    Assumes messages start with 'MSH' at the beginning of a line.
    """
    chunks: List[str] = []
    current: List[str] = []

    for line in text.splitlines():
        if line.startswith("MSH") and current:
            chunks.append("\r".join(current))
            current = [line]
        else:
            current.append(line)

    if current:
        chunks.append("\r".join(current))

    return [c for c in chunks if "PID" in c]


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def load_file(path: str | Path, file_type: Optional[str] = None) -> Any:
    """
    Load a legacy file into a GPU-friendly DataFrame.

    Parameters
    ----------
    path:
        Path to input file (CSV, TSV, XLSX, JSON, HL7, etc.).
    file_type:
        Optional override. One of: "csv", "tsv", "xlsx", "json", "hl7".
        If None, will be auto-detected based on extension and content.

    Returns
    -------
    DataFrame:
        cuDF DataFrame when GPU is available, otherwise pandas DataFrame.
    """
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Input file not found: {path}")

    # Detect file type if not provided
    detected_type = file_type or _detect_file_type(path)
    logger.info("Loading file %s as type '%s'", path, detected_type)

    if detected_type == "csv":
        return _load_csv_like(path, sep=",")
    if detected_type == "tsv":
        # Could be true TSV or some delimited text; default to tab.
        return _load_csv_like(path, sep="\t")
    if detected_type == "xlsx":
        return _load_xlsx(path)
    if detected_type == "json":
        return _load_json(path)
    if detected_type == "hl7":
        return _load_hl7(path)

    # If "unknown", try heuristics:
    # 1) Try CSV with default sep
    # 2) If fails, try JSON
    # 3) If still fails, assume HL7
    try:
        return _load_csv_like(path, sep=None)
    except Exception:
        logger.info("File is not standard CSV; trying JSON fallback...")
        try:
            return _load_json(path)
        except Exception:
            logger.info("JSON also failed; attempting HL7 parse...")
            return _load_hl7(path)
