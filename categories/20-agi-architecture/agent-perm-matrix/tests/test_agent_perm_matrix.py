"""Unit tests for agent-perm-matrix plugin."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_matrix,
    check_access,
    diff_matrices,
    handle_tool_call,
    render_matrix_md,
)
from src.agent_perm_matrix import main


def _tools() -> list[dict]:
    return [
        {"name": "read_doc", "scopes": ["fs:read"]},
        {"name": "send_hook", "scopes": ["net:egress", "ext:webhook"]},
        {"name": "get_secret", "scopes": ["secret:read"], "requires_hitl": True},
        {"name": "run_task", "scopes": ["proc:spawn"]},
    ]


def _roles() -> list[dict]:
    return [
        {"name": "reader", "tools": ["read_doc"]},
        {"name": "operator", "inherits": ["reader"], "tools": ["get_secret"]},
        {"name": "over_priv", "inherits": ["operator"], "tools": ["send_hook", "run_task"]},
    ]


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-agent-perm-matrix"
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_matrix",
        "check_access",
        "diff_matrices",
        "render_matrix_md",
    }


def test_audit_matrix_detects_toxic_combo_and_missing_hitl():
    res = audit_matrix(_roles(), _tools())
    assert res["compliant"] is False
    codes = {i["code"] for i in res["issues"]}
    assert "CREDENTIAL_AND_EGRESS" in codes
    assert "MISSING_HITL_GATE" in codes


def test_audit_matrix_detects_cycle_and_wildcard():
    roles = [
        {"name": "a", "inherits": ["b"], "tools": ["*"]},
        {"name": "b", "inherits": ["a"], "tools": []},
    ]
    res = audit_matrix(roles, _tools())
    codes = {i["code"] for i in res["issues"]}
    assert "INHERITANCE_CYCLE" in codes
    assert "WILDCARD_GRANT" in codes


def test_check_access_with_inheritance_and_hitl():
    ok = check_access(_roles(), _tools(), "operator", "read_doc")
    assert ok["allowed"] is True
    assert ok["requires_hitl"] is False

    hitl = check_access(_roles(), _tools(), "operator", "get_secret")
    assert hitl["allowed"] is True
    assert hitl["requires_hitl"] is True

    denied = check_access(_roles(), _tools(), "reader", "run_task")
    assert denied["allowed"] is False


def test_diff_matrices():
    base = [{"name": "r", "tools": ["read_doc"]}]
    cand = [{"name": "r", "tools": ["read_doc", "send_hook"]}]
    diff = diff_matrices(base, cand, _tools())
    assert diff["verdict"] == "review_required"
    assert diff["total_added_grants"] == 1


def test_render_matrix_md():
    out = render_matrix_md(_roles()[:2], _tools())
    assert out["row_count"] == 2
    assert "| `operator` |" in out["markdown"]


def test_handle_tool_call_and_errors():
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    with pytest.raises(ValueError, match="non-empty"):
        audit_matrix([], [])
    res = handle_tool_call("check_access", {"roles": _roles(), "tools": _tools(), "role": "reader", "tool": "read_doc"})
    assert res["allowed"] is True


def test_cli_list_tools_and_invoke(capsys):
    assert main(["--list-tools"]) == 0
    spec = json.loads(capsys.readouterr().out)
    assert spec["plugin_id"] == PLUGIN_ID
    args = json.dumps({"roles": _roles()[:1], "tools": _tools()})
    assert main(["--tool", "render_matrix_md", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["row_count"] == 1
