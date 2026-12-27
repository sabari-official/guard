"""AST and structural scope slicing for bounded, privacy-preserving AI context."""

from __future__ import annotations

import ast
import re
from dataclasses import dataclass
from pathlib import Path

_PY_TRACE_RE = re.compile(r'File "([^"]+)", line (\d+)')
_COLON_LINE_RE = re.compile(
    r"([A-Za-z0-9_./\\-]+\.(?:py|ts|tsx|js|jsx|rs|go|java|cs)):(\d+)(?::\d+)?",
    re.IGNORECASE,
)
_SYMBOL_MENTION_RE = re.compile(r"\b(?:name|function|method|class|symbol)\s+'([A-Za-z_]\w*)'")
_BRACE_DECL_RE = re.compile(
    r"^\s*(?:export\s+)?(?:async\s+)?(?:function|class|interface|type|const|fn|pub\s+fn|func|def)\s+([A-Za-z_]\w*)"
)


@dataclass(frozen=True, slots=True)
class SourceSliceResult:
    """Focused, symbol-aware source excerpt bounded to a small line budget."""

    rel_path: str
    symbol_map: str
    lines: list[tuple[int, str]]


def extract_stack_frame_targets(
    text: str,
    *,
    project_root: Path,
) -> dict[str, int]:
    """Extract normalized project-relative file -> failing line number hints from evidence."""
    targets: dict[str, int] = {}
    root_resolved = project_root.resolve()

    def _normalize(raw_path: str, line_no: int) -> None:
        cleaned = raw_path.strip().replace("\\", "/")
        candidate = Path(raw_path)
        if candidate.is_absolute():
            try:
                rel = candidate.resolve().relative_to(root_resolved).as_posix()
                targets.setdefault(rel, line_no)
                return
            except ValueError:
                # Try suffix matching if path came from container `/workspace/...`
                marker = "/workspace/"
                if marker in cleaned:
                    rel = cleaned.split(marker, 1)[1].lstrip("/")
                    targets.setdefault(rel, line_no)
                return
        rel = cleaned.lstrip("./")
        if rel:
            targets.setdefault(rel, line_no)

    for match in _PY_TRACE_RE.finditer(text):
        _normalize(match.group(1), int(match.group(2)))
    for match in _COLON_LINE_RE.finditer(text):
        _normalize(match.group(1), int(match.group(2)))
    return targets


def extract_mentioned_symbols(text: str) -> list[str]:
    """Extract likely symbol names referenced in exception messages."""
    found: list[str] = []
    for match in _SYMBOL_MENTION_RE.finditer(text):
        sym = match.group(1)
        if sym not in found:
            found.append(sym)
    return found[:8]


def _slice_python_ast(
    source_text: str,
    *,
    rel_path: str,
    target_line: int | None,
    mentioned_symbols: list[str],
    max_lines: int,
) -> SourceSliceResult | None:
    try:
        tree = ast.parse(source_text)
    except SyntaxError:
        return None

    all_lines = source_text.splitlines()
    symbols: list[tuple[str, int, int]] = []
    import_lines: list[tuple[int, str]] = []

    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            end_ln = int(getattr(node, "end_lineno", node.lineno) or node.lineno)
            symbols.append((node.name, int(node.lineno), end_ln))

    for node in tree.body:
        if isinstance(node, (ast.Import, ast.ImportFrom)) and len(import_lines) < 4:
            ln = int(node.lineno)
            if 1 <= ln <= len(all_lines):
                import_lines.append((ln, all_lines[ln - 1]))

    symbols.sort(key=lambda item: (item[1], -(item[2] - item[1])))

    chosen_span: tuple[int, int] | None = None
    target_symbol: tuple[str, int, int] | None = None
    if target_line is not None:
        enclosing = [s for s in symbols if s[1] <= target_line <= s[2]]
        if enclosing:
            # Pick innermost enclosing function/method/class.
            innermost = min(enclosing, key=lambda s: s[2] - s[1])
            target_symbol = innermost
            chosen_span = (innermost[1], innermost[2])
        else:
            start = max(1, target_line - max_lines // 2)
            end = min(len(all_lines), start + max_lines - 1)
            chosen_span = (start, end)
    elif mentioned_symbols:
        for sym in mentioned_symbols:
            matched = next((s for s in symbols if s[0] == sym), None)
            if matched is not None:
                target_symbol = matched
                chosen_span = (matched[1], matched[2])
                break

    ordered_for_summary = list(symbols[:8])
    if target_symbol is not None and target_symbol not in ordered_for_summary:
        ordered_for_summary = [target_symbol, *ordered_for_summary[:7]]
    sym_summary = ", ".join(f"{name}({start}-{end})" for name, start, end in ordered_for_summary)

    if chosen_span is None:
        if symbols:
            chosen_span = (symbols[0][1], min(len(all_lines), symbols[0][1] + max_lines - 1))
        else:
            chosen_span = (1, min(len(all_lines), max_lines))

    start_ln, end_ln = chosen_span
    if end_ln - start_ln + 1 > max_lines:
        if target_line is not None and start_ln <= target_line <= end_ln:
            half = max_lines // 2
            start_ln = max(start_ln, target_line - half)
            end_ln = min(end_ln, start_ln + max_lines - 1)
        else:
            end_ln = start_ln + max_lines - 1

    picked: list[tuple[int, str]] = []
    seen_ln: set[int] = set()
    for ln, txt in import_lines:
        if ln < start_ln:
            picked.append((ln, txt))
            seen_ln.add(ln)
    for ln in range(start_ln, min(end_ln, len(all_lines)) + 1):
        if ln not in seen_ln:
            picked.append((ln, all_lines[ln - 1]))
            seen_ln.add(ln)
        if len(picked) >= max_lines:
            break

    return SourceSliceResult(
        rel_path=rel_path,
        symbol_map=sym_summary or "module-level",
        lines=picked[:max_lines],
    )


def _slice_structural_lines(
    source_text: str,
    *,
    rel_path: str,
    target_line: int | None,
    mentioned_symbols: list[str],
    max_lines: int,
) -> SourceSliceResult:
    all_lines = source_text.splitlines()
    symbols: list[tuple[str, int]] = []
    for idx, line in enumerate(all_lines, start=1):
        m = _BRACE_DECL_RE.match(line)
        if m:
            symbols.append((m.group(1), idx))

    sym_summary = ", ".join(f"{name}@L{ln}" for name, ln in symbols[:8])
    anchor_line = target_line
    if anchor_line is None and mentioned_symbols:
        for sym in mentioned_symbols:
            match = next((ln for name, ln in symbols if name == sym), None)
            if match is not None:
                anchor_line = match
                break

    if anchor_line is not None and all_lines:
        # Snap start to nearest preceding declaration if close, else centered window.
        preceding = [ln for _name, ln in symbols if ln <= anchor_line and anchor_line - ln <= 20]
        start_ln = preceding[-1] if preceding else max(1, anchor_line - max_lines // 2)
        end_ln = min(len(all_lines), start_ln + max_lines - 1)
    else:
        start_ln = 1
        end_ln = min(len(all_lines), max_lines)

    picked = [(ln, all_lines[ln - 1]) for ln in range(start_ln, end_ln + 1)]
    return SourceSliceResult(
        rel_path=rel_path,
        symbol_map=sym_summary or "top-of-file",
        lines=picked,
    )


def slice_source_for_context(
    source_text: str,
    *,
    rel_path: str,
    target_line: int | None = None,
    mentioned_symbols: list[str] | None = None,
    max_lines: int = 25,
) -> SourceSliceResult:
    """Slice source file around its failing AST/structural symbol within max_lines."""
    symbols = mentioned_symbols or []
    if rel_path.lower().endswith(".py"):
        py_slice = _slice_python_ast(
            source_text,
            rel_path=rel_path,
            target_line=target_line,
            mentioned_symbols=symbols,
            max_lines=max_lines,
        )
        if py_slice is not None:
            return py_slice
    return _slice_structural_lines(
        source_text,
        rel_path=rel_path,
        target_line=target_line,
        mentioned_symbols=symbols,
        max_lines=max_lines,
    )
