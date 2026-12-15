"""Strict .env parser supporting quotes, export prefixes, and line diagnostics."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

_KEY_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


@dataclass(frozen=True)
class EnvEntry:
    """Represents one parsed key-value assignment in a .env file."""

    key: str
    value: str
    line: int
    quoted: str | None = None
    exported: bool = False


@dataclass(frozen=True)
class ParseDiagnostic:
    """Syntax warning or error encountered while parsing a line."""

    line: int
    code: str
    message: str
    severity: str = "error"


def _strip_inline_comment(raw: str) -> str:
    """Strip unquoted inline comments preceded by whitespace."""
    for idx, ch in enumerate(raw):
        if ch == "#" and (idx == 0 or raw[idx - 1].isspace()):
            return raw[:idx].rstrip()
    return raw.strip()


def _parse_value(raw_value: str, line_no: int) -> tuple[str, str | None, ParseDiagnostic | None]:
    stripped = raw_value.lstrip()
    if not stripped:
        return "", None, None

    first = stripped[0]
    if first in ('"', "'"):
        quote = first
        escaped = False
        chars: list[str] = []
        end_idx: int | None = None
        for idx in range(1, len(stripped)):
            ch = stripped[idx]
            if quote == '"' and not escaped and ch == "\\":
                escaped = True
                continue
            if escaped:
                escape_map = {"n": "\n", "r": "\r", "t": "\t", '"': '"', "\\": "\\"}
                chars.append(escape_map.get(ch, "\\" + ch))
                escaped = False
                continue
            if ch == quote:
                end_idx = idx
                break
            chars.append(ch)
        if end_idx is None:
            return (
                stripped,
                quote,
                ParseDiagnostic(
                    line=line_no,
                    code="UNCLOSED_QUOTE",
                    message=f"Unclosed {quote} quote in value.",
                    severity="error",
                ),
            )
        trailing = stripped[end_idx + 1 :].strip()
        if trailing and not trailing.startswith("#"):
            return (
                "".join(chars),
                quote,
                ParseDiagnostic(
                    line=line_no,
                    code="TRAILING_CHARACTERS",
                    message=f"Unexpected trailing tokens after closing quote: {trailing!r}",
                    severity="error",
                ),
            )
        return "".join(chars), quote, None

    cleaned = _strip_inline_comment(stripped)
    return cleaned, None, None


def parse_env_text(text: str) -> tuple[list[EnvEntry], list[ParseDiagnostic]]:
    """Parse .env file text into ordered entries and syntax diagnostics."""
    entries: list[EnvEntry] = []
    diagnostics: list[ParseDiagnostic] = []

    for line_no, raw_line in enumerate(text.splitlines(), start=1):
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("#"):
            continue

        exported = False
        work = stripped
        if work.startswith("export ") or work.startswith("export\t"):
            exported = True
            work = work[6:].lstrip()

        if "=" not in work:
            diagnostics.append(
                ParseDiagnostic(
                    line=line_no,
                    code="MISSING_EQUALS",
                    message="Expected KEY=VALUE assignment.",
                    severity="error",
                )
            )
            continue

        raw_key, raw_val = work.split("=", 1)
        key = raw_key.strip()
        if not _KEY_RE.match(key):
            diagnostics.append(
                ParseDiagnostic(
                    line=line_no,
                    code="INVALID_KEY",
                    message=f"Invalid environment variable name: {key!r}",
                    severity="error",
                )
            )
            continue

        if raw_key != key:
            diagnostics.append(
                ParseDiagnostic(
                    line=line_no,
                    code="KEY_WHITESPACE",
                    message=f"Whitespace around '=' for key {key!r} is non-portable.",
                    severity="warning",
                )
            )

        value, quoted, diag = _parse_value(raw_val, line_no)
        if diag is not None:
            diagnostics.append(diag)
        entries.append(
            EnvEntry(key=key, value=value, line=line_no, quoted=quoted, exported=exported)
        )

    return entries, diagnostics


def parse_env_file(path: str | Path) -> tuple[list[EnvEntry], list[ParseDiagnostic]]:
    """Read and parse a .env file from disk."""
    content = Path(path).read_text(encoding="utf-8")
    return parse_env_text(content)
