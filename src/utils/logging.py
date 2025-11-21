"""
identitybridge.utils.logging

Centralized logging helpers + timing context manager.
"""

from __future__ import annotations

import logging
import time
from contextlib import contextmanager
from typing import Iterator


def configure_logging(level: int = logging.INFO) -> None:
    """
    Configure root logging for IdentityBridge.

    Call this once at process start (e.g., in pipeline.main).
    """
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
    )


def get_logger(name: str) -> logging.Logger:
    """
    Thin wrapper around logging.getLogger.
    """
    return logging.getLogger(name)


@contextmanager
def log_timed(logger: logging.Logger, label: str) -> Iterator[None]:
    """
    Context manager to log elapsed time for a block.

    Example
    -------
    with log_timed(log, "Standardizing & cleaning"):
        df_clean = standardize_gpu(df_raw)
    """
    start = time.perf_counter()
    logger.info("%s — start", label)
    try:
        yield
    finally:
        elapsed = time.perf_counter() - start
        logger.info("%s — done in %.3fs", label, elapsed)
