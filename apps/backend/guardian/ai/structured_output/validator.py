"""Validate structured agent outputs and enforce strict evidence_refs grounding."""

from __future__ import annotations

import json
import uuid

from pydantic import ValidationError

from guardian.ai.schemas import AgentRole, AgentRoleOutput
from guardian.core.exceptions import ConflictError
from guardian.core.redaction import redact_text


def _strip_json_fences(raw_text: str) -> str:
    text = raw_text.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        return "\n".join(lines).strip()
    return text


class StructuredOutputValidator:
    """Parse, redact, schema-validate, and ground AI role responses."""

    def parse_and_validate(
        self,
        *,
        raw_text: str,
        role: AgentRole,
        incident_id: str,
        allowed_evidence_ids: frozenset[str],
    ) -> AgentRoleOutput:
        cleaned = _strip_json_fences(raw_text)
        try:
            payload = json.loads(cleaned)
        except json.JSONDecodeError as exc:
            raise ConflictError(f"Agent '{role}' returned malformed JSON: {exc}") from exc

        if not isinstance(payload, dict):
            raise ConflictError(f"Agent '{role}' response must be a JSON object.")

        raw_diff = payload.get("proposed_diff")
        proposed_diff = (
            redact_text(str(raw_diff)) if isinstance(raw_diff, str) and raw_diff.strip() else None
        )
        raw_risk = payload.get("risk_hint")
        risk_hint = (
            str(raw_risk)
            if isinstance(raw_risk, str) and raw_risk in {"low", "medium", "high", "unknown"}
            else None
        )
        raw_targets = payload.get("target_files")
        target_files = (
            [redact_text(str(item)) for item in raw_targets if str(item).strip()]
            if isinstance(raw_targets, list)
            else []
        )

        normalized: dict[str, object] = {
            "task_id": str(payload.get("task_id") or uuid.uuid4()),
            "incident_id": incident_id,
            "role": role,
            "summary": redact_text(str(payload.get("summary") or "")),
            "claims": [redact_text(str(c)) for c in (payload.get("claims") or [])],
            "evidence_refs": [str(ref) for ref in (payload.get("evidence_refs") or [])],
            "alternatives": [redact_text(str(a)) for a in (payload.get("alternatives") or [])],
            "confidence": payload.get("confidence", 0.5),
            "recommended_next_step": redact_text(str(payload.get("recommended_next_step") or "")),
            "limitations": [redact_text(str(lim)) for lim in (payload.get("limitations") or [])],
            "proposed_diff": proposed_diff,
            "risk_hint": risk_hint,
            "target_files": target_files,
        }

        try:
            output = AgentRoleOutput.model_validate(normalized)
        except ValidationError as exc:
            raise ConflictError(f"Agent '{role}' failed structured schema check: {exc}") from exc

        unknown_refs = sorted(set(output.evidence_refs) - allowed_evidence_ids)
        if unknown_refs:
            raise ConflictError(
                f"Agent '{role}' cited unverified evidence_refs: {', '.join(unknown_refs)}",
            )

        if output.claims and not output.evidence_refs and allowed_evidence_ids:
            raise ConflictError(
                f"Agent '{role}' made claims without citing supporting evidence_refs.",
            )

        return output
