"""Configure Loguru for the application."""
from __future__ import annotations

import sys
from pathlib import Path

from loguru import logger
from platformdirs import user_log_dir


def setup_logging(level: str = "INFO") -> None:
    logger.remove()  # Remove default stderr sink

    # Console — only if stderr exists (not available in PyInstaller --windowed exe)
    if sys.stderr is not None:
        logger.add(sys.stderr, level=level, format="{time:HH:mm:ss} | {level:<7} | {message}")

    # Rotating file log in the user's log directory
    log_dir = Path(user_log_dir("ImportMedia", "samander"))
    log_dir.mkdir(parents=True, exist_ok=True)
    logger.add(
        log_dir / "importmedia.log",
        level="DEBUG",
        rotation="5 MB",
        retention=3,
        format="{time:YYYY-MM-DD HH:mm:ss} | {level:<7} | {name}:{line} | {message}",
    )

    logger.debug("Logging initialised → {}", log_dir / "importmedia.log")
