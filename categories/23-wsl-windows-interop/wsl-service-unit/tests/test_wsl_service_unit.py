"""Unit tests for wsl-service-unit."""

from __future__ import annotations

import json
import pytest

from src.wsl_service_unit import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_unit_file,
    detect_ordering_cycles,
    handle_tool_call,
    main,
    render_unit_template,
    score_hardening,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-wsl-service-unit"
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_unit_file",
        "detect_ordering_cycles",
        "score_hardening",
        "render_unit_template",
    }


def test_audit_unit_file_clean() -> None:
    unit = (
        "[Unit]\n"
        "Description=Worker API\n"
        "[Service]\n"
        "Type=simple\n"
        "ExecStart=/usr/bin/python3 /opt/app/main.py\n"
        "WorkingDirectory=/opt/app\n"
        "Restart=on-failure\n"
        "RestartSec=5\n"
        "MemoryMax=512M\n"
        "[Install]\n"
        "WantedBy=multi-user.target\n"
    )
    res = audit_unit_file(unit)
    assert res["valid"] is True
    assert res["health_score"] == 100


def test_audit_unit_file_catches_errors_and_mnt_warnings() -> None:
    unit = (
        "orphan=1\r\n"
        "[Service]\r\n"
        "ExecStart=relative_bin\r\n"
        "WorkingDirectory=/mnt/e/workspace/app\r\n"
        "Type=magic\r\n"
        "Restart=always\r\n"
        "MemoryMax=huge\r\n"
    )
    res = audit_unit_file(unit)
    assert res["valid"] is False
    codes = {f["code"] for f in res["findings"]}
    assert "CRLF_LINE_ENDINGS" in codes
    assert "DIRECTIVE_OUTSIDE_SECTION" in codes
    assert "MISSING_UNIT_SECTION" in codes
    assert "RELATIVE_EXEC_START" in codes
    assert "MNT_WORKING_DIR" in codes
    assert "INVALID_SERVICE_TYPE" in codes
    assert "MISSING_RESTART_SEC" in codes
    assert "INVALID_MEMORY_MAX" in codes


def test_detect_ordering_cycles_finds_loop() -> None:
    units = [
        {"name": "a.service", "content": "[Unit]\nAfter=b.service\n"},
        {"name": "b.service", "content": "[Unit]\nAfter=c.service\n"},
        {"name": "c.service", "content": "[Unit]\nAfter=a.service\n"},
    ]
    res = detect_ordering_cycles(units)
    assert res["has_cycles"] is True
    assert res["cycle_count"] == 1


def test_detect_ordering_cycles_acyclic() -> None:
    units = [
        {"name": "db.service", "content": "[Unit]\nBefore=api.service\n"},
        {"name": "api.service", "content": "[Unit]\nAfter=db.service\n"},
    ]
    res = detect_ordering_cycles(units)
    assert res["has_cycles"] is False


def test_score_hardening_strong_and_weak() -> None:
    strong = (
        "[Service]\n"
        "User=app\n"
        "NoNewPrivileges=true\n"
        "PrivateTmp=true\n"
        "ProtectSystem=strict\n"
        "MemoryMax=256M\n"
        "RestartSec=5\n"
    )
    s_res = score_hardening(strong)
    assert s_res["score"] == 100
    assert s_res["tier"] == "strong"

    w_res = score_hardening("[Service]\nExecStart=/usr/bin/app\n")
    assert w_res["tier"] == "weak"
    assert w_res["score"] == 0


def test_render_unit_template_produces_valid_unit() -> None:
    res = render_unit_template(
        description="Docs Preview",
        exec_start="/usr/bin/python3 -m http.server 8000",
        working_dir="/srv/projects/docs",
    )
    assert res["audit"]["valid"] is True
    assert "NoNewPrivileges=true" in res["unit_text"]
    with pytest.raises(ValueError):
        render_unit_template(description="Bad", exec_start="relative/bin")


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("score_hardening", {"content": "[Service]\nPrivateTmp=true\n"})
    assert res["score"] == 15
    with pytest.raises(ValueError):
        handle_tool_call("unknown", {})
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
