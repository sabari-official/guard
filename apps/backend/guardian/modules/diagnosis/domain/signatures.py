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
            re.compile(
                r"missing\s+\d+\s+declared\s+(?:python|node)\s+package",
                re.IGNORECASE,
            ),
            re.compile(r"imported module\(s\) missing from manifest", re.IGNORECASE),
            re.compile(r"dependency manifest flaw\(s\)", re.IGNORECASE),
        ),
        source_types=frozenset({"log", "cli", "otlp", "observation"}),
        what_broke=(
            "Application or environment is missing declared/imported dependencies or has a "
            "manifest flaw."
        ),
        why=(
            "Required packages in requirements.txt/pyproject.toml/package.json are not installed "
            "in the project virtualenv/node_modules, or code imports a package omitted from the "
            "manifest."
        ),
        next_step=(
            "Install missing packages into the project environment, add undeclared imports to "
            "requirements.txt/package.json, and re-run verification inside the sandbox."
        ),
        hypothesis_title="Missing or undeclared package dependency in environment/manifest",
        hypothesis_rationale=(
            "Matched deterministic missing-module, missing-virtualenv-package, or undeclared "
            "import signature."
        ),
        confidence=0.9,
        likelihood="high",
    ),
    SignatureRule(
        signature_id="BROKEN_LOCAL_IMPORT",
        patterns=(
            re.compile(r"broken\s+(?:local|relative)\s+import", re.IGNORECASE),
            re.compile(r"missing imported symbol\(s\)", re.IGNORECASE),
            re.compile(r"unresolved js/ts import\(s\)", re.IGNORECASE),
        ),
        source_types=frozenset({"log", "cli", "otlp", "observation"}),
        what_broke=(
            "Source file references a local module path or imported symbol that does not exist."
        ),
        why=(
            "A local Python or JS/TS module, symbol, or export was moved, renamed, or referenced "
            "with an invalid relative path."
        ),
        next_step=(
            "Inspect the cited file and line number to fix the import path or restore the "
            "missing exported symbol."
        ),
        hypothesis_title="Invalid local module import path or missing exported symbol",
        hypothesis_rationale=(
            "Static cross-file AST/import audit detected an unresolved local workspace import "
            "or symbol."
        ),
        confidence=0.9,
        likelihood="high",
    ),
    SignatureRule(
        signature_id="UNDEFINED_SYMBOL_OR_NAME_ERROR",
        patterns=(
            re.compile(r"undefined symbol reference\(s\)", re.IGNORECASE),
            re.compile(r"undefined name\s+['\"][^'\"]+['\"]", re.IGNORECASE),
            re.compile(r"\bnameerror\b", re.IGNORECASE),
        ),
        source_types=frozenset({"log", "cli", "otlp", "observation"}),
        what_broke=(
            "Code references a variable, helper, or class name that is not defined in scope."
        ),
        why=(
            "A symbol was renamed, deleted, misspelled, or used without being imported or bound "
            "in the enclosing Python scope."
        ),
        next_step=(
            "Inspect the cited file and line number, define or import the missing symbol, and "
            "verify in the sandbox."
        ),
        hypothesis_title="Undefined symbol reference causing potential runtime NameError",
        hypothesis_rationale=(
            "Static Python scope analysis or runtime traceback found an unbound name in scope."
        ),
        confidence=0.9,
        likelihood="high",
    ),
    SignatureRule(
        signature_id="CALL_SIGNATURE_MISMATCH",
        patterns=(
            re.compile(r"cross-file call signature mismatch\(es\)", re.IGNORECASE),
            re.compile(r"unexpected keyword argument", re.IGNORECASE),
            re.compile(r"passes \d+ (?:positional )?arg\(s\) but (?:requires|accepts)", re.I),
        ),
        source_types=frozenset({"log", "cli", "otlp", "observation"}),
        what_broke=(
            "A cross-file function call passes arguments that do not match the target definition."
        ),
        why=(
            "The callee signature changed (added/removed parameters or renamed keywords) while "
            "at least one caller in the codebase still uses the old call shape."
        ),
        next_step=(
            "Align the caller arguments at the cited file and line with the target function "
            "signature and re-run tests in the sandbox."
        ),
        hypothesis_title="Cross-file function call signature or keyword argument mismatch",
        hypothesis_rationale=(
            "Static cross-module AST call-signature check or runtime TypeError detected "
            "incompatible arguments."
        ),
        confidence=0.9,
        likelihood="high",
    ),
    SignatureRule(
        signature_id="STATIC_RUNTIME_BUG",
        patterns=(
            re.compile(r"python static bug pattern\(s\)", re.IGNORECASE),
            re.compile(
                r"mutable default|unreachable statement|duplicate dict key|"
                r"identity comparison|bare 'except:'",
                re.IGNORECASE,
            ),
        ),
        source_types=frozenset({"log", "cli", "otlp", "observation"}),
        what_broke=(
            "Static AST scan found a bug-prone Python construct likely to cause silent state bugs."
        ),
        why=(
            "Code contains shared mutable default arguments, unreachable statements after return/"
            "raise, duplicate dictionary keys, literal `is` comparisons, or bare `except:` blocks."
        ),
        next_step=(
            "Review the flagged file and line number and refactor to safe Python idioms inside "
            "an isolated sandbox patch."
        ),
        hypothesis_title="Bug-prone Python AST pattern (mutable default, unreachable code, etc.)",
        hypothesis_rationale=(
            "Deterministic whole-codebase AST checker matched an unsafe runtime bug pattern."
        ),
        confidence=0.84,
        likelihood="medium",
    ),
    SignatureRule(
        signature_id="SECURITY_ANTI_PATTERN",
        patterns=(
            re.compile(r"(?:js/ts )?security anti-pattern\(s\)", re.IGNORECASE),
            re.compile(
                r"shell=true|unsafe_allow_html|sql injection|unsafe pickle|unsafe yaml\.load|"
                r"dangerouslysetinnerhtml|innerhtml assignment|dynamic code execution",
                re.IGNORECASE,
            ),
        ),
        source_types=frozenset({"log", "cli", "otlp", "observation"}),
        what_broke=(
            "Static security scan identified an unsafe execution, deserialization, or injection "
            "sink."
        ),
        why=(
            "Source code uses `eval`/`exec`, `shell=True`, `pickle`/`yaml.load`, SQL f-string "
            "interpolation, or unescaped HTML/DOM injection sinks."
        ),
        next_step=(
            "Replace the flagged sink with parameterized queries, safe parsers (`yaml.safe_load`, "
            "`json`), list-based subprocess args, or HTML escaping."
        ),
        hypothesis_title="Static security anti-pattern (injection, unsafe exec, or XSS sink)",
        hypothesis_rationale=(
            "Whole-codebase static security analyzer flagged a high-risk code pattern."
        ),
        confidence=0.87,
        likelihood="high",
    ),
    SignatureRule(
        signature_id="CONFIG_OR_CONFLICT_ERROR",
        patterns=(
            re.compile(r"invalid config file\(s\):", re.IGNORECASE),
            re.compile(r"unresolved git merge conflict markers", re.IGNORECASE),
        ),
        source_types=frozenset({"log", "cli", "otlp", "observation"}),
        what_broke=(
            "A JSON/TOML config file failed parsing or files contain Git merge conflict markers."
        ),
        why=(
            "Unresolved `<<<<<<<`/`=======`/`>>>>>>>` markers or malformed config syntax will "
            "break builds, runtime settings loading, or dependency resolution."
        ),
        next_step=(
            "Resolve the merge conflict markers or syntax error in the listed config/source files."
        ),
        hypothesis_title="Malformed JSON/TOML config or unresolved Git merge conflict markers",
        hypothesis_rationale=(
            "Whole-codebase config and text scan detected parse failure or conflict markers."
        ),
        confidence=0.93,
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
        signature_id="PENDING_DB_MIGRATION",
        patterns=(
            re.compile(r"no such table:\s*\S+", re.IGNORECASE),
            re.compile(r"relation\s+['\"]?\w+['\"]?\s+does not exist", re.IGNORECASE),
            re.compile(r"alembic.*(?:not up to date|head|can't locate revision)", re.IGNORECASE),
            re.compile(r"prisma\s+migrate|unapplied migration", re.IGNORECASE),
        ),
        source_types=frozenset({"db_probe", "log", "cli", "otlp"}),
        what_broke=(
            "Application or database query hit a missing table or unapplied schema migration."
        ),
        why=(
            "Database schema is behind the application models because local migrations have not "
            "been applied yet."
        ),
        next_step=(
            "Review migration scripts and apply pending local DB migrations (migrations stay "
            "manual/high-risk per repair policy)."
        ),
        hypothesis_title="Unapplied Alembic/Prisma/SQL schema migration in local database",
        hypothesis_rationale=(
            "Matched missing-table or migration-revision mismatch signature in cited evidence."
        ),
        confidence=0.89,
        likelihood="high",
    ),
    SignatureRule(
        signature_id="MISSING_ENV_VAR",
        patterns=(
            re.compile(r"keyerror:\s*['\"][A-Z][A-Z0-9_]{2,}['\"]", re.IGNORECASE),
            re.compile(r"missing required environment variable", re.IGNORECASE),
            re.compile(r"env(?:ironment)? variable\s+['\"]?\w+['\"]?\s+is not set", re.I),
            re.compile(r"missing environment variable key\(s\)\s+in\s+\.env", re.IGNORECASE),
        ),
        source_types=frozenset({"log", "cli", "otlp"}),
        what_broke="Process failed because a required environment variable is missing or unset.",
        why=(
            "The local `.env` or runtime configuration lacks an expected key referenced at "
            "startup or request handling."
        ),
        next_step=(
            "Compare local `.env` keys against `.env.example` without exposing secrets and set "
            "the missing local configuration key."
        ),
        hypothesis_title="Missing local environment variable in runtime configuration",
        hypothesis_rationale=(
            "Matched missing environment variable / uppercase KeyError pattern in evidence."
        ),
        confidence=0.87,
        likelihood="high",
    ),
    SignatureRule(
        signature_id="CONTAINER_OR_RUNTIME_BIND_ERROR",
        patterns=(
            re.compile(r"cannot connect to the docker daemon", re.IGNORECASE),
            re.compile(r"docker.*daemon.*not running", re.IGNORECASE),
            re.compile(r"driver failed programming external connectivity", re.IGNORECASE),
            re.compile(r"bind:\s*address already in use", re.IGNORECASE),
        ),
        source_types=frozenset({"log", "cli", "process"}),
        what_broke="Local container runtime or service bind failed.",
        why=(
            "Docker Desktop / WSL2 engine is stopped or a container port mapping collides with "
            "an existing local process."
        ),
        next_step=(
            "Verify Docker Desktop engine status and check for host port collisions in local "
            "compose or port monitors."
        ),
        hypothesis_title="Docker daemon unavailability or container port bind collision",
        hypothesis_rationale=(
            "Matched Docker daemon connection error or container bind collision in evidence."
        ),
        confidence=0.88,
        likelihood="high",
    ),
    SignatureRule(
        signature_id="TLS_OR_CORS_LOCAL_ERROR",
        patterns=(
            re.compile(r"certificate_verify_failed|self[- ]signed certificate", re.IGNORECASE),
            re.compile(r"access-control-allow-origin|blocked by cors policy", re.IGNORECASE),
            re.compile(r"\b(err_ssl_|econnreset)\b", re.IGNORECASE),
        ),
        source_types=frozenset({"log", "cli", "otlp", "health_monitoring"}),
        what_broke="Local HTTP/TLS request failed due to certificate trust or CORS origin policy.",
        why=(
            "Loopback frontend/backend origins or local HTTPS certificate verification did not "
            "match configured trust policies."
        ),
        next_step=(
            "Inspect loopback origin allowlists (`127.0.0.1` vs `localhost`) and local TLS/CA "
            "settings."
        ),
        hypothesis_title="Local CORS origin mismatch or TLS certificate verification error",
        hypothesis_rationale=(
            "Matched CORS policy rejection or SSL/TLS verification failure in cited evidence."
        ),
        confidence=0.83,
        likelihood="medium",
    ),
    SignatureRule(
        signature_id="RUNTIME_VERSION_MISMATCH",
        patterns=(
            re.compile(r"unsupported engine|requires python\s*[><=]+", re.IGNORECASE),
            re.compile(r"node\.js\s+v\d+.*required|python\s+3\.\d+.*required", re.IGNORECASE),
            re.compile(r"rustup.*toolchain.*is not installed", re.IGNORECASE),
        ),
        source_types=frozenset({"log", "cli"}),
        what_broke="Active local language runtime version does not satisfy project requirements.",
        why=(
            "The shell or virtual environment is invoking an older/incompatible Python, Node, "
            "or Rust toolchain."
        ),
        next_step=(
            "Check `.python-version`, `pyproject.toml`, or `package.json` engines and activate "
            "the matching local runtime."
        ),
        hypothesis_title="Incompatible local Python/Node/Rust runtime version",
        hypothesis_rationale=(
            "Matched runtime version constraint error in command or startup logs."
        ),
        confidence=0.86,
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

    change_delta_ids = [ev.id for ev in evidence if ev.source_type == "change_delta"]

    for rule in _SIGNATURE_RULES:
        matched_ids = [
            ev.id
            for ev in evidence
            if ev.source_type != "change_delta"
            and any(p.search(ev.content_text) for p in rule.patterns)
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

            supporting_refs = list(matched_ids)
            hypotheses = [
                HypothesisItem(
                    title=redact_text(rule.hypothesis_title),
                    rationale=redact_text(rule.hypothesis_rationale),
                    likelihood=rule.likelihood if not contradicting else "low",
                    evidence_refs=matched_ids,
                )
            ]
            if change_delta_ids:
                supporting_refs.extend(
                    cid for cid in change_delta_ids if cid not in supporting_refs
                )
                delta_sample = next(
                    (ev.content_text for ev in evidence if ev.id == change_delta_ids[0]),
                    "",
                )
                hypotheses.append(
                    HypothesisItem(
                        title="Recent local workspace change correlated with failure",
                        rationale=redact_text(
                            f"Workspace had dirty/changed files when incident occurred: "
                            f"{delta_sample[:240]}"
                        ),
                        likelihood="medium",
                        evidence_refs=[change_delta_ids[0], *matched_ids[:1]],
                    )
                )

            return SignatureMatchResult(
                signature_id=rule.signature_id,
                what_broke=redact_text(rule.what_broke),
                why=redact_text(rule.why),
                next_step=redact_text(rule.next_step),
                confidence=confidence,
                is_uncertain=is_uncertain,
                missing_evidence=missing,
                supporting_evidence_refs=supporting_refs,
                contradicting_evidence_refs=contradicting,
                hypotheses=hypotheses,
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
