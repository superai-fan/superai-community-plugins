"""Tests for audit-log-integrity plugin."""

from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import audit_log_integrity as mod

REQUIRED_MANIFEST_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == REQUIRED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-audit-log-integrity"
    assert manifest["slug"] == "audit-log-integrity"
    assert manifest["category"] == "安全与权限"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_build_append_and_verify_clean_chain() -> None:
    events = [
        {"action": "login", "actor": "alice"},
        {"action": "deploy", "target": "svc-a"},
        {"action": "rotate_key", "target": "k-2"},
    ]
    built = mod.build_hash_chain(events)
    assert built["checkpoint"]["length"] == 3
    appended = mod.append_event(built["entries"], {"action": "logout", "actor": "alice"})
    assert appended["checkpoint"]["length"] == 4

    ver = mod.verify_hash_chain(
        appended["entries"],
        expected_head_hash=appended["checkpoint"]["head_hash"],
        expected_merkle_root=appended["checkpoint"]["merkle_root"],
    )
    assert ver["valid"] is True
    assert ver["verdict"] == "pass"
    assert ver["anomaly_count"] == 0


def test_verify_detects_tampered_payload() -> None:
    built = mod.build_hash_chain([
        {"action": "grant", "role": "viewer"},
        {"action": "audit", "ok": True},
    ])
    tampered = copy.deepcopy(built["entries"])
    tampered[0]["event"]["role"] = "admin"
    ver = mod.verify_hash_chain(tampered)
    assert ver["valid"] is False
    assert any(a["type"] == "payload_tampered" and a["index"] == 0 for a in ver["anomalies"])


def test_verify_detects_deleted_entry() -> None:
    built = mod.build_hash_chain([{"id": 1}, {"id": 2}, {"id": 3}])
    shortened = [built["entries"][0], built["entries"][2]]
    ver = mod.verify_hash_chain(shortened)
    assert ver["valid"] is False
    types = {a["type"] for a in ver["anomalies"]}
    assert "sequence_gap_or_reorder" in types
    assert "broken_prev_link" in types


def test_verify_detects_reordered_entries() -> None:
    built = mod.build_hash_chain([{"step": "a"}, {"step": "b"}, {"step": "c"}])
    reordered = [built["entries"][1], built["entries"][0], built["entries"][2]]
    ver = mod.verify_hash_chain(reordered)
    assert ver["valid"] is False
    assert ver["anomaly_count"] >= 2


def test_verify_checkpoint_mismatch() -> None:
    built = mod.build_hash_chain([{"x": 1}])
    ver = mod.verify_hash_chain(built["entries"], expected_head_hash="f" * 64, expected_merkle_root="e" * 64)
    types = {a["type"] for a in ver["anomalies"]}
    assert "head_checkpoint_mismatch" in types
    assert "merkle_root_mismatch" in types


def test_merkle_proof_build_and_verify_all_indices() -> None:
    built = mod.build_hash_chain([{"e": i} for i in range(5)])
    root = built["checkpoint"]["merkle_root"]
    for idx in range(5):
        proof_res = mod.build_merkle_proof(built["entries"], idx)
        assert proof_res["merkle_root"] == root
        ok = mod.verify_merkle_proof(proof_res["leaf_hash"], proof_res["proof"], root)
        assert ok["valid"] is True

    bad_proof = mod.build_merkle_proof(built["entries"], 0)
    fail = mod.verify_merkle_proof("1" * 64, bad_proof["proof"], root)
    assert fail["valid"] is False
    assert fail["verdict"] == "fail"


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("build_hash_chain", {"events": [], "genesis_hash": "short"})["ok"] is False
    assert mod.handle_tool("build_merkle_proof", {"entries": [], "index": 0})["ok"] is False
    assert mod.handle_tool("verify_merkle_proof", {"leaf_hash": "bad", "proof": [], "expected_root": "0" * 64})["ok"] is False

    out = mod.handle_tool("build_hash_chain", {"events": [{"ok": True}]})
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["tool"] == "build_hash_chain"

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "build_hash_chain", "--args", json.dumps({"events": [{"action": "ping"}]})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["checkpoint"]["length"] == 1
    assert mod.main(["--tool", "build_hash_chain", "--args", "{bad"]) == 2
