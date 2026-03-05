"""Bootstrap the application — pure tkinter, no CTk initialisation."""
from __future__ import annotations

from importmedia.ui.main_window import MainWindow
from importmedia.utils.logging_utils import setup_logging


def run() -> int:
    setup_logging()
    app = MainWindow()
    app.mainloop()
    return 0
