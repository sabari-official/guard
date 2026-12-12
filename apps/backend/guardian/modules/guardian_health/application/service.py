"""Guardian AI self-monitoring health assessment (MONITORING.md)."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Literal

import psutil
from pydantic import BaseModel
from sqlalchemy import func, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from guardian.core.config import GuardianSettings
from guardian.infrastructure.database.models import IncidentRecord, ProjectRecord
from guardian.modules.incidents.domain.state_machine import OPEN_INCIDENT_STATUSES


class GuardianSelfHealth(BaseModel):
    """Self-monitoring health summary produced without AI."""

    status: Literal["healthy", "degraded"]
    database_ok: bool
    active_projects: int
    open_incidents: int
    data_dir_mb: float
    guardian_rss_mb: float
    alerts: list[str]


def _directory_size_mb(root: Path) -> float:
    if not root.exists():
        return 0.0
    total_bytes = 0
    for item in root.rglob("*"):
        if item.is_file():
            try:
                total_bytes += item.stat().st_size
            except OSError:
                continue
    return round(total_bytes / (1024 * 1024), 2)


class GuardianHealthService:
    """Assess database, storage, incident backlog, and Guardian process footprint."""

    def collect_self_health(
        self,
        session: Session,
        settings: GuardianSettings,
        *,
        storage_warn_mb: float = 2048.0,
    ) -> GuardianSelfHealth:
        alerts: list[str] = []
        database_ok = True
        active_projects = 0
        open_incidents = 0

        try:
            session.execute(text("SELECT 1"))
            active_projects = int(
                session.scalar(
                    select(func.count(ProjectRecord.id)).where(ProjectRecord.status == "active")
                )
                or 0
            )
            open_incidents = int(
                session.scalar(
                    select(func.count(IncidentRecord.id)).where(
                        IncidentRecord.status.in_(tuple(OPEN_INCIDENT_STATUSES))
                    )
                )
                or 0
            )
        except SQLAlchemyError:
            database_ok = False
            alerts.append("SQLite database check failed.")

        data_dir_mb = _directory_size_mb(settings.resolved_data_dir())
        if data_dir_mb >= storage_warn_mb:
            alerts.append(
                f"Guardian data directory ({data_dir_mb:.1f} MB) exceeds {storage_warn_mb} MB."
            )

        rss_mb = round(psutil.Process(os.getpid()).memory_info().rss / (1024 * 1024), 2)
        is_healthy = database_ok and not alerts
        status: Literal["healthy", "degraded"] = "healthy" if is_healthy else "degraded"

        return GuardianSelfHealth(
            status=status,
            database_ok=database_ok,
            active_projects=active_projects,
            open_incidents=open_incidents,
            data_dir_mb=data_dir_mb,
            guardian_rss_mb=rss_mb,
            alerts=alerts,
        )
