"""Whole-codebase read-only static bug, call-signature, JS/TS, config, and security analyzer."""

from __future__ import annotations

import ast
import builtins
import json
import re
import tomllib
from dataclasses import dataclass, field
from fnmatch import fnmatch
from pathlib import Path

from guardian.core.redaction import redact_text
from guardian.modules.monitoring.application.schemas import ResourceStatus
from guardian.modules.monitoring.infrastructure.collectors import (
    CollectedObservation,
    CollectedResource,
    CollectorBatch,
)

_SKIP_DIRS = frozenset(
    {
        ".git",
        ".hg",
        ".svn",
        "node_modules",
        ".venv",
        "venv",
        "env",
        "vemv",
        ".cargo-target",
        "__pycache__",
        "dist",
        "build",
        ".next",
        ".vite",
        ".pytest_cache",
        ".mypy_cache",
        ".ruff_cache",
    }
)
_MAX_SCAN_FILES = 250
_MAX_FILE_BYTES = 262_144
_PYTHON_BUILTINS: frozenset[str] = frozenset(dir(builtins)) | frozenset(
    {"__name__", "__file__", "__doc__", "__package__", "__spec__", "__annotations__"}
)

_CONFLICT_MARKER_RE = re.compile(r"^(?:<{7}\s|={7}$|>{7}\s)", re.MULTILINE)
_JS_IMPORT_RE = re.compile(
    r"""(?:import\s+(?:[^'"]+\s+from\s+)?|export\s+[^'"]*\s+from\s+|require\()\s*['"](\.[^'"]+)['"]""",
    re.MULTILINE,
)
_JS_DANGEROUS_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\beval\s*\("), "Dynamic eval() execution risk"),
    (re.compile(r"\bnew\s+Function\s*\("), "Dynamic Function() constructor execution risk"),
    (re.compile(r"dangerouslySetInnerHTML"), "Raw HTML injection via dangerouslySetInnerHTML"),
    (re.compile(r"\.innerHTML\s*="), "Potential DOM XSS via direct innerHTML assignment"),
)
_JS_EXTENSIONS = (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs")
_SQL_METHODS = frozenset({"execute", "executemany", "executescript"})


@dataclass(frozen=True, slots=True)
class FuncSignature:
    """Static parameter signature of an undecorated top-level Python function."""

    min_pos: int
    max_pos: int | None
    kw_names: frozenset[str]
    has_varkw: bool


@dataclass(slots=True)
class ParsedPythonModule:
    """AST metadata collected for one workspace Python file."""

    rel_path: str
    module_name: str
    tree: ast.Module
    exports: set[str] = field(default_factory=set)
    signatures: dict[str, FuncSignature] = field(default_factory=dict)
    has_star_import: bool = False
    star_sources: list[str] = field(default_factory=list)


def _is_ignored(rel_posix: str, ignored_globs: list[str]) -> bool:
    for pat in ignored_globs:
        cleaned = pat.rstrip("/")
        if fnmatch(rel_posix, pat) or fnmatch(rel_posix, cleaned):
            return True
        if cleaned.endswith("/**") and rel_posix.split("/", 1)[0] == cleaned[:-3]:
            return True
    return False


def _rel_to_module_name(rel_posix: str) -> str:
    no_ext = rel_posix[:-3] if rel_posix.endswith(".py") else rel_posix
    if no_ext.endswith("/__init__"):
        no_ext = no_ext[:-9]
    elif no_ext == "__init__":
        return ""
    return no_ext.replace("/", ".")


def _collect_workspace_files(
    project_root: Path,
    ignored_globs: list[str],
) -> dict[str, list[Path]]:
    buckets: dict[str, list[Path]] = {"py": [], "js": [], "config": [], "all_text": []}
    total = 0

    def _walk(directory: Path, depth: int) -> None:
        nonlocal total
        if total >= _MAX_SCAN_FILES or depth > 6:
            return
        try:
            entries = sorted(directory.iterdir())
        except OSError:
            return
        for entry in entries:
            if total >= _MAX_SCAN_FILES:
                return
            if entry.is_symlink():
                continue
            if entry.is_dir():
                if entry.name in _SKIP_DIRS or (entry / "pyvenv.cfg").is_file():
                    continue
                rel_dir = entry.relative_to(project_root).as_posix()
                if _is_ignored(rel_dir, ignored_globs):
                    continue
                _walk(entry, depth + 1)
                continue
            if not entry.is_file():
                continue
            rel = entry.relative_to(project_root).as_posix()
            if _is_ignored(rel, ignored_globs):
                continue
            suf = entry.suffix.lower()
            if suf == ".py":
                buckets["py"].append(entry)
                buckets["all_text"].append(entry)
                total += 1
            elif suf in _JS_EXTENSIONS:
                buckets["js"].append(entry)
                buckets["all_text"].append(entry)
                total += 1
            elif suf in {".json", ".toml"}:
                buckets["config"].append(entry)
                buckets["all_text"].append(entry)
                total += 1
            elif suf in {".yaml", ".yml", ".md", ".txt"}:
                buckets["all_text"].append(entry)
                total += 1

    _walk(project_root, 0)
    return buckets


def _extract_target_names(node: ast.AST, out: set[str]) -> None:
    if isinstance(node, ast.Name):
        out.add(node.id)
    elif isinstance(node, (ast.Tuple, ast.List)):
        for elt in node.elts:
            _extract_target_names(elt, out)
    elif isinstance(node, ast.Starred):
        _extract_target_names(node.value, out)


def _extract_pattern_names(pattern: ast.pattern, out: set[str]) -> None:
    if isinstance(pattern, ast.MatchAs):
        if pattern.name:
            out.add(pattern.name)
        if pattern.pattern is not None:
            _extract_pattern_names(pattern.pattern, out)
    elif isinstance(pattern, ast.MatchStar) and pattern.name:
        out.add(pattern.name)
    elif isinstance(pattern, ast.MatchMapping):
        if pattern.rest:
            out.add(pattern.rest)
        for p in pattern.patterns:
            _extract_pattern_names(p, out)
    elif isinstance(pattern, ast.MatchSequence):
        for p in pattern.patterns:
            _extract_pattern_names(p, out)
    elif isinstance(pattern, ast.MatchClass):
        for p in pattern.patterns:
            _extract_pattern_names(p, out)
        for p in pattern.kwd_patterns:
            _extract_pattern_names(p, out)
    elif isinstance(pattern, ast.MatchOr):
        for p in pattern.patterns:
            _extract_pattern_names(p, out)


def _collect_scope_bindings(stmts: list[ast.stmt]) -> set[str]:
    """Collect variables bound anywhere in the current lexical scope (Python semantics)."""
    bound: set[str] = set()

    def _visit_stmt_block(node: ast.AST) -> None:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            bound.add(node.name)
            return
        if isinstance(node, ast.ClassDef):
            bound.add(node.name)
            return
        if isinstance(node, ast.Import):
            for alias in node.names:
                bound.add(alias.asname or alias.name.split(".", 1)[0])
            return
        if isinstance(node, ast.ImportFrom):
            for alias in node.names:
                if alias.name != "*":
                    bound.add(alias.asname or alias.name)
            return
        if isinstance(node, ast.Assign):
            for tgt in node.targets:
                _extract_target_names(tgt, bound)
        elif isinstance(node, (ast.AnnAssign, ast.AugAssign, ast.For, ast.AsyncFor)):
            _extract_target_names(node.target, bound)
        elif isinstance(node, (ast.With, ast.AsyncWith)):
            for item in node.items:
                if item.optional_vars is not None:
                    _extract_target_names(item.optional_vars, bound)
        elif isinstance(node, ast.ExceptHandler) and node.name:
            bound.add(node.name)
        elif isinstance(node, (ast.Global, ast.Nonlocal)):
            bound.update(node.names)
        elif isinstance(node, ast.NamedExpr):
            bound.add(node.target.id)
        elif isinstance(node, ast.Match):
            for case in node.cases:
                _extract_pattern_names(case.pattern, bound)

        for child in ast.iter_child_nodes(node):
            _visit_stmt_block(child)

    for st in stmts:
        _visit_stmt_block(st)
    return bound


def _find_undefined_names(
    tree: ast.Module,
    *,
    rel_path: str,
    extra_star_globals: set[str],
) -> list[str]:
    """Find Load references to identifiers unbound in any enclosing scope."""
    findings: list[str] = []
    seen_keys: set[tuple[int, str]] = set()
    has_future_annotations = any(
        isinstance(st, ast.ImportFrom)
        and st.module == "__future__"
        and any(a.name == "annotations" for a in st.names)
        for st in tree.body
    )

    def _check_expr(expr: ast.AST, scopes: list[set[str]]) -> None:
        if isinstance(expr, ast.Name) and isinstance(expr.ctx, ast.Load):
            if expr.id not in _PYTHON_BUILTINS and not any(expr.id in sc for sc in scopes):
                key = (int(expr.lineno), expr.id)
                if key not in seen_keys:
                    seen_keys.add(key)
                    findings.append(
                        f"{rel_path}:{expr.lineno}: undefined name '{expr.id}' (NameError risk)"
                    )
            return
        if isinstance(expr, ast.Lambda):
            l_scope: set[str] = set()
            for arg in (
                *expr.args.posonlyargs,
                *expr.args.args,
                *expr.args.kwonlyargs,
            ):
                l_scope.add(arg.arg)
            if expr.args.vararg:
                l_scope.add(expr.args.vararg.arg)
            if expr.args.kwarg:
                l_scope.add(expr.args.kwarg.arg)
            for d in [*expr.args.defaults, *expr.args.kw_defaults]:
                if d is not None:
                    _check_expr(d, scopes)
            _check_expr(expr.body, [*scopes, l_scope])
            return
        if isinstance(expr, (ast.ListComp, ast.SetComp, ast.GeneratorExp, ast.DictComp)):
            comp_scope: set[str] = set()
            for gen in expr.generators:
                _check_expr(gen.iter, [*scopes, comp_scope])
                _extract_target_names(gen.target, comp_scope)
                for cond in gen.ifs:
                    _check_expr(cond, [*scopes, comp_scope])
            if isinstance(expr, ast.DictComp):
                _check_expr(expr.key, [*scopes, comp_scope])
                _check_expr(expr.value, [*scopes, comp_scope])
            else:
                _check_expr(expr.elt, [*scopes, comp_scope])
            return
        if isinstance(expr, ast.NamedExpr):
            _check_expr(expr.value, scopes)
            scopes[-1].add(expr.target.id)
            return
        for child in ast.iter_child_nodes(expr):
            _check_expr(child, scopes)

    def _walk_block(stmts: list[ast.stmt], scopes: list[set[str]]) -> None:
        for st in stmts:
            if isinstance(st, (ast.FunctionDef, ast.AsyncFunctionDef)):
                for dec in st.decorator_list:
                    _check_expr(dec, scopes)
                for d in [*st.args.defaults, *st.args.kw_defaults]:
                    if d is not None:
                        _check_expr(d, scopes)
                if not has_future_annotations:
                    for arg in (
                        *st.args.posonlyargs,
                        *st.args.args,
                        *st.args.kwonlyargs,
                        st.args.vararg,
                        st.args.kwarg,
                    ):
                        if arg is not None and arg.annotation is not None:
                            _check_expr(arg.annotation, scopes)
                    if st.returns is not None:
                        _check_expr(st.returns, scopes)
                fn_scope = _collect_scope_bindings(st.body)
                for arg in (*st.args.posonlyargs, *st.args.args, *st.args.kwonlyargs):
                    fn_scope.add(arg.arg)
                if st.args.vararg:
                    fn_scope.add(st.args.vararg.arg)
                if st.args.kwarg:
                    fn_scope.add(st.args.kwarg.arg)
                _walk_block(st.body, [*scopes, fn_scope])
            elif isinstance(st, ast.ClassDef):
                for dec in st.decorator_list:
                    _check_expr(dec, scopes)
                for base in st.bases:
                    _check_expr(base, scopes)
                for kw in st.keywords:
                    _check_expr(kw.value, scopes)
                cls_scope = _collect_scope_bindings(st.body)
                # Class body methods do not resolve enclosing class attributes directly,
                # so pass enclosing scopes without cls_scope into inner functions; for
                # class-level statements, include cls_scope.
                _walk_block(st.body, [*scopes, cls_scope])
            elif isinstance(st, ast.If):
                # Skip `if TYPE_CHECKING:` blocks to avoid type-only import false positives.
                is_tc = isinstance(st.test, ast.Name) and st.test.id == "TYPE_CHECKING"
                _check_expr(st.test, scopes)
                if not is_tc:
                    _walk_block(st.body, scopes)
                _walk_block(st.orelse, scopes)
            elif isinstance(st, (ast.For, ast.AsyncFor)):
                _check_expr(st.iter, scopes)
                _walk_block(st.body, scopes)
                _walk_block(st.orelse, scopes)
            elif isinstance(st, ast.While):
                _check_expr(st.test, scopes)
                _walk_block(st.body, scopes)
                _walk_block(st.orelse, scopes)
            elif isinstance(st, (ast.With, ast.AsyncWith)):
                for item in st.items:
                    _check_expr(item.context_expr, scopes)
                _walk_block(st.body, scopes)
            elif isinstance(st, ast.Try):
                _walk_block(st.body, scopes)
                for handler in st.handlers:
                    if handler.type is not None:
                        _check_expr(handler.type, scopes)
                    _walk_block(handler.body, scopes)
                _walk_block(st.orelse, scopes)
                _walk_block(st.finalbody, scopes)
            elif isinstance(st, ast.AnnAssign):
                if st.value is not None:
                    _check_expr(st.value, scopes)
                if not has_future_annotations:
                    _check_expr(st.annotation, scopes)
            elif isinstance(st, (ast.Import, ast.ImportFrom, ast.Global, ast.Nonlocal)):
                continue
            else:
                for child in ast.iter_child_nodes(st):
                    _check_expr(child, scopes)

    mod_scope = _collect_scope_bindings(tree.body) | extra_star_globals
    _walk_block(tree.body, [mod_scope])
    return findings


def _inspect_python_bug_and_security_patterns(
    tree: ast.Module,
    *,
    rel_path: str,
) -> tuple[list[str], list[str]]:
    """Return (runtime_bug_findings, security_findings) for one Python AST."""
    bugs: list[str] = []
    security: list[str] = []

    def _check_unreachable(stmts: list[ast.stmt]) -> None:
        terminated = False
        for st in stmts:
            if terminated:
                bugs.append(
                    f"{rel_path}:{st.lineno}: unreachable statement after return/raise/break"
                )
                break
            if isinstance(st, (ast.Return, ast.Raise, ast.Break, ast.Continue)):
                terminated = True

    def _walk_blocks(stmts: list[ast.stmt]) -> None:
        _check_unreachable(stmts)
        for st in stmts:
            for attr in ("body", "orelse", "finalbody"):
                sub = getattr(st, attr, None)
                if isinstance(sub, list) and sub and isinstance(sub[0], ast.stmt):
                    _walk_blocks(sub)
            if isinstance(st, ast.Try):
                for h in st.handlers:
                    _walk_blocks(h.body)

    _walk_blocks(tree.body)

    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for default in [*node.args.defaults, *node.args.kw_defaults]:
                if isinstance(default, (ast.List, ast.Dict, ast.Set)):
                    bugs.append(
                        f"{rel_path}:{node.lineno}: mutable default argument in '{node.name}()'"
                    )
        elif isinstance(node, ast.Dict):
            seen_lit: set[object] = set()
            for k in node.keys:
                if isinstance(k, ast.Constant) and isinstance(k.value, (str, int, float, bool)):
                    if k.value in seen_lit:
                        bugs.append(f"{rel_path}:{node.lineno}: duplicate dict key {k.value!r}")
                    seen_lit.add(k.value)
        elif isinstance(node, ast.Compare):
            for op, comp in zip(node.ops, node.comparators, strict=False):
                if (
                    isinstance(op, (ast.Is, ast.IsNot))
                    and isinstance(comp, ast.Constant)
                    and isinstance(comp.value, (str, int, float))
                    and not isinstance(comp.value, bool)
                ):
                    bugs.append(
                        f"{rel_path}:{node.lineno}: literal identity comparison "
                        f"('is' with {comp.value!r})"
                    )
        elif isinstance(node, ast.ExceptHandler) and node.type is None:
            bugs.append(f"{rel_path}:{node.lineno}: bare 'except:' catches SystemExit/Interrupt")
        elif isinstance(node, ast.Call):
            fn_name = ""
            if isinstance(node.func, ast.Name):
                fn_name = node.func.id
            elif isinstance(node.func, ast.Attribute):
                fn_name = node.func.attr

            if fn_name in {"eval", "exec"}:
                security.append(
                    f"{rel_path}:{node.lineno}: dangerous dynamic code call '{fn_name}()'"
                )
            elif (
                isinstance(node.func, ast.Attribute)
                and isinstance(node.func.value, ast.Name)
                and node.func.value.id == "pickle"
                and node.func.attr in {"load", "loads"}
            ):
                security.append(
                    f"{rel_path}:{node.lineno}: unsafe pickle deserialization "
                    f"('pickle.{node.func.attr}')"
                )
            elif (
                isinstance(node.func, ast.Attribute)
                and isinstance(node.func.value, ast.Name)
                and node.func.value.id == "yaml"
                and node.func.attr == "load"
            ):
                has_safe = any(kw.arg == "Loader" for kw in node.keywords)
                if not has_safe:
                    security.append(
                        f"{rel_path}:{node.lineno}: unsafe yaml.load() without SafeLoader"
                    )
            elif (
                isinstance(node.func, ast.Attribute)
                and isinstance(node.func.value, ast.Name)
                and node.func.value.id == "subprocess"
                and any(
                    kw.arg == "shell"
                    and isinstance(kw.value, ast.Constant)
                    and kw.value.value is True
                    for kw in node.keywords
                )
            ):
                security.append(
                    f"{rel_path}:{node.lineno}: subprocess.{node.func.attr}(..., shell=True)"
                )
            elif fn_name in _SQL_METHODS and node.args:
                arg0 = node.args[0]
                if isinstance(arg0, ast.JoinedStr) or (
                    isinstance(arg0, ast.BinOp) and isinstance(arg0.op, (ast.Add, ast.Mod))
                ):
                    security.append(
                        f"{rel_path}:{node.lineno}: potential SQL injection via interpolated "
                        f"query in {fn_name}()"
                    )
            elif (
                any(
                    kw.arg == "unsafe_allow_html"
                    and isinstance(kw.value, ast.Constant)
                    and kw.value.value is True
                    for kw in node.keywords
                )
                and node.args
                and isinstance(node.args[0], ast.JoinedStr)
            ):
                security.append(
                    f"{rel_path}:{node.lineno}: unescaped f-string HTML with "
                    "unsafe_allow_html=True (XSS risk)"
                )
    return bugs, security


def _build_signature(node: ast.FunctionDef | ast.AsyncFunctionDef) -> FuncSignature:
    pos_args = [*node.args.posonlyargs, *node.args.args]
    min_pos = max(0, len(pos_args) - len(node.args.defaults))
    max_pos = None if node.args.vararg is not None else len(pos_args)
    kw_names = frozenset(a.arg for a in [*node.args.args, *node.args.kwonlyargs])
    return FuncSignature(
        min_pos=min_pos,
        max_pos=max_pos,
        kw_names=kw_names,
        has_varkw=node.args.kwarg is not None,
    )


def _analyze_python_codebase(
    project_root: Path,
    py_files: list[Path],
    batch: CollectorBatch,
) -> None:
    if not py_files:
        return

    parsed_modules: dict[str, ParsedPythonModule] = {}
    for py_file in py_files:
        try:
            if py_file.stat().st_size > _MAX_FILE_BYTES:
                continue
            src = py_file.read_text(encoding="utf-8", errors="replace")
            tree = ast.parse(src, filename=py_file.name)
        except (OSError, SyntaxError):
            continue

        rel = py_file.relative_to(project_root).as_posix()
        mod_name = _rel_to_module_name(rel)
        mod = ParsedPythonModule(rel_path=rel, module_name=mod_name, tree=tree)
        for st in tree.body:
            if isinstance(st, (ast.FunctionDef, ast.AsyncFunctionDef)):
                mod.exports.add(st.name)
                if not st.decorator_list:
                    mod.signatures[st.name] = _build_signature(st)
            elif isinstance(st, ast.ClassDef):
                mod.exports.add(st.name)
            elif isinstance(st, ast.Assign):
                for tgt in st.targets:
                    _extract_target_names(tgt, mod.exports)
            elif isinstance(st, ast.AnnAssign):
                _extract_target_names(st.target, mod.exports)
            elif isinstance(st, ast.Import):
                for alias in st.names:
                    mod.exports.add(alias.asname or alias.name.split(".", 1)[0])
            elif isinstance(st, ast.ImportFrom):
                if any(a.name == "*" for a in st.names):
                    mod.has_star_import = True
                    if st.module:
                        mod.star_sources.append(st.module)
                else:
                    for alias in st.names:
                        mod.exports.add(alias.asname or alias.name)
        parsed_modules[mod_name] = mod

    broken_symbols: list[str] = []
    call_mismatches: list[str] = []
    undefined_names: list[str] = []
    runtime_bugs: list[str] = []
    security_risks: list[str] = []

    for mod in parsed_modules.values():
        imported_sigs: dict[str, FuncSignature] = {}
        extra_star_globals: set[str] = set()
        unresolved_star = False

        for st in mod.tree.body:
            if isinstance(st, ast.ImportFrom) and st.module and st.level == 0:
                target_mod = parsed_modules.get(st.module)
                if any(a.name == "*" for a in st.names):
                    if target_mod is not None and not target_mod.has_star_import:
                        extra_star_globals.update(target_mod.exports)
                    else:
                        unresolved_star = True
                    continue
                if target_mod is not None and not target_mod.has_star_import:
                    for alias in st.names:
                        sub_mod_name = f"{st.module}.{alias.name}"
                        if (
                            alias.name not in target_mod.exports
                            and sub_mod_name not in parsed_modules
                        ):
                            broken_symbols.append(
                                f"{mod.rel_path}:{st.lineno}: symbol '{alias.name}' not found in "
                                f"local module '{st.module}'"
                            )
                        elif alias.name in target_mod.signatures:
                            imported_sigs[alias.asname or alias.name] = target_mod.signatures[
                                alias.name
                            ]

        for node in ast.walk(mod.tree):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id in imported_sigs
            ):
                sig = imported_sigs[node.func.id]
                has_star_arg = any(isinstance(a, ast.Starred) for a in node.args)
                has_kw_star = any(kw.arg is None for kw in node.keywords)
                if not has_star_arg and not has_kw_star:
                    pos_count = len(node.args)
                    kw_count = sum(1 for kw in node.keywords if kw.arg in sig.kw_names)
                    total_supplied = pos_count + kw_count
                    if total_supplied < sig.min_pos:
                        call_mismatches.append(
                            f"{mod.rel_path}:{node.lineno}: call '{node.func.id}()' passes "
                            f"{total_supplied} arg(s) but requires at least {sig.min_pos}"
                        )
                    elif sig.max_pos is not None and pos_count > sig.max_pos:
                        call_mismatches.append(
                            f"{mod.rel_path}:{node.lineno}: call '{node.func.id}()' passes "
                            f"{pos_count} positional arg(s) but accepts at most {sig.max_pos}"
                        )
                    if not sig.has_varkw:
                        bad_kws = [
                            kw.arg
                            for kw in node.keywords
                            if kw.arg is not None and kw.arg not in sig.kw_names
                        ]
                        if bad_kws:
                            call_mismatches.append(
                                f"{mod.rel_path}:{node.lineno}: call '{node.func.id}()' got "
                                f"unexpected keyword argument '{bad_kws[0]}'"
                            )

        if not unresolved_star:
            undefined_names.extend(
                _find_undefined_names(
                    mod.tree,
                    rel_path=mod.rel_path,
                    extra_star_globals=extra_star_globals,
                )
            )
        bugs_found, sec_found = _inspect_python_bug_and_security_patterns(
            mod.tree,
            rel_path=mod.rel_path,
        )
        runtime_bugs.extend(bugs_found)
        security_risks.extend(sec_found)

    if broken_symbols:
        batch.observations.append(
            CollectedObservation(
                collector="static_code_analysis",
                severity="error",
                signal_key="static.broken_symbol_import",
                summary=redact_text(f"Missing imported symbol(s): {'; '.join(broken_symbols[:4])}"),
                metrics={"findings": broken_symbols[:15]},
            )
        )
    if call_mismatches:
        batch.observations.append(
            CollectedObservation(
                collector="static_code_analysis",
                severity="error",
                signal_key="static.call_signature_mismatch",
                summary=redact_text(
                    f"Cross-file call signature mismatch(es): {'; '.join(call_mismatches[:4])}"
                ),
                metrics={"findings": call_mismatches[:15]},
            )
        )
    if undefined_names:
        batch.observations.append(
            CollectedObservation(
                collector="static_code_analysis",
                severity="error",
                signal_key="static.undefined_name",
                summary=redact_text(
                    f"Undefined symbol reference(s): {'; '.join(undefined_names[:4])}"
                ),
                metrics={"findings": undefined_names[:20]},
            )
        )
    if runtime_bugs:
        batch.observations.append(
            CollectedObservation(
                collector="static_code_analysis",
                severity="warning",
                signal_key="static.runtime_bug_pattern",
                summary=redact_text(f"Python static bug pattern(s): {'; '.join(runtime_bugs[:4])}"),
                metrics={"findings": runtime_bugs[:20]},
            )
        )
    if security_risks:
        batch.observations.append(
            CollectedObservation(
                collector="static_code_analysis",
                severity="warning",
                signal_key="security.static_anti_pattern",
                summary=redact_text(f"Security anti-pattern(s): {'; '.join(security_risks[:4])}"),
                metrics={"findings": security_risks[:20]},
            )
        )


def _analyze_js_codebase(
    project_root: Path,
    js_files: list[Path],
    batch: CollectorBatch,
) -> None:
    if not js_files:
        return
    broken_js_imports: list[str] = []
    js_security: list[str] = []

    for js_file in js_files:
        try:
            if js_file.stat().st_size > _MAX_FILE_BYTES:
                continue
            text = js_file.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        rel = js_file.relative_to(project_root).as_posix()

        for match in _JS_IMPORT_RE.finditer(text):
            spec = match.group(1)
            # Strip TypeScript ESM .js/.jsx suffix if source uses .ts/.tsx
            raw_target = (js_file.parent / spec).resolve()
            candidates = [raw_target]
            if spec.endswith(".js"):
                candidates.append(raw_target.with_suffix(".ts"))
                candidates.append(raw_target.with_suffix(".tsx"))
            for ext in _JS_EXTENSIONS:
                candidates.append(Path(f"{raw_target}{ext}"))
                candidates.append(raw_target / f"index{ext}")
            if not any(c.is_file() for c in candidates):
                line_no = text[: match.start()].count("\n") + 1
                broken_js_imports.append(f"{rel}:{line_no}: unresolved import '{spec}'")

        for pat, desc in _JS_DANGEROUS_PATTERNS:
            for m in pat.finditer(text):
                line_no = text[: m.start()].count("\n") + 1
                js_security.append(f"{rel}:{line_no}: {desc}")

    if broken_js_imports:
        batch.observations.append(
            CollectedObservation(
                collector="static_code_analysis",
                severity="error",
                signal_key="static.js_broken_import",
                summary=redact_text(
                    f"Unresolved JS/TS import(s): {'; '.join(broken_js_imports[:4])}"
                ),
                metrics={"findings": broken_js_imports[:15]},
            )
        )
    if js_security:
        batch.observations.append(
            CollectedObservation(
                collector="static_code_analysis",
                severity="warning",
                signal_key="security.js_anti_pattern",
                summary=redact_text(
                    f"JS/TS security anti-pattern(s): {'; '.join(js_security[:4])}"
                ),
                metrics={"findings": js_security[:15]},
            )
        )

    js_status: ResourceStatus = (
        "error" if broken_js_imports else ("degraded" if js_security else "healthy")
    )
    batch.resources.append(
        CollectedResource(
            resource_type="js_code_health",
            target=f"js/ts ({len(js_files)} files)",
            status=js_status,
            details={
                "files_scanned": len(js_files),
                "broken_imports": len(broken_js_imports),
                "security_findings": len(js_security),
            },
        )
    )


def _analyze_configs_and_conflicts(
    project_root: Path,
    config_files: list[Path],
    all_text_files: list[Path],
    batch: CollectorBatch,
) -> None:
    config_errors: list[str] = []
    for cfg in config_files:
        try:
            if cfg.stat().st_size > _MAX_FILE_BYTES:
                continue
            raw = cfg.read_text(encoding="utf-8", errors="replace")
            rel = cfg.relative_to(project_root).as_posix()
            if cfg.suffix.lower() == ".json":
                # Skip tsconfig.json if it contains JSONC comments (`//` or `/*`).
                if cfg.name.startswith("tsconfig") and ("//" in raw or "/*" in raw):
                    continue
                json.loads(raw)
            elif cfg.suffix.lower() == ".toml":
                tomllib.loads(raw)
        except (OSError, json.JSONDecodeError, tomllib.TOMLDecodeError, UnicodeDecodeError) as exc:
            rel = cfg.relative_to(project_root).as_posix()
            config_errors.append(f"{rel}: {redact_text(str(exc))}")

    conflict_files: list[str] = []
    for txt_file in all_text_files:
        try:
            if txt_file.stat().st_size > _MAX_FILE_BYTES:
                continue
            content = txt_file.read_text(encoding="utf-8", errors="replace")
            if _CONFLICT_MARKER_RE.search(content):
                conflict_files.append(txt_file.relative_to(project_root).as_posix())
        except OSError:
            continue

    if config_errors:
        batch.observations.append(
            CollectedObservation(
                collector="static_code_analysis",
                severity="error",
                signal_key="static.config_parse_error",
                summary=redact_text(f"Invalid config file(s): {'; '.join(config_errors[:3])}"),
                metrics={"errors": config_errors[:10]},
            )
        )
    if conflict_files:
        batch.observations.append(
            CollectedObservation(
                collector="static_code_analysis",
                severity="error",
                signal_key="static.merge_conflict_markers",
                summary=(
                    f"Unresolved Git merge conflict markers in: {', '.join(conflict_files[:5])}"
                ),
                metrics={"files": conflict_files[:15]},
            )
        )
    if config_files or conflict_files:
        has_err = bool(config_errors or conflict_files)
        batch.resources.append(
            CollectedResource(
                resource_type="config_health",
                target=f"configs ({len(config_files)} files)",
                status="error" if has_err else "healthy",
                details={
                    "config_files_checked": len(config_files),
                    "config_errors": len(config_errors),
                    "merge_conflict_files": len(conflict_files),
                },
            )
        )


def collect_whole_codebase_static_analysis(
    project_root: Path,
    *,
    ignored_paths: list[str] | None = None,
) -> CollectorBatch:
    """Analyze the entire workspace (Python, JS/TS, configs, conflicts, security) read-only."""
    batch = CollectorBatch()
    if not project_root.is_dir():
        return batch
    buckets = _collect_workspace_files(project_root, ignored_paths or [])
    _analyze_python_codebase(project_root, buckets["py"], batch)
    _analyze_js_codebase(project_root, buckets["js"], batch)
    _analyze_configs_and_conflicts(project_root, buckets["config"], buckets["all_text"], batch)
    return batch
