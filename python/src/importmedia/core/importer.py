"""Threaded import engine."""
from __future__ import annotations

import shutil
import threading
from enum import Enum, auto
from pathlib import Path
from typing import Callable

import logging
logger = logging.getLogger(__name__)

from importmedia.core.scanner import FileEntry


def _mtp_copy(mtp_path: str, dest: Path) -> None:
    """Copy a file from an MTP shell namespace path via PowerShell Shell.CopyHere."""
    import subprocess
    bs = chr(92)
    if bs in mtp_path:
        parts = mtp_path.rsplit(bs, 1)
        ns_folder = parts[0]
        src_name = parts[1]
    else:
        ns_folder = mtp_path
        src_name = mtp_path.split("/")[-1]
    dest_dir = str(dest.parent)
    dest_str = str(dest)
    orig_dest_str = str(dest.parent / src_name)
    ps = [
        "$sh = New-Object -ComObject Shell.Application",
        "$src = $sh.NameSpace('" + ns_folder.replace("'", "") + "')",
        "$item = $src.ParseName('" + src_name.replace("'", "") + "')",
        "$dst = $sh.NameSpace('" + dest_dir.replace("'", "") + "')",
        "$dst.CopyHere($item, 1044)",
        "$end = (Get-Date).AddSeconds(60)",
        "while ((Get-Date) -lt $end) {",
        "  if ((Test-Path -LP '" + dest_str.replace("'","") + "') -or (Test-Path -LP '" + orig_dest_str.replace("'","") + "')) { break }",
        "  Start-Sleep -Milliseconds 500",
        "}",
    ]
    subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-WindowStyle", "Hidden",
         "-Command", "\n".join(ps)],
        capture_output=True, text=True, timeout=120,
    )
    copied = dest.parent / src_name
    if copied.exists() and copied != dest:
        copied.rename(dest)
    if not dest.exists():
        raise OSError(f"MTP copy failed: {src_name!r} not found at destination")


class Operation(Enum):
    COPY = auto()
    MOVE = auto()
    LIST = auto()


StartCallback    = Callable[[FileEntry], None]
ProgressCallback = Callable[[int, int, int, int], None]
FileCallback     = Callable[[FileEntry, bool], None]
DoneCallback     = Callable[[int, int, int], None]


class ImportWorker:
    def __init__(self, entries, operation, on_start=None, on_file=None,
                 on_progress=None, on_done=None):
        self._entries     = entries
        self._operation   = operation
        self._on_start    = on_start
        self._on_file     = on_file
        self._on_progress = on_progress
        self._on_done     = on_done
        self._stop_event  = threading.Event()
        self._thread      = None

    def start(self):
        self._thread = threading.Thread(target=self._run, daemon=True, name="ImportWorker")
        self._thread.start()

    def stop(self):
        self._stop_event.set()

    def is_running(self):
        return self._thread is not None and self._thread.is_alive()

    def _run(self):
        success = errors = 0
        bytes_done  = 0
        bytes_total = sum(e.size_bytes for e in self._entries)
        total       = len(self._entries)
        for idx, entry in enumerate(self._entries):
            if self._stop_event.is_set():
                logger.info("Import cancelled after %s files", idx)
                break
            if self._on_start:
                self._on_start(entry)
            ok = self._process(entry)
            if ok:
                success    += 1
                bytes_done += entry.size_bytes
            else:
                errors += 1
            if self._on_file:
                self._on_file(entry, ok)
            if self._on_progress:
                self._on_progress(idx + 1, total, bytes_done, bytes_total)
        if self._on_done:
            self._on_done(success, errors, bytes_done)

    def _process(self, entry):
        try:
            entry.dest.parent.mkdir(parents=True, exist_ok=True)
            if self._operation == Operation.LIST:
                pass
            elif entry.mtp_source:
                _mtp_copy(entry.mtp_source, entry.dest)
                logger.debug("MTP copied %s -> %s", entry.mtp_source, entry.dest)
            elif self._operation == Operation.COPY:
                shutil.copy2(entry.source, entry.dest)
                logger.debug("Copied %s -> %s", entry.source.name, entry.dest)
            elif self._operation == Operation.MOVE:
                shutil.move(str(entry.source), entry.dest)
                logger.debug("Moved %s -> %s", entry.source.name, entry.dest)
            return True
        except Exception as exc:
            logger.error("Failed %s: %s", entry.source, exc)
            return False


def delete_files(entries):
    """Delete source files for unchecked entries in Move+delete mode."""
    for entry in entries:
        try:
            if entry.source.exists():
                entry.source.unlink()
                logger.debug("Deleted unchecked source: %s", entry.source)
        except OSError as exc:
            logger.error("Could not delete %s: %s", entry.source, exc)
