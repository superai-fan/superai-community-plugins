"""Tests for uuid-ulid-toolkit plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import uuid_ulid_toolkit as mod


def test_manifest_strict_v2() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-uuid-ulid-toolkit"
    assert manifest["category"] == "工具与能力"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_generate_uuid5_deterministic_and_uuid4() -> None:
    a = mod.generate_ids("uuid5", namespace="dns", name="example.com")["ids"][0]
    b = mod.generate_ids("uuid5", namespace="dns", name="example.com")["ids"][0]
    assert a == b
    assert mod.inspect_id(a)["version"] == 5

    u4 = mod.generate_ids("uuid4", count=2)["ids"]
    assert len(set(u4)) == 2


def test_generate_and_inspect_uuid7_and_ulid() -> None:
    ts = 1735689600000  # 2025-01-01T00:00:00Z
    u7 = mod.generate_ids("uuid7", count=3, timestamp_ms=ts, monotonic=True)["ids"]
    info7 = mod.inspect_id(u7[0])
    assert info7["version"] == 7
    assert info7["timestamp_ms"] == ts
    assert info7["timestamp_iso"].startswith("2025-01-01T00:00:00")

    ulids = mod.generate_ids("ulid", count=3, timestamp_ms=ts, monotonic=True)["ids"]
    assert len(ulids[0]) == 26
    assert mod.inspect_id(ulids[0])["timestamp_ms"] == ts


def test_convert_id_roundtrip() -> None:
    u4 = mod.generate_ids("uuid4")["ids"][0]
    as_ulid = mod.convert_id(u4, "ulid_base32")["output"]
    back_uuid = mod.convert_id(as_ulid, "canonical")["output"]
    assert back_uuid == u4
    assert mod.convert_id(u4, "urn")["output"].startswith("urn:uuid:")


def test_check_monotonic_order() -> None:
    ts = 1735689600000
    ulids = mod.generate_ids("ulid", count=4, timestamp_ms=ts, monotonic=True)["ids"]
    ok = mod.check_monotonic_order(ulids)
    assert ok["strictly_monotonic"] is True

    bad = mod.check_monotonic_order([ulids[2], ulids[0]])
    assert bad["strictly_monotonic"] is False
    assert bad["lex_violation_count"] == 1


def test_validate_id_batch() -> None:
    u4 = mod.generate_ids("uuid4")["ids"][0]
    u7 = mod.generate_ids("uuid7")["ids"][0]
    res = mod.validate_id_batch([u4, u4, u7, "not-an-id"])
    assert res["valid_count"] == 3
    assert res["invalid_count"] == 1
    assert res["duplicate_count"] == 1


def test_error_handling_and_envelope() -> None:
    assert mod.handle_tool("inspect_id", {"value": "invalid"})["ok"] is False
    assert mod.handle_tool("generate_ids", {"kind": "uuid5"})["ok"] is False
    assert mod.handle_tool("convert_id", {"value": mod.generate_ids("uuid4")["ids"][0], "output_format": "xml"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    ok = mod.handle_tool("generate_ids", {"kind": "uuid7"})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["tool"] == "generate_ids"


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"kind": "ulid", "count": 2})
    assert mod.main(["--tool", "generate_ids", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert len(out["result"]["ids"]) == 2
