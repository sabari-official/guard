"""Minimize and redact outbound context strictly within per-project AI policy limits."""

from __future__ import annotations

import fnmatch
import re
from dataclasses import dataclass
from pathlib import Path

from guardian.core.exceptions import GuardianError, PermissionDeniedError
from guardian.core.permissions import resolve_confined_path
from guardian.core.redaction import REDACTED, redact_text
from guardian.modules.incidents.application.schemas import EvidenceItemSummary, IncidentSummary
from guardian.modules.projects.application.schemas import ProjectControls, ProjectSummary

_MAX_HARD_LINES = 150
_SOURCE_REL_RE = re.compile(
    r"([A-Za-z0-9_./\\-]+\.(?:py|ts|tsx|js|jsx|json|toml|yaml|yml|cfg|ini))",
    re.IGNORECASE,
)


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
            f"Project: {project.name} ({project.stack_preset})",
            f"Incident: {_apply_custom_redaction(incident.title, custom_patterns)}",
            f"Severity: {incident.severity} | Occurrences: {incident.occurrence_count}",
        ]

        candidate_files: list[str] = []
        for ev in evidence:
            if _matches_any_glob(ev.origin, excluded_globs):
                omitted += 1
                continue
            allowed_ids.add(ev.id)
            clean_text = _apply_custom_redaction(ev.content_text, custom_patterns)
            for match in _SOURCE_REL_RE.findall(f"{ev.origin}\n{clean_text}"):
                norm = match.replace("\\", "/").lstrip("./")
                if (
                    norm
                    and norm not in candidate_files
                    and not norm.endswith(".log")
                    and not _matches_any_glob(norm, excluded_globs)
                ):
                    candidate_files.append(norm)
            for raw_line in clean_text.splitlines() or [clean_text]:
                if len(lines) >= line_budget:
                    break
                lines.append(f"[{ev.id}] ({ev.origin}) {raw_line[:300]}")
            if len(lines) >= line_budget:
                break

        # When Fix in Sandbox is enabled, attach bounded redacted source snippets (<=2 files)
        # strictly excluding protected core files and staying inside line_budget.
        project_root = Path(project.root_path)
        if controls.modes.fix_in_sandbox and project_root.is_dir() and len(lines) < line_budget:
            for rel in candidate_files[:2]:
                if len(lines) >= line_budget:
                    break
                try:
                    resolved = resolve_confined_path(project_root, rel)
                except GuardianError:
                    continue
                if not resolved.is_file() or _matches_any_glob(rel, excluded_globs):
                    continue
                lines.append(f"--- SOURCE SNIPPET ({rel}) ---")
                snippet_lines = _apply_custom_redaction(
                    resolved.read_text(encoding="utf-8", errors="replace"),
                    custom_patterns,
                ).splitlines()
                for idx, sline in enumerate(snippet_lines[:25], start=1):
                    if len(lines) >= line_budget:
                        break
                    lines.append(f"{rel}:{idx}: {sline[:240]}")

        return MinimizedContext(
            project_id=project.id,
            incident_id=incident.id,
            allowed_evidence_ids=frozenset(allowed_ids),
            prompt_text="\n".join(lines[:line_budget]),
            omitted_protected_items=omitted,
            total_lines=min(len(lines), line_budget),
        )
