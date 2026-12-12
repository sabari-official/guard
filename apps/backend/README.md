# Guardian AI Backend

Local-first Python + FastAPI backend foundation (Phase 0).

## Setup (Windows PowerShell)

```powershell
cd apps/backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -e ".[dev]"
```

## Run checks

```powershell
ruff check guardian tests
ruff format --check guardian tests
mypy guardian
pytest
```

## Run dev server

```powershell
uvicorn guardian.main:app --host 127.0.0.1 --port 8765 --reload
```
