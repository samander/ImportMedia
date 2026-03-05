"""Unit tests for Settings."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from importmedia.core.settings import Settings


@pytest.fixture
def tmp_settings(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Settings:
    """Return a Settings instance backed by a temp directory."""
    monkeypatch.setattr(
        "importmedia.core.settings.user_config_dir",
        lambda *_: str(tmp_path),
    )
    return Settings()


class TestHistoryQueue:
    def test_push_source_adds_to_front(self, tmp_settings: Settings) -> None:
        tmp_settings.push_source("/a")
        tmp_settings.push_source("/b")
        assert tmp_settings.source_history[0] == "/b"

    def test_push_source_deduplicates(self, tmp_settings: Settings) -> None:
        tmp_settings.push_source("/a")
        tmp_settings.push_source("/b")
        tmp_settings.push_source("/a")
        assert tmp_settings.source_history.count("/a") == 1
        assert tmp_settings.source_history[0] == "/a"

    def test_push_source_max_four(self, tmp_settings: Settings) -> None:
        for i in range(6):
            tmp_settings.push_source(f"/path/{i}")
        assert len(tmp_settings.source_history) == 4

    def test_push_dest_independent_of_source(self, tmp_settings: Settings) -> None:
        tmp_settings.push_source("/src")
        tmp_settings.push_dest("/dst")
        assert tmp_settings.source_history == ["/src"]
        assert tmp_settings.dest_history == ["/dst"]


class TestPersistence:
    def test_save_and_load_roundtrip(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(
            "importmedia.core.settings.user_config_dir",
            lambda *_: str(tmp_path),
        )
        s = Settings()
        s.photos_subdir = "MyPhotos"
        s.videos_subdir = "MyVideos"
        s.process_renamed_files = True
        s.push_source("/media/card")
        s.save()

        s2 = Settings.load()
        assert s2.photos_subdir == "MyPhotos"
        assert s2.videos_subdir == "MyVideos"
        assert s2.process_renamed_files is True
        assert s2.source_history == ["/media/card"]

    def test_load_returns_defaults_on_missing_file(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        empty = tmp_path / "empty"
        empty.mkdir()
        monkeypatch.setattr(
            "importmedia.core.settings.user_config_dir",
            lambda *_: str(empty),
        )
        s = Settings.load()
        assert s.photos_subdir == "Photos"
        assert s.videos_subdir == "Home_Videos"

    def test_load_ignores_unknown_keys(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(
            "importmedia.core.settings.user_config_dir",
            lambda *_: str(tmp_path),
        )
        cfg = tmp_path / "settings.json"
        cfg.write_text(json.dumps({"photos_subdir": "P", "future_key": 99}))
        s = Settings.load()
        assert s.photos_subdir == "P"

    def test_load_returns_defaults_on_corrupt_file(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(
            "importmedia.core.settings.user_config_dir",
            lambda *_: str(tmp_path),
        )
        (tmp_path / "settings.json").write_text("NOT JSON{{{{")
        s = Settings.load()
        assert s.photos_subdir == "Photos"
