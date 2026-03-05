"""Entry point for `python -m importmedia` and the installed console script."""
from __future__ import annotations

import sys


def main() -> None:
    from importmedia.app import run  # noqa: PLC0415
    sys.exit(run())


if __name__ == "__main__":  # pragma: no cover
    main()
