"""SQLAlchemy repository for verification runs."""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from guardian.core.redaction import redact_text
from guardian.infrastructure.database.models import AuditEvent, VerificationRunRecord


class VerificationRepository:
    """Persist and retrieve isolated sandbox verification records."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_id(self, run_id: str) -> VerificationRunRecord | None:
        return self._session.get(VerificationRunRecord, run_id)

    def list_for_project(self, project_id: str, *, limit: int = 30) -> list[VerificationRunRecord]:
        stmt = (
            select(VerificationRunRecord)
            .where(VerificationRunRecord.project_id == project_id)
            .order_by(VerificationRunRecord.created_at.desc())
            .limit(limit)
        )
        return list(self._session.scalars(stmt).all())

    def create_run(
        self,
        *,
        run_id: str | None = None,
        project_id: str,
        incident_id: str | None,
        command: str,
        verification_depth: str,
        sandbox_cache_id: str,
        network_mode: str,
        status: str,
        exit_code: int | None,
        passed_count: int,
        failed_count: int,
        skipped_tests: list[dict[str, str]],
        duration_ms: int,
        patch_sha256: str | None,
        stdout_excerpt: str,
        stderr_excerpt: str,
        environment: dict[str, object],
        correlation_id: str,
    ) -> VerificationRunRecord:
        record = VerificationRunRecord(
            id=run_id or str(uuid.uuid4()),
            project_id=project_id,
            incident_id=incident_id,
            command=command,
            verification_depth=verification_depth,
            sandbox_cache_id=sandbox_cache_id,
            network_mode=network_mode,
            status=status,
            exit_code=exit_code,
            passed_count=passed_count,
            failed_count=failed_count,
            skipped_tests_json=json.dumps(skipped_tests),
            duration_ms=duration_ms,
            patch_sha256=patch_sha256,
            stdout_excerpt=redact_text(stdout_excerpt)[:8000],
            stderr_excerpt=redact_text(stderr_excerpt)[:8000],
            environment_json=json.dumps(environment),
            created_at=datetime.now(UTC),
        )
        self._session.add(record)
        self._session.add(
            AuditEvent(
                timestamp=datetime.now(UTC),
                actor="verification_runner",
                action=f"verification.run.{status}",
                resource=project_id,
                result=status,
                correlation_id=correlation_id,
                details_json=json.dumps(
                    {
                        "run_id": record.id,
                        "command": command,
                        "exit_code": exit_code,
                        "patch_sha256": patch_sha256,
                    }
                ),
            )
        )
        self._session.commit()
        self._session.refresh(record)
        return record
