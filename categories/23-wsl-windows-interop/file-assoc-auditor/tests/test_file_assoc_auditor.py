"""Unit tests for file-assoc-auditor."""

from __future__ import annotations

import json
import pytest

from src.file_assoc_auditor import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_associations,
    build_mapping_matrix,
    detect_mime_conflicts,
    handle_tool_call,
    lint_handler_security,
    main,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-file-assoc-auditor"
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_associations",
        "detect_mime_conflicts",
        "lint_handler_security",
        "build_mapping_matrix",
    }


def test_audit_associations_clean() -> None:
    res = audit_associations([
        {"extension": ".md", "mime_type": "text/markdown", "handler": "editor", "os_scope": "both"},
        {"extension": "json", "mime_type": "application/json", "handler": "editor", "os_scope": "wsl"},
    ])
    assert res["valid"] is True
    assert res["hygiene_score"] == 100


def test_audit_associations_catches_ambiguity_drift_and_risk() -> None:
    res = audit_associations([
        {"extension": ".md", "mime_type": "text/markdown", "handler": "app-a", "os_scope": "windows"},
        {"extension": ".md", "mime_type": "text/plain", "handler": "app-b", "os_scope": "windows"},
        {"extension": ".md", "mime_type": "text/markdown", "handler": "app-c", "os_scope": "wsl"},
        {"extension": ".ps1", "mime_type": "text/plain", "handler": "runner", "os_scope": "windows", "auto_run": True},
        {"extension": "bad ext", "mime_type": "invalid", "handler": "", "os_scope": "both"},
    ])
    assert res["valid"] is False
    codes = {f["code"] for f in res["findings"]}
    assert "AMBIGUOUS_PRIMARY_HANDLER" in codes
    assert "CROSS_OS_MIME_DRIFT" in codes
    assert "CROSS_OS_HANDLER_MISMATCH" in codes
    assert "RISKY_SCRIPT_AUTO_RUN" in codes
    assert "INVALID_EXTENSION" in codes


def test_detect_mime_conflicts_canonical_and_case() -> None:
    res = detect_mime_conflicts(
        [
            {"extension": ".pdf", "mime_type": "text/html"},
            {"extension": ".json", "mime_type": "application/octet-stream"},
            {"extension": ".MD", "mime_type": "text/markdown"},
            {"extension": ".md", "mime_type": "text/plain"},
            {"extension": ".custom", "mime_type": "application/x-custom"},
        ],
        custom_canonical={".custom": "application/x-custom"},
    )
    assert res["clean"] is False
    codes = {f["code"] for f in res["findings"]}
    assert "MIME_CANONICAL_MISMATCH" in codes
    assert "GENERIC_OCTET_STREAM_FALLBACK" in codes
    assert "EXTENSION_CASE_VARIANT" in codes
    assert "MULTIPLE_MIMES_FOR_EXTENSION" in codes


def test_lint_handler_security_flags_unsafe_templates() -> None:
    res = lint_handler_security([
        {
            "handler_id": "unsafe-1",
            "command_template": "viewer {file} | sh",
            "extensions": [".bat", "*"],
            "auto_execute": True,
            "allow_remote_url": True,
        },
        {
            "handler_id": "no-ph",
            "command_template": "viewer",
            "extensions": [".txt"],
        },
    ])
    assert res["blocked"] is True
    codes = {f["code"] for f in res["findings"]}
    assert "UNQUOTED_PLACEHOLDER" in codes
    assert "UNSAFE_SHELL_TOKEN" in codes
    assert "WILDCARD_EXTENSION_SCOPE" in codes
    assert "AUTO_EXECUTE_RISKY_EXTENSIONS" in codes
    assert "REMOTE_URL_AUTO_EXECUTE" in codes
    assert "MISSING_FILE_PLACEHOLDER" in codes


def test_lint_handler_security_safe_quoted_template() -> None:
    res = lint_handler_security([
        {
            "handler_id": "safe-editor",
            "command_template": 'editor --readonly "{file}"',
            "extensions": [".md", ".json"],
            "auto_execute": False,
        }
    ])
    assert res["blocked"] is False
    assert res["security_score"] == 100


def test_build_mapping_matrix_reconciles_scopes() -> None:
    res = build_mapping_matrix([
        {"extension": ".json", "mime_type": "text/plain", "handler": "win-edit", "os_scope": "windows"},
        {"extension": ".json", "mime_type": "application/json", "handler": "wsl-edit", "os_scope": "wsl"},
        {"extension": ".sh", "mime_type": "application/x-sh", "handler": "editor", "os_scope": "both"},
    ])
    assert res["extension_count"] == 2
    assert res["high_risk_count"] == 1
    by_ext = {r["extension"]: r for r in res["matrix"]}
    assert by_ext[".json"]["preferred_mime"] == "application/json"
    assert by_ext[".json"]["windows_handlers"] == ["win-edit"]
    assert by_ext[".json"]["wsl_handlers"] == ["wsl-edit"]
    assert by_ext[".sh"]["risk_level"] == "high"


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("build_mapping_matrix", {"mappings": [{"extension": ".txt", "handler": "edit"}]})
    assert res["extension_count"] == 1
    with pytest.raises(ValueError):
        handle_tool_call("unknown", {})
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
