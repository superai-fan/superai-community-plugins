"""Tests for memory-sync-pack plugin."""

from __future__ import annotations

import copy
import json
from pathlib import Path
import sys

PLUGIN_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN_ROOT / "src"))

import memory_sync_pack as mod  # noqa: E402


def test_manifest_valid() -> None:
    manifest = json.loads((PLUGIN_ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert manifest["id"] == "superai-memory-sync-pack"
    assert manifest["category"] == "记忆"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["license"] == "MIT"
    assert len(manifest) == 14
    assert manifest["zero_trust_verified"] is True


def test_export_verify_roundtrip_file(tmp_path: Path) -> None:
    out_file = tmp_path / "bundle.json"
    exp = mod.handle_tool(
        "sync_export_bundle",
        {
            "device_id": "laptop",
            "output_path": str(out_file),
            "items": [
                {"id": "b", "content": "second", "updated_at": 20},
                {"id": "a", "content": "first", "updated_at": 10},
            ],
        },
    )
    assert exp["ok"] is True
    assert out_file.exists()

    ver = mod.handle_tool("sync_verify_import", {"bundle_path": str(out_file)})
    assert ver["ok"] is True
    assert ver["result"]["valid"] is True
    assert [i["id"] for i in ver["result"]["items"]] == ["a", "b"]


def test_tamper_detection() -> None:
    bundle = mod.handle_tool(
        "sync_export_bundle",
        {"device_id": "dev", "items": [{"id": "m1", "content": "original", "updated_at": 1}]},
    )["result"]["bundle"]
    tampered = copy.deepcopy(bundle)
    tampered["items"][0]["content"] = "modified"

    ver = mod.handle_tool("sync_verify_import", {"bundle": tampered})
    assert ver["ok"] is True
    assert ver["result"]["valid"] is False
    assert any("hash mismatch" in e for e in ver["result"]["errors"])
    assert "bundle_sha256 mismatch" in ver["result"]["errors"]


def test_three_way_merge_auto_and_lww() -> None:
    base = mod.handle_tool(
        "sync_export_bundle",
        {"device_id": "base", "items": [{"id": "k1", "content": "v1", "updated_at": 1}, {"id": "k2", "content": "shared", "updated_at": 1}]},
    )["result"]["bundle"]
    local = mod.handle_tool(
        "sync_export_bundle",
        {"device_id": "local", "items": [{"id": "k1", "content": "v2-local", "updated_at": 10}, {"id": "k2", "content": "shared", "updated_at": 1}, {"id": "k3", "content": "local-add", "updated_at": 5}]},
    )["result"]["bundle"]
    remote = mod.handle_tool(
        "sync_export_bundle",
        {"device_id": "remote", "items": [{"id": "k1", "content": "v2-remote", "updated_at": 20}, {"id": "k2", "content": "shared", "updated_at": 1}, {"id": "k4", "content": "remote-add", "updated_at": 6}]},
    )["result"]["bundle"]

    res = mod.handle_tool("sync_merge_three_way", {"base": base, "local": local, "remote": remote, "strategy": "lww"})
    assert res["ok"] is True
    items = {i["id"]: i for i in res["result"]["merged_bundle"]["items"]}
    assert set(items.keys()) == {"k1", "k2", "k3", "k4"}
    assert items["k1"]["content"] == "v2-remote"
    assert res["result"]["stats"]["conflicts"] == 1
    assert res["result"]["stats"]["auto_local"] == 1
    assert res["result"]["stats"]["auto_remote"] == 1

    # Merged bundle itself must verify cleanly
    assert mod.handle_tool("sync_verify_import", {"bundle": res["result"]["merged_bundle"]})["result"]["valid"] is True


def test_three_way_merge_manual_and_determinism() -> None:
    base = mod.handle_tool("sync_export_bundle", {"device_id": "b", "items": [{"id": "x", "content": "old", "updated_at": 1}]})["result"]["bundle"]
    local = mod.handle_tool("sync_export_bundle", {"device_id": "a", "items": [{"id": "x", "content": "L", "updated_at": 5}]})["result"]["bundle"]
    remote = mod.handle_tool("sync_export_bundle", {"device_id": "z", "items": [{"id": "x", "content": "R", "updated_at": 5}]})["result"]["bundle"]

    manual = mod.handle_tool("sync_merge_three_way", {"base": base, "local": local, "remote": remote, "strategy": "manual"})
    assert manual["ok"] is True
    assert manual["result"]["merged_bundle"]["items"] == []
    assert manual["result"]["conflicts"][0]["resolution"] == "unresolved"

    # Symmetric tie-break must be identical regardless of local/remote order
    m1 = mod.handle_tool("sync_merge_three_way", {"base": base, "local": local, "remote": remote, "strategy": "lww"})["result"]["merged_bundle"]["items"][0]
    m2 = mod.handle_tool("sync_merge_three_way", {"base": base, "local": remote, "remote": local, "strategy": "lww"})["result"]["merged_bundle"]["items"][0]
    assert m1["content"] == m2["content"] == "R"


def test_errors_and_cli_main(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("sync_export_bundle", {"items": [{"content": "missing id"}]})["ok"] is False
    assert mod.handle_tool("sync_verify_import", {})["ok"] is False
    assert mod.handle_tool("sync_merge_three_way", {"local": {}, "remote": {}, "strategy": "bad"})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 3

    rc = mod.main(["--tool", "sync_export_bundle", "--args", json.dumps({"items": [{"id": "c1", "content": "ok", "updated_at": 1}]})])
    assert rc == 0
    assert json.loads(capsys.readouterr().out)["result"]["bundle"]["manifest"]["item_count"] == 1
