"""Tests for grpc-api-skill."""

from __future__ import annotations

import json
import pathlib

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main

ROOT = pathlib.Path(__file__).resolve().parents[1]


def test_manifest_and_skill_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == PLUGIN_ID == "superai-grpc-api-skill"
    assert manifest["execution_mode"] == "skill_md"
    assert manifest["compat"] == ["superai", "mcp", "dsh", "skill_md"]
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len(tags) == len({t.strip().lower() for t in tags})
    skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    assert skill.startswith("---") and "name: grpc-api-skill" in skill
    assert len(TOOL_SPEC) == 5


def test_lint_proto_messages_catches_errors() -> None:
    bad = handle_tool("lint_proto_messages", {
        "messages": [{
            "name": "bad_msg",
            "reserved_numbers": [5],
            "fields": [
                {"number": 1, "name": "userId", "type": "string"},
                {"number": 1, "name": "dup_num", "type": "string"},
                {"number": 5, "name": "reused", "type": "int32"},
                {"number": 19500, "name": "internal", "type": "bool"},
            ],
        }],
        "enums": [{"name": "State", "values": [{"number": 1, "name": "ACTIVE"}]}],
    })
    assert bad["ok"] is True and bad["result"]["status"] == "BLOCKED"
    assert len(bad["result"]["blockers"]) == 4


def test_lint_proto_messages_clean() -> None:
    res = handle_tool("lint_proto_messages", {
        "messages": [{"name": "Order", "fields": [{"number": 1, "name": "order_id", "type": "string"}]}],
        "enums": [{"name": "Status", "values": [{"number": 0, "name": "STATUS_UNSPECIFIED"}, {"number": 1, "name": "OPEN"}]}],
    })
    assert res["ok"] is True and res["result"]["status"] == "READY"


def test_diff_proto_compat_safe_and_breaking() -> None:
    safe = handle_tool("diff_proto_compat", {
        "message_name": "Order",
        "old_fields": [{"number": 1, "name": "id", "type": "string"}, {"number": 2, "name": "old", "type": "string"}],
        "new_fields": [{"number": 1, "name": "id", "type": "string"}, {"number": 3, "name": "currency", "type": "string"}],
        "reserved_numbers": [2],
        "reserved_names": ["old"],
    })
    assert safe["ok"] is True and safe["result"]["backward_compatible"] is True

    brk = handle_tool("diff_proto_compat", {
        "message_name": "Order",
        "old_fields": [{"number": 1, "name": "amount", "type": "int32"}, {"number": 2, "name": "dropped", "type": "string"}],
        "new_fields": [{"number": 1, "name": "amount", "type": "string"}],
    })
    assert brk["ok"] is True and brk["result"]["backward_compatible"] is False
    assert len(brk["result"]["breaking_changes"]) == 2


def test_audit_grpc_services() -> None:
    res = handle_tool("audit_grpc_services", {
        "rpcs": [
            {"name": "GetOrder", "kind": "unary", "deadline_ms": 0},
            {"name": "WatchOrders", "kind": "server_stream", "deadline_ms": 60000, "streaming_error_model": False},
            {"name": "ListOrders", "kind": "unary", "deadline_ms": 3000, "is_list": True, "has_page_size": True, "has_page_token": False, "has_next_page_token": False},
        ]
    })
    assert res["ok"] is True and res["result"]["status"] == "BLOCKED"
    assert len(res["result"]["blockers"]) == 1


def test_generate_proto_checklist_and_render() -> None:
    chk = handle_tool("generate_proto_checklist", {"has_streaming": True, "has_list_rpcs": True, "public_api": True})
    assert chk["ok"] is True and chk["result"]["total_items"] == 7

    rep = handle_tool("render_grpc_review", {
        "service_name": "orders.v1.OrderService",
        "messages": [{"name": "Order", "fields": [{"number": 1, "name": "id", "type": "string"}]}],
        "rpcs": [{"name": "GetOrder", "kind": "unary", "deadline_ms": 2000}],
    })
    assert rep["ok"] is True and rep["result"]["gate_status"] == "READY"
    assert "Overall Gate: READY" in rep["result"]["markdown"]


def test_error_handling() -> None:
    assert handle_tool("nope", {})["ok"] is False
    assert handle_tool("audit_grpc_services", {"rpcs": []})["ok"] is False
    assert handle_tool("audit_grpc_services", {"rpcs": [{"name": "X", "kind": "invalid"}]})["ok"] is False


def test_cli_entrypoints(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    args = json.dumps({"has_streaming": False, "has_list_rpcs": False})
    assert main(["--tool", "generate_proto_checklist", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True and out["result"]["total_items"] == 4
    assert main(["--tool", "generate_proto_checklist", "--args", "{bad"]) == 2
