"""
identitybridge.pipeline

Core orchestration for the QMTRY IdentityBridge™ Epic conversion flow.

Stages:
    1) Ingestion        → load_file
    2) Profiling        → profile_dataset
    3) Standardization  → standardize_gpu (GPU with CPU fallback)
    4) Blocking         → create_blocks (cuDF-accelerated when available)
    5) Matching         → deterministic + fuzzy
    6) Resolution       → resolve_duplicates
    7) Mapping          → map_to_epic
    8) Export           → export_epic_identity_file
"""

from __future__ import annotations

import argparse
import logging
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Optional

import pandas as pd

from identitybridge.ingestion.loader import load_file
from identitybridge.profiling.profiler import profile_dataset
from identitybridge.cleaning.standardizer import standardize_gpu
from identitybridge.blocking.blocker import create_blocks
from identitybridge.matching.deterministic import find_deterministic_matches
from identitybridge.matching.fuzzy_scorer import fuzzy_score_blocks
from identitybridge.resolution.resolver import resolve_duplicates
from identitybridge.mapping.epic_mapper import map_to_epic
from identitybridge.export.epic_flatfile import export_epic_identity_file
from identitybridge.utils.logging import configure_logging, get_logger, log_timed

# ---------------------------------------------------------------------------
# Global logging setup for library + CLI use
# ---------------------------------------------------------------------------

# Default configuration (INFO level) at import time so library callers get logs.
configure_logging()
logger = get_logger("pipeline")


# ---------------------------------------------------------------------------
# Data structures
# ---------------------------------------------------------------------------

@dataclass
class PipelineArtifacts:
    """Container for all major artifacts produced by the pipeline."""
    raw_df: pd.DataFrame
    profile_report: Dict[str, Any]
    df_clean: pd.DataFrame
    blocks: Any
    deterministic_matches: Any
    fuzzy_candidates: Any
    resolved: Any
    epic_ready: pd.DataFrame
    qa_summary: Dict[str, Any]
    elapsed_seconds: float


# ---------------------------------------------------------------------------
# Core pipeline class
# ---------------------------------------------------------------------------

class IdentityPipeline:
    """
    Orchestrates the full IdentityBridge workflow from raw legacy file
    to Epic-ready identity output.

    Typical usage
    -------------
    pipeline = IdentityPipeline("input.csv", "output/epic_identity.txt")
    artifacts = pipeline.run()
    """

    def __init__(
        self,
        input_path: str,
        output_path: Optional[str] = None,
        *,
        export: bool = True,
        logger_: Optional[logging.Logger] = None,
    ) -> None:
        self.input_path = Path(input_path)
        if output_path is None:
            # Default: same directory, Epic-style name
            self.output_path = self.input_path.with_suffix(".epic_identity.txt")
        else:
            self.output_path = Path(output_path)

        self.export = export
        # Use injected logger if provided, else the module-level "pipeline" logger
        self.log = logger_ or logger

    # --------------------------- helpers ----------------------------------

    def _log_step(self, step: str) -> None:
        """Log a simple step marker to both logger and console."""
        self.log.info(step)
        print(step)  # keep simple console feedback for CLI runs

    def _build_qa_summary(self, resolved: Any, epic_ready: pd.DataFrame) -> Dict[str, Any]:
        """
        Build a small QA summary without assuming too much about downstream schema.
        If 'auto_merge' / 'needs_review' columns exist, we’ll use them; otherwise
        we just report counts.
        """
        summary: Dict[str, Any] = {}

        try:
            total_resolved = len(resolved)
        except Exception:
            total_resolved = None

        summary["total_resolved_records"] = total_resolved
        summary["epic_ready_records"] = int(len(epic_ready))

        if isinstance(resolved, pd.DataFrame):
            if "auto_merge" in resolved.columns:
                summary["auto_merge_count"] = int(resolved["auto_merge"].sum())
            if "needs_review" in resolved.columns:
                summary["needs_review_count"] = int(resolved["needs_review"].sum())
            if "composite_score" in resolved.columns:
                summary["mean_composite_score"] = float(resolved["composite_score"].mean())

        return summary

    # --------------------------- main run ----------------------------------

    def run(self) -> PipelineArtifacts:
        """
        Run the full pipeline, optionally exporting an Epic identity flat file.

        Returns
        -------
        PipelineArtifacts
            All intermediate DataFrames/objects plus a small QA summary.
        """
        start = time.time()

        # 1) Ingest
        self._log_step("Step 1/8 — Loading legacy file")
        df_raw = load_file(str(self.input_path))
        self._log_step(f"  • Loaded {len(df_raw):,} records from {self.input_path}")

        # 2) Profile
        self._log_step("Step 2/8 — Profiling dataset")
        profile_report = profile_dataset(df_raw)
        self._log_step("  • Profiling complete")

        # 3) Standardize / clean (GPU-accelerated when available)
        self._log_step("Step 3/8 — Standardizing & cleaning (GPU if available)")
        # >>> your requested log_timed integration <<<
        with log_timed(self.log, "Standardizing & cleaning (GPU if available)"):
            df_clean = standardize_gpu(df_raw)
        self._log_step(f"  • Standardized {len(df_clean):,} records")

        # 4) Blocking
        self._log_step("Step 4/8 — Creating blocking keys / candidate sets")
        blocks = create_blocks(df_clean)
        self._log_step("  • Blocking complete")

        # 5) Deterministic matching
        self._log_step("Step 5/8 — Running deterministic match rules")
        deterministic_matches = find_deterministic_matches(df_clean)
        self._log_step("  • Deterministic matching complete")

        # 6) Fuzzy scoring
        self._log_step("Step 6/8 — Scoring fuzzy candidates (RapidFuzz)")
        fuzzy_candidates = fuzzy_score_blocks(blocks)
        self._log_step("  • Fuzzy scoring complete")

        # 7) Resolution
        self._log_step("Step 7/8 — Resolving duplicates / clusters")
        resolved = resolve_duplicates(fuzzy_candidates, deterministic_matches)
        self._log_step("  • Resolution complete")

        # 8) Mapping → Epic identity
        self._log_step("Step 8/8 — Mapping to Epic identity schema")
        epic_ready = map_to_epic(resolved)
        self._log_step(f"  • Epic-ready identity rows: {len(epic_ready):,}")

        # Export (optional)
        if self.export:
            self._log_step(f"Export — Writing Epic identity flat file → {self.output_path}")
            export_epic_identity_file(epic_ready, str(self.output_path))
            self._log_step("  • Export complete")

        elapsed = time.time() - start
        self._log_step(f"QMTRY IdentityBridge™ — Done in {elapsed:0.1f} seconds")

        qa_summary = self._build_qa_summary(resolved, epic_ready)

        return PipelineArtifacts(
            raw_df=df_raw,
            profile_report=profile_report,
            df_clean=df_clean,
            blocks=blocks,
            deterministic_matches=deterministic_matches,
            fuzzy_candidates=fuzzy_candidates,
            resolved=resolved,
            epic_ready=epic_ready,
            qa_summary=qa_summary,
            elapsed_seconds=elapsed,
        )


# ---------------------------------------------------------------------------
# Simple functional wrapper (for other modules / CLI)
# ---------------------------------------------------------------------------

def run_identitybridge(input_path: str, output_path: Optional[str] = None) -> PipelineArtifacts:
    """
    Convenience function to run the full IdentityBridge pipeline.

    Parameters
    ----------
    input_path : str
        Path to the legacy source file (CSV, XLSX, JSON, etc.).
    output_path : str, optional
        Path for the Epic identity flat file. If omitted, a default
        `<input_basename>.epic_identity.txt` will be used.

    Returns
    -------
    PipelineArtifacts
        All artifacts and QA summary from the pipeline run.
    """
    pipeline = IdentityPipeline(input_path=input_path, output_path=output_path, export=True)
    return pipeline.run()


# ---------------------------------------------------------------------------
# CLI entry point
# ---------------------------------------------------------------------------

def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="QMTRY IdentityBridge™ — Epic Identity Conversion Pipeline"
    )
    parser.add_argument("input_path", help="Path to legacy input file (CSV, XLSX, JSON, etc.)")
    parser.add_argument(
        "-o",
        "--output",
        dest="output_path",
        help="Path for Epic identity flat file (default: <input>.epic_identity.txt)",
    )
    parser.add_argument(
        "-q",
        "--quiet",
        action="store_true",
        help="Reduce logging verbosity",
    )

    args = parser.parse_args(argv)

    # Reconfigure logging level for CLI (handlers already exist from configure_logging())
    level = logging.DEBUG if not args.quiet else logging.INFO
    configure_logging(level=level)

    artifacts = run_identitybridge(args.input_path, args.output_path)

    logger.info(
        "Run complete — epic_ready_records=%s auto_merge=%s needs_review=%s elapsed=%0.1fs",
        artifacts.qa_summary.get("epic_ready_records"),
        artifacts.qa_summary.get("auto_merge_count"),
        artifacts.qa_summary.get("needs_review_count"),
        artifacts.elapsed_seconds,
    )

    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main(sys.argv[1:]))
