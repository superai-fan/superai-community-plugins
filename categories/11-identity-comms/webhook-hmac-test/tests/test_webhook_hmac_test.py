"""Tests for webhook-hmac-test plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import webhook_hmac_test as mod

DEMO_KEY = "demo-webhook-test-key-only"
DEMO_KEY_ALT = "demo-rotation-secondary-only"
NOW = 1767225600
BODY = '{"event":"invoice.paid","amount":100}'


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-webhook-hmac-test"
    assert manifest["category"] == "身份与通信"
    assert manifest["execution_mode"] == "local_bridge"
    assert len({t.lower() for t in manifest["intent_tags"]}) == len(manifest["intent_tags"])


def test_generate_and_verify_full_suite() -> None:
    suite = mod.generate_contract_suite(BODY, DEMO_KEY, NOW, tolerance_seconds=300, algorithm="sha256")
    assert suite["vector_count"] == 9
    for vec in suite["vectors"]:
        res = mod.verify_test_vector(
            vec["body"],
            vec["headers"],
            [DEMO_KEY],
            NOW,
            tolerance_seconds=300,
            algorithm="sha256",
            seen_ids=vec["seen_ids"],
        )
        assert res["accepted"] is vec["expected_accept"]
        assert res["reason"] == vec["expected_reason"]


def test_sha512_suite_support() -> None:
    suite = mod.generate_contract_suite(BODY, DEMO_KEY, NOW, algorithm="sha512")
    first = suite["vectors"][0]
    res = mod.verify_test_vector(first["body"], first["headers"], [DEMO_KEY], NOW, algorithm="sha512")
    assert res["accepted"] is True


def test_build_rotation_vectors() -> None:
    rot = mod.build_rotation_vectors(BODY, DEMO_KEY, DEMO_KEY_ALT, now_ts=NOW)
    assert rot["vector_count"] == 4
    for vec in rot["vectors"]:
        res = mod.verify_test_vector(vec["body"], vec["headers"], [DEMO_KEY, DEMO_KEY_ALT], NOW)
        assert res["accepted"] is vec["expected_accept"]


def test_score_verifier_results() -> None:
    suite = mod.generate_contract_suite(BODY, DEMO_KEY, NOW)
    observed = {v["id"]: v["expected_accept"] for v in suite["vectors"]}
    ok_score = mod.score_verifier_results(suite["vectors"], observed)
    assert ok_score["all_passed"] is True
    assert ok_score["pass_rate_pct"] == 100.0

    observed["tampered_body"] = True
    bad_score = mod.score_verifier_results(suite["vectors"], observed)
    assert bad_score["all_passed"] is False
    assert bad_score["failed"] == 1


def test_render_suite_markdown() -> None:
    suite = mod.generate_contract_suite(BODY, DEMO_KEY, NOW)
    md = mod.render_suite_markdown(suite, title="HMAC Suite")
    assert "# HMAC Suite" in md["content"]
    assert "`valid_baseline`" in md["content"]
    assert "`expired_timestamp`" in md["content"]


def test_validation_errors() -> None:
    assert mod.handle_tool("generate_contract_suite", {"body": "", "demo_key": DEMO_KEY, "now_ts": NOW})["ok"] is False
    assert mod.handle_tool("verify_test_vector", {"body": BODY, "headers": {}, "active_keys": [], "now_ts": NOW})["ok"] is False
    assert mod.handle_tool("unknown_tool", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main([
        "--tool", "generate_contract_suite",
        "--args", json.dumps({"body": BODY, "demo_key": DEMO_KEY, "now_ts": NOW}),
    ]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["vector_count"] == 9
