# Contributing to ImportMedia

Thank you for considering a contribution!

## Getting Started

1. Fork the repository on GitHub
2. Clone your fork and create a branch:
   ```powershell
   git checkout -b feature/my-feature
   ```
3. Set up the development environment:
   ```powershell
   python -m venv .venv
   .venv\Scripts\Activate.ps1
   pip install -e ".[dev]"
   pre-commit install
   ```

## Before Submitting

Make sure all of the following pass:

```powershell
pytest                                   # All tests green
ruff check src/ tests/                   # No lint errors
ruff format --check src/ tests/          # Correctly formatted
mypy src/                                # No type errors
```

## Pull Request Guidelines

- Keep PRs focused — one feature or fix per PR
- Add or update tests for any changed behaviour
- Update `CHANGELOG.md` under `[Unreleased]`
- Write clear commit messages

## Code Style

- Formatted with **ruff** (line length 100)
- Type-annotated throughout (`mypy --strict`)
- Docstrings on all public functions and classes
