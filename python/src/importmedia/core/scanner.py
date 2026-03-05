"""Recursive media file scanner.

Path structure: dest_root / type_subdir / YEAR / MONTH / filename

Collision handling:
  - File with same name exists at destination AND allow_rename=False → skip (not included in results)
  - File with same name exists at destination AND allow_rename=True  → rename with -0, -1 suffix
  - No collision → include as-is
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from importmedia.core.settings import IMAGE_EXTENSIONS, VIDEO_EXTENSIONS


@dataclass
class FileEntry:
    """One file that will be (or has been) processed."""
    source:     Path
    dest:       Path
    renamed:    bool   # True when dest filename was changed to avoid collision
    size_bytes: int
    mtp_source: str | None = None  # Shell namespace path if source is an MTP device

    @property
    def media_type(self) -> str:
        return "image" if self.source.suffix.lower() in IMAGE_EXTENSIONS else "video"

    @property
    def display_size(self) -> str:
        s = self.size_bytes
        if s >= 1_073_741_824:
            return f"{s / 1_073_741_824:.2f} GB"
        if s >= 1_048_576:
            return f"{s / 1_048_576:.2f} MB"
        if s >= 1_024:
            return f"{s / 1_024:.0f} KB"
        return "1 KB"


def _resolve_dest(
    source: Path,
    dest_root: Path,
    year: str,
    month: str,
    type_subdir: str,
    allow_rename: bool,
) -> tuple[Path, bool] | None:
    """Return (destination_path, was_renamed) or None if file should be skipped.

    NOTE: does NOT create any directories — folders are only created at
    copy/move time so the collision check reflects what is actually on disk.
    """
    folder    = dest_root / type_subdir / year / month
    candidate = folder / source.name

    if not candidate.exists():
        return candidate, False

    # Collision — file with this name already exists at destination
    if not allow_rename:
        return None  # Skip entirely

    # Try appending -0, -1, ..., -9  (matches Qt behaviour)
    stem   = source.stem
    suffix = source.suffix
    for i in range(10):
        renamed_candidate = folder / f"{stem}-{i}{suffix}"
        if not renamed_candidate.exists():
            return renamed_candidate, True

    return None  # Exhausted retries — skip


def scan(
    source_dir: Path,
    dest_root: Path,
    photos_subdir: str,
    videos_subdir: str,
    allow_rename: bool,
) -> list[FileEntry]:
    """Recursively scan *source_dir* and return a list of :class:`FileEntry`."""
    entries: list[FileEntry] = []
    _scan_recursive(
        source_dir, dest_root, photos_subdir, videos_subdir, allow_rename, entries
    )
    return entries


def _scan_recursive(
    directory: Path,
    dest_root: Path,
    photos_subdir: str,
    videos_subdir: str,
    allow_rename: bool,
    entries: list[FileEntry],
) -> None:
    if not directory.is_dir():
        return

    for item in sorted(directory.iterdir()):
        if item.is_dir():
            _scan_recursive(
                item, dest_root, photos_subdir, videos_subdir, allow_rename, entries
            )
            continue

        ext = item.suffix.lower()
        if ext in IMAGE_EXTENSIONS:
            type_subdir = photos_subdir
        elif ext in VIDEO_EXTENSIONS:
            type_subdir = videos_subdir
        else:
            continue

        dt    = datetime.fromtimestamp(item.stat().st_mtime)
        year  = dt.strftime("%Y")
        month = dt.strftime("%m")

        result = _resolve_dest(item, dest_root, year, month, type_subdir, allow_rename)
        if result is None:
            continue

        dest_path, renamed = result
        entries.append(FileEntry(
            source=item,
            dest=dest_path,
            renamed=renamed,
            size_bytes=item.stat().st_size,
        ))


def _is_mtp_path(path: str) -> bool:
    """Return True if path requires MTP/shell namespace enumeration.

    Triggers when the path is not accessible as a normal filesystem directory.
    This catches shell namespace paths like "::{GUID}\Phone\DCIM" returned
    by Shell.Application.BrowseForFolder for MTP-connected devices, but also
    any other path that Python cannot open via os/pathlib (network shares with
    unusual formats, etc).
    """
    import sys
    if sys.platform != "win32":
        return False
    from pathlib import Path as _Path
    try:
        p = _Path(path)
        return not p.is_dir()
    except Exception:
        return True


def mtp_scan(
    source_ns_path: str,
    dest_root: Path,
    photos_subdir: str,
    videos_subdir: str,
    allow_rename: bool,
) -> list[FileEntry]:
    """Scan an MTP device folder using PowerShell Shell.Application.NameSpace."""
    import subprocess
    import json
    from importmedia.core.settings import IMAGE_EXTENSIONS, VIDEO_EXTENSIONS

    all_exts = IMAGE_EXTENSIONS | VIDEO_EXTENSIONS

    # Embed path directly — param() blocks don't work with -Command.
    # Use script-level $script:results so the nested function can append to it.
    safe_path = source_ns_path.replace("'", "''")  # escape single quotes for PS
    ps_script = (
        "$sh = New-Object -ComObject Shell.Application\n"
        "$script:results = [System.Collections.ArrayList]@()\n"
        "function Enum-Folder {\n"
        "  param([string]$nsPath)\n"
        "  $ns = $sh.NameSpace($nsPath)\n"
        "  if (-not $ns) { return }\n"
        "  foreach ($item in $ns.Items()) {\n"
        "    if ($item.IsFolder) {\n"
        "      if ($item.Path) { Enum-Folder -nsPath $item.Path }\n"
        "    } else {\n"
        "      $sz = 0; try { $sz = [long]$item.Size } catch {}\n"
        "      $md = \'\'; try { $md = $item.ModifyDate.ToString(\'o\') } catch {}\n"
        "      [void]$script:results.Add([PSCustomObject]@{\n"
        "        name = $item.Name; path = $item.Path\n"
        "        size = $sz; modified = $md\n"
        "      })\n"
        "    }\n"
        "  }\n"
        "}\n"
        "Enum-Folder -nsPath \'" + safe_path + "\'\n"
        "$script:results | ConvertTo-Json -Compress"
    )
    try:
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive",
             "-WindowStyle", "Hidden", "-Command", ps_script],
            capture_output=True, text=True, timeout=120,
        )
        output = proc.stdout.strip()
        if not output:
            return []
        items = json.loads(output)
        if isinstance(items, dict):
            items = [items]
    except Exception:
        return []

    entries: list[FileEntry] = []
    for item in items:
        name = item.get("name", "")
        path = item.get("path", "")
        size = item.get("size", 0)
        modified = item.get("modified", "")

        ext = "." + name.rsplit(".", 1)[-1].lower() if "." in name else ""
        if ext not in all_exts:
            continue

        if ext in IMAGE_EXTENSIONS:
            type_subdir = photos_subdir
        else:
            type_subdir = videos_subdir

        try:
            from datetime import datetime
            dt = datetime.fromisoformat(modified[:19])
        except Exception:
            from datetime import datetime
            dt = datetime.now()

        year  = dt.strftime("%Y")
        month = dt.strftime("%m")

        # Use a synthetic source Path for dest resolution (name only matters)
        source_path = Path(name)
        result = _resolve_dest(source_path, dest_root, year, month, type_subdir, allow_rename)
        if result is None:
            continue

        dest_path, renamed = result
        try:
            size_bytes = int(size) if size else 0
        except (ValueError, TypeError):
            size_bytes = 0

        entries.append(FileEntry(
            source=source_path,
            dest=dest_path,
            renamed=renamed,
            size_bytes=size_bytes,
            mtp_source=path,
        ))

    return entries
