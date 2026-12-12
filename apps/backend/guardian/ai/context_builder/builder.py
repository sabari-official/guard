"""Minimize and redact outbound context strictly within per-project AI policy limits."""

from __future__ import annotations

import fnmatch
import re
from dataclasses import dataclass

from guardian.core.exceptions import PermissionDeniedError
from guardian.core.redaction import REDACTED, redact_text
from guardian.modules.incidents.application.schemas import EvidenceItemSummary, IncidentSummary
from guardian.modules.projects.application.schemas import ProjectControls, ProjectSummary

_MAX_HARD_LINES = 150


@dataclass(frozen=True, slots=True)
class MinimizedContext:
    """Privacy-checked context ready for bounded free-only inference."""

    project_id: str
    incident_id: str
    allowed_evidence_ids: frozenset[str]
    prompt_text: str
    omitted_protected_items: int
    total_lines: int


def _matches_any_glob(origin: str, globs: list[str]) -> bool:
    normalized = origin.replace("\\", "/")
    return any(fnmatch.fnmatch(normalized, pat) for pat in globs)


def _apply_custom_redaction(text: str, patterns: list[str]) -> str:
    redacted = redact_text(text)
    for raw_pattern in patterns:
        cleaned = raw_pattern.strip()
        if not cleaned:
            continue
        try:
            compiled = re.compile(cleaned, re.IGNORECASE)
        except re.error:
            continue
        redacted = compiled.sub(REDACTED, redacted)
    return redacted


class ContextBuilder:
    """Enforce consent, protected-file exclusion, custom regex redaction, and line limits."""

    def build(
        self,
        *,
        project: ProjectSummary,
        controls: ProjectControls,
        incident: IncidentSummary,
        evidence: list[EvidenceItemSummary],
    ) -> MinimizedContext:
        if controls.modes.monitoring_only:
            raise PermissionDeniedError(
                "Project is in Monitoring Only mode; AI context transmission is blocked.",
            )
        if not controls.modes.ai_diagnosis or not controls.ai_policy.free_ai_enabled:
            raise PermissionDeniedError(
                "AI Diagnosis and Free AI Enabled must both be active for this project.",
            )
        if not controls.ai_policy.outbound_consent_granted:
            raise PermissionDeniedError(
                "One-time project outbound AI consent has not been granted.",
            )

        excluded_globs = list(project.protected_core_files) + list(project.ignored_paths)
        line_budget = min(controls.ai_policy.max_log_lines, _MAX_HARD_LINES)
        custom_patterns = controls.ai_policy.redaction_patterns

        omitted = 0
        allowed_ids: set[str] = set()
        lines: list[str] = [
            f"Incident: {_apply_custom_redaction(incident.title, custom_patterns)}",
            f"Severity: {incident.severity} | Occurrences: {incident.occurrence_count}",
        ]

        for ev in evidence:
            if _matches_any_glob(ev.origin, excluded_globs):
                omitted += 1
                continue
            allowed_ids.add(ev.id)
            clean_text = _apply_custom_redaction(ev.content_text, custom_patterns)
            for raw_line in clean_text.splitlines() or [clean_text]:
                if len(lines) >= line_budget:
                    break
                lines.append(f"[{ev.id}] ({ev.origin}) {raw_line[:300]}")
            if len(lines) >= line_budget:
                break

        return MinimizedContext(
            project_id=project.id,
            incident_id=incident.id,
            allowed_evidence_ids=frozenset(allowed_ids),
            prompt_text="\n".join(lines[:line_budget]),
            omitted_protected_items=omitted,
            total_lines=min(len(lines), line_budget),
        )
