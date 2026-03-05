# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added
- Initial Python rewrite of the Qt ImportMedia application
- CustomTkinter UI with Import and Preferences tabs
- List / Copy / Move operation modes
- Recursive media file scanner (images + videos)
- Year/Month folder organisation based on file modification date
- Configurable Photos and Videos subdirectory names
- Rename-on-collision support (appends -0, -1, ...)
- "Process renamed files" checkbox
- Recent path history (last 4 source and destination paths)
- Threaded import worker with cancellation support
- Progress bar and file count display
- JSON settings persistence via platformdirs
- Loguru structured logging with rotating file log
- Full unit test suite (pytest)
- GitHub Actions CI (Windows / macOS / Linux × Python 3.11 / 3.12)
- GitHub Actions release workflow (single-file executables via PyInstaller)
- Pre-commit hooks (ruff, mypy)
