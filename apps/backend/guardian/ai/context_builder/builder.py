"""Minimize and redact outbound context strictly within per-project AI policy limits."""

from __future__ import annotations

import fnmatch
import re
from dataclasses import dataclass
from pathlib import Path

from guardian.ai.context_builder.ast_slicer import (
    extract_mentioned_symbols,
    extract_stack_frame_targets,
    slice_source_for_context,
)
from guardian.core.exceptions import GuardianError, PermissionDeniedError
from guardian.core.permissions import resolve_confined_path
from guardian.core.redaction import REDACTED, redact_text
from guardian.modules.diagnosis.domain.change_delta import collect_change_delta_summary
from guardian.modules.incidents.application.schemas import EvidenceItemSummary, IncidentSummary
from guardian.modules.projects.application.schemas import ProjectControls, ProjectSummary

_MAX_HARD_LINES = 150
_SOURCE_REL_RE = re.compile(
    r"([A-Za-z0-9_./\\-]+\.(?:py|ts|tsx|js|jsx|json|toml|yaml|yml|cfg|ini|txt))",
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
        raw_combined_evidence: list[str] = []
        has_change_delta_ev = any(ev.source_type == "change_delta" for ev in evidence)
        for ev in evidence:
            if _matches_any_glob(ev.origin, excluded_globs):
                omitted += 1
                continue
            allowed_ids.add(ev.id)
            clean_text = _apply_custom_redaction(ev.content_text, custom_patterns)
            raw_combined_evidence.append(clean_text)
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

        project_root = Path(project.root_path)
        if not has_change_delta_ev and project_root.is_dir() and len(lines) < line_budget:
            delta = collect_change_delta_summary(
                project_root,
                protected_core_files=list(project.protected_core_files),
            )
            if delta is not None:
                delta_text = _apply_custom_redaction(delta.to_evidence_text(), custom_patterns)
                if delta_text:
                    lines.append("--- RECENT WORKSPACE CHANGES ---")
                    for dline in delta_text.splitlines()[:5]:
                        if len(lines) >= line_budget:
                            break
                        lines.append(dline[:240])

        # When Fix in Sandbox is enabled, attach AST/symbol-aware redacted source slices (<=3 files)
        # prioritizing stack-frame file:line targets and excluding protected core files.
        if controls.modes.fix_in_sandbox and project_root.is_dir() and len(lines) < line_budget:
            combined_text = "\n".join(raw_combined_evidence)
            frame_targets = extract_stack_frame_targets(combined_text, project_root=project_root)
            mentioned_symbols = extract_mentioned_symbols(combined_text)
            prioritized_files: list[str] = []
            for fpath in list(frame_targets.keys()) + candidate_files:
                if fpath not in prioritized_files and not _matches_any_glob(fpath, excluded_globs):
                    prioritized_files.append(fpath)

            for rel in prioritized_files[:3]:
                if len(lines) >= line_budget:
                    break
                try:
                    resolved = resolve_confined_path(project_root, rel)
                except GuardianError:
                    continue
                if not resolved.is_file() or _matches_any_glob(rel, excluded_globs):
                    continue
                redacted_source = _apply_custom_redaction(
                    resolved.read_text(encoding="utf-8", errors="replace"),
                    custom_patterns,
                )
                sliced = slice_source_for_context(
                    redacted_source,
                    rel_path=rel,
                    target_line=frame_targets.get(rel),
                    mentioned_symbols=mentioned_symbols,
                    max_lines=25,
                )
                lines.append(f"--- SOURCE SNIPPET ({rel} | symbols: {sliced.symbol_map}) ---")
                for idx, sline in sliced.lines:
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
