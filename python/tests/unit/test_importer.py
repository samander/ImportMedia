"""Unit tests for the import worker."""
from __future__ import annotations

import time
from pathlib import Path

import pytest

from importmedia.core.importer import ImportWorker, Operation
from importmedia.core.scanner import FileEntry


def _entry(src: Path, dst: Path, renamed: bool = False) -> FileEntry:
    return FileEntry(source=src, dest=dst, renamed=renamed, size_bytes=src.stat().st_size)


class TestImportWorkerCopy:
    def test_copy_creates_file(self, tmp_path: Path) -> None:
        src = tmp_path / "src" / "photo.jpg"
        src.parent.mkdir()
        src.write_bytes(b"imgdata")
        dst = tmp_path / "dst" / "photo.jpg"

        done_results: list[tuple[int, int]] = []
        worker = ImportWorker(
            entries=[_entry(src, dst)],
            operation=Operation.COPY,
            on_done=lambda s, e, b: done_results.append((s, e)),
        )
        worker.start()
        worker._thread.join(timeout=5)  # type: ignore[union-attr]

        assert dst.exists()
        assert dst.read_bytes() == b"imgdata"
        assert done_results == [(1, 0)]

    def test_copy_preserves_original(self, tmp_path: Path) -> None:
        src = tmp_path / "src" / "photo.jpg"
        src.parent.mkdir()
        src.write_bytes(b"original")
        dst = tmp_path / "dst" / "photo.jpg"

        worker = ImportWorker(entries=[_entry(src, dst)], operation=Operation.COPY)
        worker.start()
        worker._thread.join(timeout=5)  # type: ignore[union-attr]

        assert src.exists()  # Source still present after copy


class TestImportWorkerMove:
    def test_move_removes_source(self, tmp_path: Path) -> None:
        src = tmp_path / "src" / "photo.jpg"
        src.parent.mkdir()
        src.write_bytes(b"imgdata")
        dst = tmp_path / "dst" / "photo.jpg"
        dst.parent.mkdir(parents=True)

        worker = ImportWorker(entries=[_entry(src, dst)], operation=Operation.MOVE)
        worker.start()
        worker._thread.join(timeout=5)  # type: ignore[union-attr]

        assert dst.exists()
        assert not src.exists()


class TestImportWorkerList:
    def test_list_does_not_touch_files(self, tmp_path: Path) -> None:
        src = tmp_path / "src" / "photo.jpg"
        src.parent.mkdir()
        src.write_bytes(b"data")
        dst = tmp_path / "dst" / "photo.jpg"  # dst folder does NOT exist

        done: list[tuple[int, int]] = []
        worker = ImportWorker(
            entries=[_entry(src, dst)],
            operation=Operation.LIST,
            on_done=lambda s, e, b: done.append((s, e)),
        )
        worker.start()
        worker._thread.join(timeout=5)  # type: ignore[union-attr]

        assert not dst.exists()
        assert done == [(1, 0)]


class TestImportWorkerCancel:
    def test_stop_halts_processing(self, tmp_path: Path) -> None:
        src_dir = tmp_path / "src"
        src_dir.mkdir()
        entries = []
        for i in range(50):
            f = src_dir / f"photo_{i}.jpg"
            f.write_bytes(b"x" * 1024)
            dst = tmp_path / "dst" / f"photo_{i}.jpg"
            entries.append(_entry(f, dst))

        processed: list[int] = []
        worker = ImportWorker(
            entries=entries,
            operation=Operation.COPY,
            on_progress=lambda d, _t: processed.append(d),
        )
        worker.start()
        time.sleep(0.01)
        worker.stop()
        worker._thread.join(timeout=5)  # type: ignore[union-attr]

        assert len(processed) < 50
