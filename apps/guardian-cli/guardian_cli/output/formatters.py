"""Secret-redacting output formatters and branded terminal styling for Guard CLI."""

from __future__ import annotations

import json
import os
import re
import sys

REDACTED = "[REDACTED]"
CLI_APP_NAME = "Guard · Code-Guardian CLI"
CLI_VERSION = "0.1.0"

_VT_ENABLED: bool | None = None

_CLI_REDACT_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"(?i)\b(Bearer|Basic)\s+[A-Za-z0-9._~+/=-]{8,}"),
    re.compile(r"\bAIza[0-9A-Za-z_-]{20,}\b"),
    re.compile(r"\bsk-(?:proj-|live-|test-)?[A-Za-z0-9_-]{16,}\b"),
    re.compile(r"\bgsk_[A-Za-z0-9]{16,}\b"),
    re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}\b"),
    re.compile(
        r"(?i)\b(api[_-]?key|secret|token|password|passwd)\b(\s*[=:]\s*)([\"']?)([^\s\"',;}{]{4,})\3"
    ),
)

_GUARD_WORDMARK_LINES: tuple[str, ...] = (
    "  ██████╗ ██╗   ██╗ █████╗ ██████╗ ██████╗ ",
    " ██╔════╝ ██║   ██║██╔══██╗██╔══██╗██╔══██╗",
    " ██║  ███╗██║   ██║███████║██████╔╝██║  ██║",
    " ██║   ██║██║   ██║██╔══██║██╔══██╗██║  ██║",
    " ╚██████╔╝╚██████╔╝██║  ██║██║  ██║██████╔╝",
    "  ╚═════╝  ╚═════╝ ╚═╝  ╚═╝╚═╝  ╚═╝╚═════╝ ",
)

_GUARD_ASCII_LINES: tuple[str, ...] = (
    "   ____ _   _   _   ____  ____  ",
    "  / ___| | | | / \\ |  _ \\|  _ \\ ",
    " | |  _| | | |/ _ \\| |_) | | | |",
    " | |_| | |_| / ___ \\  _ <| |_| |",
    "  \\____|\\___/_/   \\_\\_| \\_\\____/ ",
)


def _enable_windows_vt() -> bool:
    """Enable ANSI Virtual Terminal processing on Windows 10+ consoles safely."""
    global _VT_ENABLED
    if _VT_ENABLED is not None:
        return _VT_ENABLED
    if os.name != "nt":
        _VT_ENABLED = True
        return True
    try:
        import ctypes

        kernel32 = ctypes.windll.kernel32
        handle = kernel32.GetStdHandle(-11)  # STD_OUTPUT_HANDLE
        if handle in (0, -1):
            _VT_ENABLED = False
            return False
        mode = ctypes.c_uint32()
        if kernel32.GetConsoleMode(handle, ctypes.byref(mode)) == 0:
            _VT_ENABLED = False
            return False
        enable_vt = 0x0004  # ENABLE_VIRTUAL_TERMINAL_PROCESSING
        if mode.value & enable_vt:
            _VT_ENABLED = True
            return True
        if kernel32.SetConsoleMode(handle, mode.value | enable_vt) == 0:
            _VT_ENABLED = False
            return False
        _VT_ENABLED = True
        return True
    except (AttributeError, OSError, ValueError):
        _VT_ENABLED = False
        return False


def _supports_color() -> bool:
    if os.environ.get("NO_COLOR") is not None:
        return False
    if not bool(getattr(sys.stdout, "isatty", lambda: False)()):
        return False
    return _enable_windows_vt()


def _supports_unicode() -> bool:
    enc = (getattr(sys.stdout, "encoding", None) or "").lower()
    return "utf" in enc


def _paint(text: str, ansi_code: str) -> str:
    if not _supports_color():
        return text
    return f"\033[{ansi_code}m{text}\033[0m"


def paint_prompt(text: str) -> str:
    """Style the interactive REPL prompt cleanly."""
    return _paint(text, "1;38;5;208")


def redact_cli_text(text: str) -> str:
    """Mask known secrets in CLI output or wrapped command stderr."""
    result = _CLI_REDACT_PATTERNS[0].sub(rf"\1 {REDACTED}", text)
    result = _CLI_REDACT_PATTERNS[5].sub(rf"\1\2\3{REDACTED}\3", result)
    for pattern in _CLI_REDACT_PATTERNS[1:5]:
        result = pattern.sub(REDACTED, result)
    return result


def format_banner(*, subtitle: str | None = None) -> str:
    """Render a compact branded Guard terminal header."""
    title = f"  {CLI_APP_NAME}  v{CLI_VERSION}  "
    sub = f"  {subtitle}  " if subtitle else "  Local-First Autonomous Monitor · Free Tier Locked  "
    width = max(len(title), len(sub), 54)
    top = "+" + "-" * width + "+"
    line1 = "|" + title.ljust(width) + "|"
    line2 = "|" + sub.ljust(width) + "|"
    bot = "+" + "-" * width + "+"
    if _supports_color():
        return "\n".join(
            [
                _paint(top, "38;5;208"),
                _paint(line1, "1;38;5;215"),
                _paint(line2, "38;5;116"),
                _paint(bot, "38;5;208"),
            ]
        )
    return "\n".join([top, line1, line2, bot])


def format_hero_banner(
    *,
    base_url: str,
    connected: bool,
    has_token: bool,
    cwd: str,
) -> str:
    """Render the Codex/OpenCode-style Guard interactive launch screen."""
    wordmark = _GUARD_WORDMARK_LINES if _supports_unicode() else _GUARD_ASCII_LINES
    state_label = "ONLINE" if connected else "OFFLINE (pass /connect <url>)"
    auth_label = "token set" if has_token else "no token (public health only)"
    info_lines = [
        f"  {CLI_APP_NAME}  v{CLI_VERSION}",
        f"  Backend : {base_url}  [{state_label}]",
        f"  Auth    : {auth_label}",
        f"  Folder  : {cwd}",
        "  Policy  : Local-only · Zero paid AI · Human approval required",
    ]
    width = max(max(len(line) for line in info_lines) + 2, 66)
    border_top = "+" + "-" * width + "+"
    border_bot = "+" + "-" * width + "+"
    boxed = [border_top, *[f"|{line.ljust(width)}|" for line in info_lines], border_bot]

    controls_line = (
        "  Controls: /help  /status  /doctor  /projects  /incidents  "
        "/git <id>  /mcp  /connect  /clear  /exit"
    )
    if _supports_color():
        styled_mark = [_paint(line, "1;38;5;208") for line in wordmark]
        state_color = "32" if connected else "33"
        styled_box = [
            _paint(border_top, "38;5;240"),
            _paint(f"|{info_lines[0].ljust(width)}|", "1;38;5;215"),
            _paint(f"|{info_lines[1].ljust(width)}|", state_color),
            _paint(f"|{info_lines[2].ljust(width)}|", "38;5;250"),
            _paint(f"|{info_lines[3].ljust(width)}|", "38;5;246"),
            _paint(f"|{info_lines[4].ljust(width)}|", "38;5;116"),
            _paint(border_bot, "38;5;240"),
        ]
        return "\n".join([*styled_mark, "", *styled_box, _paint(controls_line, "38;5;244")])
    return "\n".join([*wordmark, "", *boxed, controls_line])


def format_table(rows: list[dict[str, object]], columns: list[tuple[str, str]]) -> str:
    """Render aligned terminal table for list responses."""
    if not rows:
        return "(none)"
    widths: list[int] = []
    rendered_rows: list[list[str]] = []
    for _key, header in columns:
        widths.append(len(header))
    for row in rows:
        rendered: list[str] = []
        for idx, (key, _header) in enumerate(columns):
            val = redact_cli_text(str(row.get(key, "")))
            if len(val) > 56:
                val = val[:53] + "..."
            widths[idx] = max(widths[idx], len(val))
            rendered.append(val)
        rendered_rows.append(rendered)

    head_line = "  ".join(header.ljust(widths[i]) for i, (_k, header) in enumerate(columns))
    sep_line = "  ".join("-" * widths[i] for i in range(len(columns)))
    body_lines = [
        "  ".join(r[i].ljust(widths[i]) for i in range(len(columns))) for r in rendered_rows
    ]
    return "\n".join([_paint(head_line, "1;37"), sep_line, *body_lines])


def format_output(
    data: object,
    *,
    as_json: bool,
    title: str | None = None,
    columns: list[tuple[str, str]] | None = None,
) -> str:
    """Format dict/list payloads cleanly as JSON or secret-redacted human terminal UI."""
    if as_json:
        return redact_cli_text(json.dumps(data, indent=2, default=str))

    parts: list[str] = []
    if title:
        parts.append(_paint(f"== {title} ==", "1;36"))

    if isinstance(data, list) and columns is not None:
        dict_rows = [row for row in data if isinstance(row, dict)]
        parts.append(format_table(dict_rows, columns))
        return "\n".join(parts)

    if isinstance(data, list):
        if not data:
            parts.append("(none)")
        else:
            for item in data:
                parts.append(redact_cli_text(json.dumps(item, default=str)))
        return "\n".join(parts)

    if isinstance(data, dict):
        for k, v in data.items():
            if isinstance(v, (dict, list)):
                rendered = json.dumps(v, indent=2, default=str)
                parts.append(f"{_paint(str(k), '1')}: {redact_cli_text(rendered)}")
            else:
                parts.append(f"{_paint(str(k), '1')}: {redact_cli_text(str(v))}")
        return "\n".join(parts)

    parts.append(redact_cli_text(str(data)))
    return "\n".join(parts)
