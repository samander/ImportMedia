# ImportMedia

A cross-platform Python rewrite of the original Qt ImportMedia application. Imports and organizes photos and videos from cameras, SD cards, and USB devices — with a modern UI built on CustomTkinter.

## Features

- 📷 **List / Copy / Move** — preview what will be imported before committing
- 🗂️ **Auto-organize** — files sorted into `YEAR/MONTH/<type_subdir>/` based on file date
- 🔁 **Rename on collision** — if a file already exists at the destination, append `-0`, `-1` etc.
- ⚙️ **Configurable subdirectory names** — separate names for photos (`Photos`) and videos (`Home_Videos`)
- 💾 **Persistent history** — last 4 source and destination paths remembered across sessions
- 🖥️ **Cross-platform** — Windows, macOS, Linux
- 📦 **Single-file installer** — one download, no Python required

## Quick Install

Download the single-file executable for your platform from the [Releases](https://github.com/samander/ImportMedia/releases) page:

| Platform | Download |
|---|---|
| Windows | `ImportMedia-windows.exe` |
| macOS   | `ImportMedia-macos`       |
| Linux   | `ImportMedia-linux`       |

## Supported File Types

| Category | Extensions |
|---|---|
| Images | `.jpg` `.jpeg` `.png` `.gif` `.bmp` `.tif` `.tiff` `.psd` `.dds` `.tga` `.thm` `.yuv` `.pspimage` |
| Videos | `.mp4` `.mov` `.avi` `.mts` `.m4v` `.mpg` `.wmv` `.flv` `.vob` `.3gp` `.3g2` `.asf` `.asx` `.rm` `.swf` `.srt` |

## Development Setup

### Prerequisites

- Python 3.11+
- Git

### Install

```powershell
git clone https://github.com/samander/ImportMedia.git
cd ImportMedia

python -m venv .venv
.venv\Scripts\Activate.ps1

pip install -e ".[dev]"
```

### Run

```powershell
python -m importmedia
```

### Run Tests

```powershell
pytest
```

### Lint & Format

```powershell
ruff check src/ tests/
ruff format src/ tests/
mypy src/
```

### Build Single-File Executable

```powershell
python build.py --clean
# Output: dist/ImportMedia-windows.exe
```

### Set Up Pre-commit Hooks

```powershell
pre-commit install
```

## Project Structure

```
ImportMedia/
├── src/
│   └── importmedia/
│       ├── __main__.py           # Entry point (python -m importmedia)
│       ├── app.py                # App bootstrap & theme setup
│       ├── core/
│       │   ├── settings.py       # JSON-persisted settings (dataclass)
│       │   ├── scanner.py        # Recursive media file scanner
│       │   └── importer.py       # Threaded copy/move worker
│       ├── ui/
│       │   └── main_window.py    # CustomTkinter main window (2 tabs)
│       └── utils/
│           └── logging_utils.py  # Loguru setup
├── tests/
│   └── unit/
│       ├── test_settings.py
│       ├── test_scanner.py
│       └── test_importer.py
├── .github/
│   └── workflows/
│       ├── ci.yml                # Tests on every push (Win/Mac/Linux × Py3.11/3.12)
│       └── release.yml           # Build & publish executables on version tag
├── .vscode/
│   ├── settings.json             # Ruff formatter, pytest discovery
│   ├── launch.json               # Run / Debug / Build configs
│   └── extensions.json           # Recommended extensions
├── build.py                      # PyInstaller build helper
├── pyproject.toml                # All project metadata & tool config
├── .pre-commit-config.yaml       # Pre-commit hooks (ruff, mypy, misc)
└── .gitignore
```

## How It Compares to the Original Qt App

| Feature | Qt (C++) | Python (this project) |
|---|---|---|
| UI Framework | Qt / QMainWindow | CustomTkinter |
| Threading | QThread | `threading.Thread` |
| Config storage | XML file | JSON in user config dir |
| List / Copy / Move | ✅ | ✅ |
| Year/Month folders | ✅ | ✅ |
| Rename on collision | ✅ | ✅ |
| Process renamed checkbox | ✅ | ✅ |
| Photos subdir name | ✅ | ✅ |
| Videos subdir name | ✅ | ✅ |
| Recent path history | 4 entries | 4 entries |
| Progress bar | ✅ | ✅ |
| File count display | ✅ | ✅ |
| Automated tests | ❌ | ✅ |
| CI / CD | ❌ | ✅ GitHub Actions |

## Contributing

1. Fork the repo and create a feature branch
2. Make your changes with tests
3. Ensure `pytest`, `ruff check`, and `mypy` all pass
4. Open a pull request

## License

MIT — see [LICENSE](LICENSE).
