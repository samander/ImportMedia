"""Unit tests for the file scanner."""
from __future__ import annotations

from pathlib import Path

import pytest

from importmedia.core.scanner import scan, FileEntry


def _make_file(directory: Path, name: str, content: bytes = b"x") -> Path:
    p = directory / name
    p.write_bytes(content)
    return p


class TestScan:
    def test_finds_images(self, tmp_path: Path) -> None:
        src = tmp_path / "src"
        src.mkdir()
        _make_file(src, "photo.jpg")
        entries = scan(src, tmp_path / "dst", "Photos", "Videos", allow_rename=False)
        assert len(entries) == 1
        assert entries[0].source.name == "photo.jpg"

    def test_finds_videos(self, tmp_path: Path) -> None:
        src = tmp_path / "src"
        src.mkdir()
        _make_file(src, "clip.mp4")
        entries = scan(src, tmp_path / "dst", "Photos", "Videos", allow_rename=False)
        assert len(entries) == 1

    def test_skips_unknown_extensions(self, tmp_path: Path) -> None:
        src = tmp_path / "src"
        src.mkdir()
        _make_file(src, "document.pdf")
        _make_file(src, "readme.txt")
        entries = scan(src, tmp_path / "dst", "Photos", "Videos", allow_rename=False)
        assert entries == []

    def test_recurses_into_subdirs(self, tmp_path: Path) -> None:
        src = tmp_path / "src"
        (src / "subdir").mkdir(parents=True)
        _make_file(src / "subdir", "nested.jpg")
        entries = scan(src, tmp_path / "dst", "Photos", "Videos", allow_rename=False)
        assert len(entries) == 1

    def test_collision_skipped_when_rename_not_allowed(self, tmp_path: Path) -> None:
        src = tmp_path / "src"
        src.mkdir()
        img = _make_file(src, "photo.jpg")

        # Pre-create the destination file to force collision
        import datetime
        mtime = img.stat().st_mtime
        dt = datetime.datetime.fromtimestamp(mtime)
        dest_dir = tmp_path / "dst" / "Photos" / dt.strftime("%Y") / dt.strftime("%m")
        dest_dir.mkdir(parents=True)
        (dest_dir / "photo.jpg").write_bytes(b"existing")

        entries = scan(src, tmp_path / "dst", "Photos", "Videos", allow_rename=False)
        assert entries == []

    def test_collision_renamed_when_allowed(self, tmp_path: Path) -> None:
        src = tmp_path / "src"
        src.mkdir()
        img = _make_file(src, "photo.jpg")

        import datetime
        mtime = img.stat().st_mtime
        dt = datetime.datetime.fromtimestamp(mtime)
        dest_dir = tmp_path / "dst" / "Photos" / dt.strftime("%Y") / dt.strftime("%m")
        dest_dir.mkdir(parents=True)
        (dest_dir / "photo.jpg").write_bytes(b"existing")

        entries = scan(src, tmp_path / "dst", "Photos", "Videos", allow_rename=True)
        assert len(entries) == 1
        assert entries[0].renamed is True
        assert entries[0].dest.name == "photo-0.jpg"

    def test_dest_path_contains_year_month(self, tmp_path: Path) -> None:
        src = tmp_path / "src"
        src.mkdir()
        _make_file(src, "photo.jpg")
        entries = scan(src, tmp_path / "dst", "Photos", "Videos", allow_rename=False)
        parts = entries[0].dest.parts
        # path: dest_root / type_subdir / YEAR / MONTH / filename
        assert parts[-4] == "Photos"         # type_subdir
        assert len(parts[-3]) == 4           # Year is 4 digits
        assert len(parts[-2]) == 2           # Month is zero-padded 2 digits
        assert parts[-1] == "photo.jpg"


class TestFileEntry:
    def test_display_size_bytes(self, tmp_path: Path) -> None:
        f = tmp_path / "f.jpg"
        f.write_bytes(b"x" * 500)
        entry = FileEntry(source=f, dest=f, renamed=False, size_bytes=500)
        assert entry.display_size == "1 KB"

    def test_display_size_mb(self, tmp_path: Path) -> None:
        f = tmp_path / "f.jpg"
        f.write_bytes(b"")
        entry = FileEntry(source=f, dest=f, renamed=False, size_bytes=5_000_000)
        assert "MB" in entry.display_size

    def test_media_type_image(self, tmp_path: Path) -> None:
        f = tmp_path / "f.jpg"
        f.write_bytes(b"")
        entry = FileEntry(source=f, dest=f, renamed=False, size_bytes=0)
        assert entry.media_type == "image"

    def test_media_type_video(self, tmp_path: Path) -> None:
        f = tmp_path / "f.mp4"
        f.write_bytes(b"")
        entry = FileEntry(source=f, dest=f, renamed=False, size_bytes=0)
        assert entry.media_type == "video"
