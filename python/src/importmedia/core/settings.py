"""Application settings - persisted as JSON in the user config directory."""
from __future__ import annotations

import json
from dataclasses import dataclass, field, asdict
from pathlib import Path

from platformdirs import user_config_dir

IMAGE_EXTENSIONS: frozenset[str] = frozenset({
    ".bmp", ".dds", ".gif", ".jpg", ".jpeg", ".png",
    ".psd", ".pspimage", ".tga", ".thm", ".tif", ".tiff", ".yuv",
})

VIDEO_EXTENSIONS: frozenset[str] = frozenset({
    ".3g2", ".3gp", ".asf", ".asx", ".avi", ".flv",
    ".m4v", ".mov", ".mp4", ".mpg", ".rm", ".srt",
    ".swf", ".vob", ".wmv", ".mts",
})

ALL_MEDIA_EXTENSIONS: frozenset[str] = IMAGE_EXTENSIONS | VIDEO_EXTENSIONS


@dataclass
class Settings:
    source_history: list[str] = field(default_factory=list)
    dest_history: list[str] = field(default_factory=list)
    photos_subdir: str = "Photos"
    videos_subdir: str = "Home_Videos"
    process_renamed_files: bool = False
    show_thumbnails: bool = True
    delete_unchecked_on_move: bool = False
    window_width: int = 1200
    window_height: int = 780
    window_x: int = -1
    window_y: int = -1
    preview_pane_width: int = 400

    @staticmethod
    def _config_path() -> Path:
        config_dir = Path(user_config_dir("ImportMedia", "samander"))
        config_dir.mkdir(parents=True, exist_ok=True)
        return config_dir / "settings.json"

    @classmethod
    def load(cls) -> "Settings":
        path = cls._config_path()
        if path.exists():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                known = set(cls.__dataclass_fields__)
                return cls(**{k: v for k, v in data.items() if k in known})
            except Exception:
                pass
        return cls()

    def save(self) -> None:
        self._config_path().write_text(
            json.dumps(asdict(self), indent=2), encoding="utf-8"
        )

    def push_source(self, path: str) -> None:
        self._push(self.source_history, path)

    def push_dest(self, path: str) -> None:
        self._push(self.dest_history, path)

    @staticmethod
    def _push(queue: list[str], value: str, maxlen: int = 4) -> None:
        if value in queue:
            queue.remove(value)
        queue.insert(0, value)
        del queue[maxlen:]
