"""SQLite repository for projects, per-project controls, snapshots, and audit events."""

from __future__ import annotations

import json
from datetime import UTC, datetime

from sqlalchemy import desc, select
from sqlalchemy.orm import Session, joinedload

from guardian.infrastructure.database.models import (
    AuditEvent,
    ProjectControlsRecord,
    ProjectRecord,
    WorkspaceSnapshotRecord,
)


class ProjectRepository:
    """Persist and query projects, controls, and snapshots transactionally."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def list_projects(self) -> list[ProjectRecord]:
        stmt = (
            select(ProjectRecord)
            .options(joinedload(ProjectRecord.controls))
            .order_by(ProjectRecord.created_at.asc())
        )
        return list(self._session.scalars(stmt).unique().all())

    def get_by_id(self, project_id: str) -> ProjectRecord | None:
        stmt = (
            select(ProjectRecord)
            .options(joinedload(ProjectRecord.controls))
            .where(ProjectRecord.id == project_id)
        )
        return self._session.scalar(stmt)

    def get_by_root_path(self, root_path: str) -> ProjectRecord | None:
        stmt = (
            select(ProjectRecord)
            .options(joinedload(ProjectRecord.controls))
            .where(ProjectRecord.root_path == root_path)
        )
        return self._session.scalar(stmt)

    def get_latest_snapshot(self, project_id: str) -> WorkspaceSnapshotRecord | None:
        stmt = (
            select(WorkspaceSnapshotRecord)
            .where(WorkspaceSnapshotRecord.project_id == project_id)
            .order_by(desc(WorkspaceSnapshotRecord.captured_at))
            .limit(1)
        )
        return self._session.scalar(stmt)

    def create_project(
        self,
        *,
        project: ProjectRecord,
        controls: ProjectControlsRecord,
        snapshot: WorkspaceSnapshotRecord,
        correlation_id: str,
    ) -> ProjectRecord:
        self._session.add(project)
        self._session.add(controls)
        self._session.add(snapshot)
        self._session.add(
            AuditEvent(
                timestamp=datetime.now(UTC),
                actor="developer",
                action="project.registered",
                resource=project.id,
                result="success",
                correlation_id=correlation_id,
                details_json=json.dumps({"name": project.name, "root_path": project.root_path}),
            ),
        )
        self._session.commit()
        refreshed = self.get_by_id(project.id)
        assert refreshed is not None
        return refreshed

    def save_with_audit(
        self,
        *,
        project: ProjectRecord,
        action: str,
        correlation_id: str,
        details: dict[str, object] | None = None,
        snapshot: WorkspaceSnapshotRecord | None = None,
    ) -> ProjectRecord:
        if snapshot is not None:
            self._session.add(snapshot)
        self._session.add(
            AuditEvent(
                timestamp=datetime.now(UTC),
                actor="developer",
                action=action,
                resource=project.id,
                result="success",
                correlation_id=correlation_id,
                details_json=json.dumps(details or {}),
            ),
        )
        self._session.commit()
        refreshed = self.get_by_id(project.id)
        assert refreshed is not None
        return refreshed

    def delete_project(self, project: ProjectRecord, *, correlation_id: str) -> None:
        project_id = project.id
        project_name = project.name
        self._session.delete(project)
        self._session.add(
            AuditEvent(
                timestamp=datetime.now(UTC),
                actor="developer",
                action="project.unregistered",
                resource=project_id,
                result="success",
                correlation_id=correlation_id,
                details_json=json.dumps({"name": project_name}),
            ),
        )
        self._session.commit()
