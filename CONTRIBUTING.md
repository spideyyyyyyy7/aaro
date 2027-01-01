# Contributing to Aaro

Thank you for helping improve Aaro!

## Development Setup
```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
```

## Guidelines
- Keep local commands and core logic decoupled from Qt widgets so unit tests stay offline and fast.
- Never commit `.env`, API keys, logs, or compiled binaries.
- Add offline unit tests under `tests/` for new logic in `aaro/`.
- Keep the bar clean, responsive, and silent on routine actions.
