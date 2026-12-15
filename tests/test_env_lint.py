from __future__ import annotations

import json
from pathlib import Path

from env_lint.cli import main
from env_lint.parser import parse_env_file, parse_env_text
from env_lint.rules import lint_env_text


def test_parse_valid_entries_quotes_and_export() -> None:
    text = """
    # Database config
    APP_ENV=production # trailing comment
    export PORT=8080
    GREETING="hello\\nworld"
    SINGLE='keep # literal'
    """
    entries, diags = parse_env_text(text)
    assert diags == []
    assert [e.key for e in entries] == ["APP_ENV", "PORT", "GREETING", "SINGLE"]
    assert entries[0].value == "production"
    assert entries[1].exported is True
    assert entries[2].value == "hello\nworld"
    assert entries[3].value == "keep # literal"


def test_parse_reports_invalid_syntax_and_unclosed_quote() -> None:
    text = 'BAD_LINE\n123INVALID=1\nTOKEN="unterminated\nFOO="ok" extra\n'
    _entries, diags = parse_env_text(text)
    codes = {d.code for d in diags}
    assert {"MISSING_EQUALS", "INVALID_KEY", "UNCLOSED_QUOTE", "TRAILING_CHARACTERS"} <= codes


def test_parse_key_whitespace_warning() -> None:
    entries, diags = parse_env_text("FOO = bar\n")
    assert len(entries) == 1
    assert entries[0].value == "bar"
    assert len(diags) == 1
    assert diags[0].code == "KEY_WHITESPACE"
    assert diags[0].severity == "warning"


def test_lint_detects_duplicate_and_empty_keys() -> None:
    text = "PORT=3000\nEMPTY_KEY=\nPORT=4000\n"
    report = lint_env_text(text)
    codes = [i.code for i in report.issues]
    assert "DUPLICATE_KEY" in codes
    assert "EMPTY_VALUE" in codes
    assert report.error_count == 1
    assert report.warning_count == 1
    assert not report.passed()


def test_lint_detects_schema_drift_against_example() -> None:
    env_text = "PORT=8080\nEXTRA_FLAG=true\n"
    example_text = "PORT=8000\nDATABASE_URL=postgres://localhost/app\n"
    report = lint_env_text(env_text, example_text=example_text)
    by_code = {i.code: i for i in report.issues}
    assert by_code["MISSING_FROM_ENV"].key == "DATABASE_URL"
    assert by_code["UNDOCUMENTED_KEY"].key == "EXTRA_FLAG"
    assert not report.passed(strict=False)


def test_lint_detects_leaked_token_patterns() -> None:
    fake_aws = "AKIA" + "0123456789ABCDEF"
    fake_gh = "ghp_" + "A" * 28
    text = f"AWS_ACCESS_KEY_ID={fake_aws}\nGITHUB_TOKEN={fake_gh}\n"
    report = lint_env_text(text)
    assert report.error_count == 2
    assert all(i.code == "POTENTIAL_SECRET_LEAK" for i in report.issues)


def test_lint_allows_placeholders_on_sensitive_keys() -> None:
    text = "API_KEY=your_api_key_here\nDB_PASSWORD=${DB_PASSWORD}\n"
    report = lint_env_text(text)
    assert report.issues == []
    assert report.passed(strict=True)


def test_parse_env_file_roundtrip(tmp_path: Path) -> None:
    p = tmp_path / ".env"
    p.write_text("LOG_LEVEL=info\n", encoding="utf-8")
    entries, diags = parse_env_file(p)
    assert diags == []
    assert len(entries) == 1
    assert entries[0].key == "LOG_LEVEL"


def test_cli_json_and_strict_exit_codes(tmp_path: Path, capsys) -> None:
    env_file = tmp_path / ".env"
    ex_file = tmp_path / ".env.example"
    env_file.write_text("PORT=8080\nOPTIONAL_VAR=\n", encoding="utf-8")
    ex_file.write_text("PORT=8080\nOPTIONAL_VAR=\n", encoding="utf-8")

    rc_non_strict = main([str(env_file), "--example", str(ex_file), "--json"])
    assert rc_non_strict == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["ok"] is True
    assert payload["warning_count"] == 1

    rc_strict = main([str(env_file), "--example", str(ex_file), "--strict"])
    assert rc_strict == 1


def test_cli_missing_file_returns_exit_2(tmp_path: Path) -> None:
    assert main([str(tmp_path / "nope.env")]) == 2


def test_cli_missing_example_returns_exit_2(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text("A=1\n", encoding="utf-8")
    assert main([str(env_file), "--example", str(tmp_path / "missing.example")]) == 2


def test_cli_clean_success_message(tmp_path: Path, capsys) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text("APP_NAME=demo\n", encoding="utf-8")
    assert main([str(env_file)]) == 0
    assert "0 issues" in capsys.readouterr().out
