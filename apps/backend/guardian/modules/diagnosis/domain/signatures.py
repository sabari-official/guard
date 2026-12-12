"""Deterministic local error signature library (0 AI tokens)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

from guardian.core.redaction import redact_text
from guardian.modules.diagnosis.application.schemas import HypothesisItem
from guardian.modules.incidents.application.schemas import EvidenceItemSummary


@dataclass(frozen=True, slots=True)
class SignatureRule:
    """Table-driven rule mapping observed patterns to Plain-Language diagnosis fields."""

    signature_id: str
    patterns: tuple[re.Pattern[str], ...]
    source_types: frozenset[str]
    what_broke: str
    why: str
    next_step: str
    hypothesis_title: str
    hypothesis_rationale: str
    confidence: float
    likelihood: Literal["low", "medium", "high"]
    is_uncertain: bool = False
    missing_evidence: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class SignatureMatchResult:
    """Result returned by deterministic signature analysis."""

    signature_id: str
    what_broke: str
    why: str
    next_step: str
    confidence: float
    is_uncertain: bool
    missing_evidence: list[str]
    supporting_evidence_refs: list[str]
    contradicting_evidence_refs: list[str]
    hypotheses: list[HypothesisItem]


_SIGNATURE_RULES: tuple[SignatureRule, ...] = (
    SignatureRule(
        signature_id="PORT_CONFLICT",
        patterns=(
            re.compile(r"eaddrinuse", re.IGNORECASE),
            re.compile(r"address already in use", re.IGNORECASE),
            re.compile(r"expected local port\s+.*\s+is not listening", re.IGNORECASE),
            re.compile(r"port\s+\d+\s+.*(conflict|bound|busy|in use)", re.IGNORECASE),
            re.compile(r"tcp/127\.0\.0\.1:\d+\s+.*(conflict|occupied|in use)", re.IGNORECASE),
        ),
        source_types=frozenset({"port", "port_monitoring", "log", "cli"}),
        what_broke=(
            "Expected local TCP service port failed to bind or is unreachable because it is "
            "either stopped or bound by another process."
        ),
        why=(
            "Either the configured local server crashed/is not listening on that port, or another "
            "process occupies the port (EADDRINUSE)."
        ),
        next_step=(
            "Identify the occupying PID via local process monitor, stop the stale process or "
            "assign a dedicated port in project config, then re-run Check Now."
        ),
        hypothesis_title="TCP port collision with an already running local process",
        hypothesis_rationale=(
            "Matched EADDRINUSE / port-conflict signal in the referenced evidence record(s)."
        ),
        confidence=0.9,
        likelihood="high",
    ),
    SignatureRule(
        signature_id="MISSING_DEPENDENCY",
        patterns=(
            re.compile(r"modulenotfounderror:\s+no module named", re.IGNORECASE),
            re.compile(r"importerror:\s+cannot import name", re.IGNORECASE),
            re.compile(r"cannot find module\s+['\"]", re.IGNORECASE),
            re.compile(r"missing package|command not found", re.IGNORECASE),
        ),
        source_types=frozenset({"log", "cli", "otlp"}),
        what_broke="Application or test command failed due to a missing module or dependency.",
        why=(
            "The active Python virtual environment or Node workspace lacks a required dependency, "
            "or a relative import/module path is out of sync."
        ),
        next_step=(
            "Inspect lockfiles/environment in the project dashboard and restore dependencies "
            "inside the sandboxed test environment before re-running checks."
        ),
        hypothesis_title="Uninstalled dependency or broken import path in active environment",
        hypothesis_rationale=(
            "Matched deterministic ModuleNotFoundError / ImportError / missing module signature."
        ),
        confidence=0.86,
        likelihood="high",
    ),
    SignatureRule(
        signature_id="SYNTAX_OR_TYPE_ERROR",
        patterns=(
            re.compile(r"\b(syntaxerror|indentationerror|typeerror|referenceerror)\b", re.I),
            re.compile(r"\berror ts\d{4}:", re.IGNORECASE),
        ),
        source_types=frozenset({"log", "cli", "otlp"}),
        what_broke="Code compilation or runtime execution hit a syntax or type failure.",
        why=(
            "Recent file edits introduced invalid syntax, missing type fields, or an incompatible "
            "symbol reference."
        ),
        next_step=(
            "Inspect the cited redacted traceback/compiler output and run typecheck/linter in "
            "an isolated sandbox worktree."
        ),
        hypothesis_title="Syntax or static type mismatch in modified source files",
        hypothesis_rationale=(
            "Matched SyntaxError / TypeScript TSxxxx / runtime TypeError pattern in evidence."
        ),
        confidence=0.84,
        likelihood="high",
    ),
    SignatureRule(
        signature_id="HTTP_HEALTH_UNREACHABLE",
        patterns=(
            re.compile(r"connection refused|timed out|http\s+5\d\d", re.IGNORECASE),
            re.compile(r"health endpoint\s+.*(failed|returned\s+5\d\d|error)", re.IGNORECASE),
        ),
        source_types=frozenset({"health_monitoring", "http_health", "log", "cli", "otlp"}),
        what_broke="Local HTTP health endpoint did not return a healthy 2xx/3xx response.",
        why=(
            "The target local web service either crashed, is still booting, or returned a 5xx "
            "application error."
        ),
        next_step=(
            "Inspect application logs for startup exceptions or allow Guardian Safe Restart if "
            "explicitly enabled for this project."
        ),
        hypothesis_title="Target loopback HTTP server unavailable or returning 5xx",
        hypothesis_rationale=(
            "HTTP health probe or error log recorded connection refusal, timeout, or 5xx status."
        ),
        confidence=0.88,
        likelihood="high",
    ),
    SignatureRule(
        signature_id="LOCAL_DB_PROBE_FAILURE",
        patterns=(
            re.compile(r"database is locked|operationalerror|sqlite", re.IGNORECASE),
            re.compile(r"database file\s+.*\s+probe failed", re.IGNORECASE),
            re.compile(r"db_probe.*(failed|error|missing|corrupt)", re.IGNORECASE),
        ),
        source_types=frozenset({"db_probe", "log", "cli"}),
        what_broke="Local database connectivity or integrity probe reported an error.",
        why=(
            "The local SQLite/DB target is missing, locked by a concurrent writer, or waiting on "
            "pending Alembic/schema migrations."
        ),
        next_step=(
            "Verify database file path and pending migrations; avoid concurrent uncoordinated "
            "writes on SQLite files."
        ),
        hypothesis_title="Local SQLite/DB lock contention or schema drift",
        hypothesis_rationale=(
            "Matched DB probe failure or SQLite OperationalError pattern in cited evidence."
        ),
        confidence=0.85,
        likelihood="high",
    ),
    SignatureRule(
        signature_id="RESOURCE_PRESSURE",
        patterns=(
            re.compile(r"cpu.*exceeded|ram.*exceeded|memoryerror|out of memory", re.IGNORECASE),
        ),
        source_types=frozenset({"resource_thresholds", "log", "cli"}),
        what_broke="Process or host resource usage crossed configured safety thresholds.",
        why=(
            "A monitored process consumed excessive memory/CPU, risking laptop thermal throttling "
            "or OOM termination."
        ),
        next_step=(
            "Inspect resource consumers and heavy watchers; Guardian automatically throttles "
            "sandbox tasks when laptop RAM/battery budgets are constrained."
        ),
        hypothesis_title="High CPU or RAM saturation exceeding project threshold",
        hypothesis_rationale=(
            "Resource monitor or process log observed memory/CPU usage above project limits."
        ),
        confidence=0.85,
        likelihood="high",
    ),
    SignatureRule(
        signature_id="CONFIG_OR_GIT_DRIFT",
        patterns=(
            re.compile(r"(protected|config|git).*drift|uncommitted.*protected", re.IGNORECASE),
            re.compile(r"\.env.*modified|lockfile.*changed", re.IGNORECASE),
        ),
        source_types=frozenset({"config_git_drift", "log"}),
        what_broke="Configuration or protected core project files drifted unexpectedly.",
        why=(
            "A watched config file, dependency lockfile, or protected core file changed compared "
            "to the baseline workspace snapshot."
        ),
        next_step=(
            "Review recent `git diff` changes before triggering any repair; protected core files "
            "remain blocked from automated patching."
        ),
        hypothesis_title="Unreviewed change in dependency manifest or protected configuration",
        hypothesis_rationale=(
            "Config & Git drift collector flagged modified tracked or protected files."
        ),
        confidence=0.78,
        likelihood="medium",
    ),
    SignatureRule(
        signature_id="COMMAND_NONZERO_EXIT",
        patterns=(
            re.compile(r"exited with code\s+[1-9]\d*|exit code:\s*[1-9]\d*", re.IGNORECASE),
            re.compile(r"process.*(stopped|crashed|not currently running|not running)", re.I),
        ),
        source_types=frozenset({"cli", "process", "log"}),
        what_broke="Monitored command or background process exited unexpectedly with failure.",
        why=(
            "The command returned a non-zero exit code without a more specific traceback matched "
            "in the captured excerpt."
        ),
        next_step=(
            "Enable Log Tail or run the command again via `guardian run -- <cmd>` with fuller "
            "stderr output to capture the exact root traceback."
        ),
        hypothesis_title="Process/CLI failure without detailed stack trace in current evidence",
        hypothesis_rationale=(
            "Detected non-zero exit code / crashed process signal, but exact traceback is absent."
        ),
        confidence=0.55,
        likelihood="medium",
        is_uncertain=True,
        missing_evidence=("Detailed stack trace or stderr log lines from the failing process.",),
    ),
)

_RECOVERY_SIGNAL_RE = re.compile(
    r"\b(healthy|recovered|exited with code 0|status 200)\b",
    re.IGNORECASE,
)


def _find_contradicting_refs(
    evidence: list[EvidenceItemSummary],
    supporting_ids: set[str],
) -> list[str]:
    contradicting: list[str] = []
    for ev in evidence:
        if ev.id in supporting_ids:
            continue
        if _RECOVERY_SIGNAL_RE.search(ev.content_text):
            contradicting.append(ev.id)
    return contradicting


def match_deterministic_signatures(
    evidence: list[EvidenceItemSummary],
) -> SignatureMatchResult:
    """Analyze redacted observed evidence deterministically (0 AI tokens)."""
    if not evidence:
        return SignatureMatchResult(
            signature_id="INSUFFICIENT_EVIDENCE",
            what_broke="An incident was recorded, but no raw evidence items are attached yet.",
            why=(
                "Evidence is incomplete, so deterministic analysis cannot verify a root cause "
                "without guessing."
            ),
            next_step=(
                "Run `Check Now` or reproduce the failure with `guardian run -- <cmd>` to "
                "attach redacted evidence before enabling diagnosis or repair."
            ),
            confidence=0.2,
            is_uncertain=True,
            missing_evidence=[
                "At least one timestamped log, health probe, port, or CLI observation.",
            ],
            supporting_evidence_refs=[],
            contradicting_evidence_refs=[],
            hypotheses=[],
        )

    for rule in _SIGNATURE_RULES:
        matched_ids = [
            ev.id for ev in evidence if any(p.search(ev.content_text) for p in rule.patterns)
        ]
        if matched_ids:
            contradicting = _find_contradicting_refs(evidence, set(matched_ids))
            is_uncertain = rule.is_uncertain or bool(contradicting)
            missing = list(rule.missing_evidence)
            confidence = rule.confidence
            if contradicting:
                confidence = max(0.35, round(confidence - 0.25, 2))
                missing.append(
                    "Contradictory healthy/recovery evidence exists; verify whether the error "
                    "still reproduces consistently."
                )

            hypothesis = HypothesisItem(
                title=redact_text(rule.hypothesis_title),
                rationale=redact_text(rule.hypothesis_rationale),
                likelihood=rule.likelihood if not contradicting else "low",
                evidence_refs=matched_ids,
            )
            return SignatureMatchResult(
                signature_id=rule.signature_id,
                what_broke=redact_text(rule.what_broke),
                why=redact_text(rule.why),
                next_step=redact_text(rule.next_step),
                confidence=confidence,
                is_uncertain=is_uncertain,
                missing_evidence=missing,
                supporting_evidence_refs=matched_ids,
                contradicting_evidence_refs=contradicting,
                hypotheses=[hypothesis],
            )

    # Fallback when observations exist but do not match a known deterministic signature.
    all_ids = [ev.id for ev in evidence]
    return SignatureMatchResult(
        signature_id="INSUFFICIENT_EVIDENCE",
        what_broke="Observed error signal did not match a known deterministic error signature.",
        why=(
            "Available log/probe text is insufficient to establish a high-confidence deterministic "
            "root cause cleanly."
        ),
        next_step=(
            "Inspect raw redacted observations below, enable Log Tail / OTLP for richer context, "
            "or run bounded Free-AI Diagnosis if explicitly enabled for this project."
        ),
        confidence=0.35,
        is_uncertain=True,
        missing_evidence=[
            "Full traceback, exact failing command output, or structured OTLP error span.",
        ],
        supporting_evidence_refs=all_ids,
        contradicting_evidence_refs=_find_contradicting_refs(evidence, set()),
        hypotheses=[
            HypothesisItem(
                title="Unclassified application or environment failure",
                rationale=(
                    "Observed failure recorded in linked evidence, but no deterministic rule "
                    "matched cleanly without speculation."
                ),
                likelihood="low",
                evidence_refs=all_ids,
            )
        ],
    )
