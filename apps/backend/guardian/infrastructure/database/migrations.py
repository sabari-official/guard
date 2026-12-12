"""Programmatic Alembic migration runner for SQLite upgrades and verification."""

from __future__ import annotations

from pathlib import Path

from alembic import command
from alembic.config import Config

from guardian.infrastructure.database.session import _ensure_sqlite_parent_dir


def _build_alembic_config(database_url: str) -> Config:
    backend_root = Path(__file__).resolve().parents[3]
    alembic_cfg = Config(str(backend_root / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(backend_root / "migrations"))
    alembic_cfg.set_main_option("sqlalchemy.url", database_url)
    return alembic_cfg


def run_migrations_upgrade(database_url: str, revision: str = "head") -> None:
    """Apply Alembic migrations up to the target revision."""
    _ensure_sqlite_parent_dir(database_url)
    cfg = _build_alembic_config(database_url)
    command.upgrade(cfg, revision)


def run_migrations_downgrade(database_url: str, revision: str = "base") -> None:
    """Downgrade Alembic migrations to the target revision."""
    cfg = _build_alembic_config(database_url)
    command.downgrade(cfg, revision)
