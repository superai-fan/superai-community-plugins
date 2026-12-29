"""Tests for scim-bulk-ops plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import scim_bulk_ops as mod


def _valid_request() -> dict:
    return {
        "schemas": [mod.BULK_SCHEMA_URI],
        "Operations": [
            {"method": "POST", "path": "/Groups", "bulkId": "g1", "data": {"displayName": "Eng", "members": [{"value": "bulkId:u1"}]}},
            {"method": "POST", "path": "/Users", "bulkId": "u1", "data": {"userName": "alice"}},
            {"method": "PATCH", "path": "/Users/bulkId:u1", "data": {"active": True}},
        ],
    }


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-scim-bulk-ops"
    assert manifest["category"] == "身份与通信"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert len({t.lower() for t in manifest["intent_tags"]}) == len(manifest["intent_tags"])


def test_validate_bulk_request_valid() -> None:
    res = mod.validate_bulk_request(_valid_request())
    assert res["valid"] is True
    assert res["operation_count"] == 3


def test_resolve_bulk_order() -> None:
    res = mod.resolve_bulk_order(_valid_request()["Operations"])
    assert res["resolvable"] is True
    indices = [r["original_index"] for r in res["order"]]
    assert indices.index(1) < indices.index(0)
    assert indices.index(1) < indices.index(2)


def test_detect_bulk_cycles_and_dangling() -> None:
    ops = [
        {"method": "POST", "path": "/A", "bulkId": "a1", "data": {"ref": "bulkId:b1"}},
        {"method": "POST", "path": "/B", "bulkId": "b1", "data": {"ref": "bulkId:a1"}},
        {"method": "POST", "path": "/C", "bulkId": "c1", "data": {"ref": "bulkId:missing"}},
    ]
    cyc = mod.detect_bulk_cycles(ops)
    assert cyc["has_cycles"] is True
    assert "op[2]->missing" in cyc["dangling_refs"]


def test_validate_catches_caps_and_dups() -> None:
    bad = {
        "schemas": [],
        "Operations": [
            {"method": "POST", "path": "Users", "bulkId": "dup", "data": {}},
            {"method": "FETCH", "path": "/Users", "bulkId": "dup", "data": {}},
        ],
    }
    res = mod.validate_bulk_request(bad, max_operations=1)
    assert res["valid"] is False
    codes = {i["code"] for i in res["issues"]}
    assert {"missing_bulk_schema", "too_many_operations", "duplicate_bulkid", "invalid_method", "invalid_path"}.issubset(codes)


def test_plan_partial_rollback() -> None:
    ops = [
        {"method": "POST", "path": "/Users", "bulkId": "u1"},
        {"method": "DELETE", "path": "/Users/99"},
        {"method": "PUT", "path": "/Groups/g1"},
    ]
    rb = mod.plan_partial_rollback(ops, failed_index=2)
    assert rb["rollback_step_count"] == 2
    assert rb["manual_review_count"] == 1
    assert rb["actions"][0]["compensating_method"] == "MANUAL_RESTORE"
    assert rb["actions"][1]["compensating_method"] == "DELETE"


def test_render_bulk_report_markdown_and_errors() -> None:
    md = mod.render_bulk_report_markdown(_valid_request(), title="SCIM Bulk Plan")
    assert "# SCIM Bulk Plan" in md["content"]
    assert "`POST`" in md["content"]
    assert mod.handle_tool("plan_partial_rollback", {"operations": [], "failed_index": 0})["ok"] is False
    assert mod.handle_tool("unknown_tool", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "validate_bulk_request", "--args", json.dumps({"request": _valid_request()})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["valid"] is True
