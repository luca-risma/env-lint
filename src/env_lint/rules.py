"""Validation rules for duplicates, empty values, schema drift, and leaked secrets."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from typing import Any

from env_lint.parser import EnvEntry, parse_env_text

_SECRET_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("AWS Access Key ID", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("GitHub Token", re.compile(r"\bgh[pousr]_[A-Za-z0-9_]{20,}\b")),
    ("Google API Key", re.compile(r"\bAIza[0-9A-Za-z\-_]{20,}\b")),
    ("Private Key Block", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
)

_SENSITIVE_KEY_HINTS = ("SECRET", "TOKEN", "PASSWORD", "PASSWD", "API_KEY", "PRIVATE_KEY")
_PLACEHOLDER_VALUES = {
    "",
    "changeme",
    "change-me",
    "your_api_key_here",
    "your-token-here",
    "example",
    "placeholder",
    "<secret>",
}


@dataclass(frozen=True)
class LintIssue:
    """Single lint finding on a .env file."""

    line: int
    code: str
    severity: str  # "error" | "warning"
    message: str
    key: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class LintReport:
    """Aggregated lint result."""

    entries_count: int
    issues: list[LintIssue]

    @property
    def error_count(self) -> int:
        return sum(1 for item in self.issues if item.severity == "error")

    @property
    def warning_count(self) -> int:
        return sum(1 for item in self.issues if item.severity == "warning")

    def passed(self, *, strict: bool = False) -> bool:
        if self.error_count > 0:
            return False
        if strict and self.warning_count > 0:
            return False
        return True

    def to_dict(self, *, strict: bool = False) -> dict[str, Any]:
        return {
            "ok": self.passed(strict=strict),
            "entries_count": self.entries_count,
            "error_count": self.error_count,
            "warning_count": self.warning_count,
            "issues": [item.to_dict() for item in self.issues],
        }


def _check_secret_leak(entry: EnvEntry) -> LintIssue | None:
    val = entry.value.strip()
    if not val:
        return None
    for label, pattern in _SECRET_PATTERNS:
        if pattern.search(val):
            return LintIssue(
                line=entry.line,
                code="POTENTIAL_SECRET_LEAK",
                severity="error",
                key=entry.key,
                message=f"Value for {entry.key} matches {label}; never commit real secrets.",
            )
    upper_key = entry.key.upper()
    if any(hint in upper_key for hint in _SENSITIVE_KEY_HINTS):
        if len(val) >= 28 and val.lower() not in _PLACEHOLDER_VALUES and not val.startswith("${"):
            return LintIssue(
                line=entry.line,
                code="SENSITIVE_VALUE_POPULATED",
                severity="warning",
                key=entry.key,
                message=f"Sensitive key {entry.key} has a long non-placeholder value.",
            )
    return None


def lint_env_text(text: str, *, example_text: str | None = None) -> LintReport:
    """Lint .env contents and optionally compare schema keys against .env.example."""
    entries, diagnostics = parse_env_text(text)
    issues: list[LintIssue] = [
        LintIssue(
            line=diag.line,
            code=diag.code,
            severity=diag.severity,
            message=diag.message,
        )
        for diag in diagnostics
    ]

    seen: dict[str, int] = {}
    present_keys: set[str] = set()
    for entry in entries:
        present_keys.add(entry.key)
        if entry.key in seen:
            issues.append(
                LintIssue(
                    line=entry.line,
                    code="DUPLICATE_KEY",
                    severity="error",
                    key=entry.key,
                    message=f"Duplicate key {entry.key!r} (first seen on line {seen[entry.key]}).",
                )
            )
        else:
            seen[entry.key] = entry.line

        if entry.value == "":
            issues.append(
                LintIssue(
                    line=entry.line,
                    code="EMPTY_VALUE",
                    severity="warning",
                    key=entry.key,
                    message=f"Key {entry.key!r} has an empty value.",
                )
            )

        secret_issue = _check_secret_leak(entry)
        if secret_issue is not None:
            issues.append(secret_issue)

    if example_text is not None:
        ex_entries, ex_diags = parse_env_text(example_text)
        for diag in ex_diags:
            if diag.severity == "error":
                issues.append(
                    LintIssue(
                        line=diag.line,
                        code="EXAMPLE_PARSE_ERROR",
                        severity="warning",
                        message=f"Issue in .env.example: {diag.message}",
                    )
                )
        ex_keys = {e.key for e in ex_entries}
        for missing in sorted(ex_keys - present_keys):
            issues.append(
                LintIssue(
                    line=0,
                    code="MISSING_FROM_ENV",
                    severity="error",
                    key=missing,
                    message=f"Required key {missing!r} from example schema is missing.",
                )
            )
        for extra in sorted(present_keys - ex_keys):
            issues.append(
                LintIssue(
                    line=seen.get(extra, 0),
                    code="UNDOCUMENTED_KEY",
                    severity="warning",
                    key=extra,
                    message=f"Key {extra!r} is not declared in example schema.",
                )
            )

    issues.sort(key=lambda item: (item.line, item.code))
    return LintReport(entries_count=len(entries), issues=issues)
