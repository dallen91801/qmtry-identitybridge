#!/usr/bin/env python
"""
QMTRY IdentityBridge™ — One-command Epic Identity conversion

Usage
-----
    python run.py legacy_patients.csv
    python run.py legacy_patients.xlsx -o epic_identity_load.txt

This is a thin wrapper around identitybridge.pipeline.run_identitybridge()
with a small sys.path shim so you can run it from the repo root
without installing the package.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

# ---------------------------------------------------------------------------
# Make sure "src/" is on sys.path so `identitybridge` imports work
# when running directly from the repo root.
# ---------------------------------------------------------------------------
ROOT = Path(__file__).resolve().parent
SRC_DIR = ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from identitybridge.pipeline import run_identitybridge  # type: ignore  # noqa: E402
from identitybridge.utils.logging import configure_logging, get_logger  # type: ignore  # noqa: E402


log = get_logger("run")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="QMTRY IdentityBridge™ — One-command Epic Identity conversion"
    )
    parser.add_argument(
        "input_path",
        help="Path to legacy input file (CSV, XLSX, JSON, etc.)",
    )
    parser.add_argument(
        "-o",
        "--output",
        dest="output_path",
        help="Path for Epic identity flat file "
             "(default: <input_basename>.epic_identity.txt)",
    )
    parser.add_argument(
        "-q",
        "--quiet",
        action="store_true",
        help="Reduce logging verbosity (INFO instead of DEBUG).",
    )
    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Increase logging verbosity (DEBUG). "
             "If both -q and -v are omitted, defaults to INFO.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)

    # Decide log level
    if args.verbose and not args.quiet:
        level = 10  # logging.DEBUG
    else:
        # quiet or default → INFO
        level = 20  # logging.INFO

    configure_logging(level=level)

    input_path = Path(args.input_path)
    if not input_path.exists():
        log.error("Input file not found: %s", input_path)
        return 1

    log.info("Starting QMTRY IdentityBridge™ run")
    log.info("  • Input : %s", input_path)
    if args.output_path:
        log.info("  • Output: %s", args.output_path)

    artifacts = run_identitybridge(
        input_path=str(input_path),
        output_path=args.output_path,
    )

    # Figure out the actual output file path used
    if args.output_path:
        output_path = Path(args.output_path)
    else:
        output_path = input_path.with_suffix(".epic_identity.txt")

    log.info(
        "Run complete — epic_ready_records=%s auto_merge=%s needs_review=%s elapsed=%0.1fs",
        artifacts.qa_summary.get("epic_ready_records"),
        artifacts.qa_summary.get("auto_merge_count"),
        artifacts.qa_summary.get("needs_review_count"),
        artifacts.elapsed_seconds,
    )

    print("")  # spacer
    print("QMTRY IdentityBridge™ — Conversion complete ✅")
    print(f"  Input file : {input_path}")
    print(f"  Output file: {output_path}")
    print(f"  Epic-ready rows : {artifacts.qa_summary.get('epic_ready_records')}")
    if "auto_merge_count" in artifacts.qa_summary:
        print(f"  Auto-merged     : {artifacts.qa_summary.get('auto_merge_count')}")
    if "needs_review_count" in artifacts.qa_summary:
        print(f"  Needs review    : {artifacts.qa_summary.get('needs_review_count')}")
    print(f"  Elapsed         : {artifacts.elapsed_seconds:0.1f} seconds")
    print("")

    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
