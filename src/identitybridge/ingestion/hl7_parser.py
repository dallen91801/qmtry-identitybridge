"""
hl7_parser.py
-------------
Low-level HL7 v2 parser for QMTRY IdentityBridge™.

Purpose:
    Extract demographic fields (HL7 PID segment) from one or many messages.
    Used by loader.py and by IdentityBridge bulk conversion pipeline.

Features:
    - Robust PID parsing (PID-3, PID-5, PID-7, PID-8, PID-11, PID-13/14)
    - Handles single message, batched messages, or raw HL7 text
    - Tolerant to real-world HL7 irregularities
    - Returns list[dict] for downstream DataFrame loading

Dependencies:
    - hl7apy (industry-standard HL7 v2 parser)
"""

from __future__ import annotations
from typing import List, Dict, Any
from hl7apy.parser import parse_message
import logging

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Message splitting
# ---------------------------------------------------------------------------

def split_hl7_messages(raw_text: str) -> List[str]:
    """
    Split a text blob into individual HL7 messages.

    Assumes messages start with 'MSH' at beginning of a line.
    Extremely common for ADT/A01/A04/etc feeds.

    Returns:
        List of HL7 message text blocks.
    """
    messages: List[str] = []
    buffer: List[str] = []

    for line in raw_text.splitlines():
        if line.startswith("MSH") and buffer:
            messages.append("\r".join(buffer))
            buffer = [line]
        else:
            buffer.append(line)

    # Last message
    if buffer:
        messages.append("\r".join(buffer))

    # Filter out chunks without PID
    return [msg for msg in messages if "PID" in msg]


# ---------------------------------------------------------------------------
# PID Extraction
# ---------------------------------------------------------------------------

def parse_pid(message_text: str) -> Dict[str, Any]:
    """
    Parse a single HL7 v2 message and extract PID segment fields.

    Returns:
        dict with standardized demographics:
            MRN, LastName, FirstName, MiddleName,
            DOB, Gender,
            Address1, City, State, Zip, Country,
            HomePhone, WorkPhone

    If parsing fails, returns {}.
    """
    try:
        msg = parse_message(message_text, find_groups=False)
        pid = msg.segment("PID")
    except Exception as exc:
        logger.warning(f"Failed HL7 parse: {exc}")
        return {}

    record: Dict[str, Any] = {}

    # PID-3 — Identifier List (MRN)
    try:
        pid3 = pid.pid_3
        if pid3 and len(pid3) > 0:
            cx0 = pid3[0]
            record["MRN"] = str(cx0.cx_1 or "").strip()
    except Exception:
        pass

    # PID-5 — Patient Name
    try:
        pid5 = pid.pid_5
        if pid5 and len(pid5) > 0:
            name = pid5[0]
            record["LastName"] = str(name.xpn_1 or "").strip()
            record["FirstName"] = str(name.xpn_2 or "").strip()
            record["MiddleName"] = str(name.xpn_3 or "").strip()
    except Exception:
        pass

    # PID-7 — DOB (YYYYMMDD or timestamp)
    try:
        record["DOB"] = str(pid.pid_7.ts_1 or "").strip()
    except Exception:
        pass

    # PID-8 — Administrative Sex
    try:
        record["Gender"] = str(pid.pid_8 or "").strip()
    except Exception:
        pass

    # PID-11 — Patient Address
    try:
        addr = pid.pid_11
        if addr and len(addr) > 0:
            a = addr[0]
            record["Address1"] = str(a.xad_1 or "").strip()
            record["City"] = str(a.xad_3 or "").strip()
            record["State"] = str(a.xad_4 or "").strip()
            record["Zip"] = str(a.xad_5 or "").strip()
            record["Country"] = str(a.xad_6 or "").strip()
    except Exception:
        pass

    # PID-13 — Home Phone
    try:
        tel = pid.pid_13
        if tel and len(tel) > 0:
            record["HomePhone"] = str(tel[0].xtn_1 or "").strip()
    except Exception:
        pass

    # PID-14 — Work Phone
    try:
        tel2 = pid.pid_14
        if tel2 and len(tel2) > 0:
            record["WorkPhone"] = str(tel2[0].xtn_1 or "").strip()
    except Exception:
        pass

    return record


# ---------------------------------------------------------------------------
# Main parsing entrypoint
# ---------------------------------------------------------------------------

def parse_hl7_text(raw_text: str) -> List[Dict[str, Any]]:
    """
    Parse raw HL7 text containing one or more messages.

    Returns:
        list of dictionaries (PID demographic rows)
    """
    messages = split_hl7_messages(raw_text)
    results: List[Dict[str, Any]] = []

    for msg in messages:
        pid = parse_pid(msg)
        if pid:
            results.append(pid)

    return results


def parse_hl7_file(path: str) -> List[Dict[str, Any]]:
    """
    Parse an HL7 file (A01/A04/ADT/etc) and extract demographics.

    Returns:
        list of PID dicts
    """
    try:
        content = Path(path).read_text(encoding="utf-8", errors="ignore")
    except Exception as exc:
        raise FileNotFoundError(f"Cannot open HL7 file: {path}. Error: {exc}")

    return parse_hl7_text(content)
