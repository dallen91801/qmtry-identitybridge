"""
eid_generator.py
----------------
Epic Enterprise ID generator for QMTRY IdentityBridge™.

Goals:
    - Provide a configurable, deterministic Enterprise ID (EID) generator
      that can be used across the pipeline when creating identity clusters.

Features:
    - Configurable prefix (e.g., "EID", "UCLA", "QMTID")
    - Configurable numeric padding length (e.g., 7 → EID0000001)
    - Optional facility or source code segment (e.g., EID-UCLA-0000123)
    - Ability to initialize from existing IDs and continue from the max

Typical usage:

    from identitybridge.resolution.eid_generator import (
        EIDGenerator, build_eid_generator_from_config
    )
    from identitybridge.config import get_config

    conf = get_config()
    eid_gen = build_eid_generator_from_config(conf.thresholds.model_dump())

    new_eid = eid_gen.next_id()

    # Or recover from existing IDs:
    eid_gen.reseed_from_existing(["EID0000001", "EID0000002"])

"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Iterable, List, Optional


@dataclass
class EIDGenerator:
    """
    Simple, configurable Enterprise ID generator.

    Pattern:
        [prefix][separator_if_facility][facility_code][separator][counter_padded]

    Examples:
        prefix="EID", pad_length=7
            → EID0000001, EID0000002, ...

        prefix="EID", facility_code="UCLA", separator="-", pad_length=6
            → EID-UCLA-000001, EID-UCLA-000002, ...
    """

    prefix: str = "EID"
    pad_length: int = 7
    facility_code: Optional[str] = None
    separator: str = "-"
    start: int = 1

    _counter: int = field(init=False, repr=False)

    def __post_init__(self) -> None:
        if self.pad_length <= 0:
            raise ValueError("pad_length must be a positive integer")
        if not self.prefix:
            raise ValueError("prefix must not be empty")
        self._counter = int(self.start)

    # ------------------------------------------------------------------ #
    # Public API
    # ------------------------------------------------------------------ #

    def next_id(self) -> str:
        """
        Generate the next Enterprise ID as a string.
        """
        eid = self._format_id(self._counter)
        self._counter += 1
        return eid

    def reseed(self, new_start: int) -> None:
        """
        Explicitly set the next numeric counter value.
        """
        if new_start < 0:
            raise ValueError("new_start must be non-negative")
        self._counter = int(new_start)

    def reseed_from_existing(self, existing_ids: Iterable[str]) -> None:
        """
        Inspect an iterable of existing IDs and reseed the internal counter
        so that the next generated ID is greater than any existing one.

        Ignores IDs that do not match this generator's prefix/facility pattern.
        """
        max_val = 0
        pattern = self._build_parse_regex()

        for eid in existing_ids:
            if not isinstance(eid, str):
                continue
            m = pattern.match(eid.strip())
            if not m:
                continue
            try:
                num = int(m.group("num"))
            except Exception:
                continue
            if num > max_val:
                max_val = num

        # Next ID will be max_val + 1 (or start if nothing matched)
        if max_val > 0:
            self._counter = max_val + 1

    # ------------------------------------------------------------------ #
    # Internals
    # ------------------------------------------------------------------ #

    def _format_id(self, counter: int) -> str:
        """
        Format ID according to configured prefix/facility/pad_length.
        """
        num_str = str(counter).rjust(self.pad_length, "0")

        if self.facility_code:
            # EID-UCLA-000001
            return f"{self.prefix}{self.separator}{self.facility_code}{self.separator}{num_str}"

        # EID0000001
        return f"{self.prefix}{num_str}"

    def _build_parse_regex(self) -> re.Pattern:
        """
        Build a regex to pull the numeric portion back out of IDs we generated.
        This is used when reseeding from existing IDs.

        Examples:
            prefix="EID", facility_code=None, pad_length=7
                pattern: ^EID(?P<num>\d{1,})$

            prefix="EID", facility_code="UCLA", separator="-"
                pattern: ^EID-UCLA-(?P<num>\d{1,})$
        """
        prefix_escaped = re.escape(self.prefix)
        if self.facility_code:
            facility_escaped = re.escape(self.facility_code)
            sep_escaped = re.escape(self.separator)
            pattern = rf"^{prefix_escaped}{sep_escaped}{facility_escaped}{sep_escaped}(?P<num>\d+)$"
        else:
            pattern = rf"^{prefix_escaped}(?P<num>\d+)$"

        return re.compile(pattern)


# ---------------------------------------------------------------------- #
# Config-aware builder
# ---------------------------------------------------------------------- #

def build_eid_generator_from_config(thresholds_cfg: Optional[dict[str, Any]] = None) -> EIDGenerator:
    """
    Construct an EIDGenerator from a thresholds/config dict if present.

    Expected optional structure inside thresholds.yaml:

        eid:
          prefix: "EID"
          pad_length: 7
          facility_code: "UCLA"
          separator: "-"
          start: 1

    Any missing fields fall back to EIDGenerator defaults.
    """
    if thresholds_cfg is None:
        return EIDGenerator()

    eid_cfg = thresholds_cfg.get("eid", {}) or {}

    prefix = eid_cfg.get("prefix", "EID")
    pad_length = int(eid_cfg.get("pad_length", 7))
    facility_code = eid_cfg.get("facility_code")
    separator = eid_cfg.get("separator", "-")
    start = int(eid_cfg.get("start", 1))

    return EIDGenerator(
        prefix=prefix,
        pad_length=pad_length,
        facility_code=facility_code,
        separator=separator,
        start=start,
    )
