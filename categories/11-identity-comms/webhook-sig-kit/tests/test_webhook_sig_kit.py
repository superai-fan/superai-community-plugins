"""Tests for webhook-sig-kit plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import webhook_sig_kit as mod

DEMO_KEY = "demo-signing-key-unit-test-only"
DEMO_OLD_KEY = "demo-retiring-key-unit-test-only"
DEMO_REVOKED_KEY = "demo-revoked-key-unit-test-only"
BASE_TS = 1735200000


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert manifest["id"] == mod.PLUGIN_ID == "superai-webhook-sig-kit"
    assert manifest["category"] == "身份与通信"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["zero_trust_verified"] is True


def test_sign_and_verify_all_schemes_sha256_and_sha512() -> None:
    payload = '{"event":"order.paid","id":"evt_01"}'
    for alg in ("sha256", "sha512"):
        for scheme in ("raw", "prefixed", "timestamped"):
            signed = mod.sign_webhook(payload, DEMO_KEY, algorithm=alg, scheme=scheme, timestamp=BASE_TS)
            verified = mod.verify_webhook(
                payload,
                signed["signature_header"],
                DEMO_KEY,
                algorithm=alg,
                scheme="auto",
                now_timestamp=BASE_TS + 10,
            )
            assert verified["valid"] is True
            assert verified["scheme"] == scheme
            assert verified["algorithm"] == alg


def test_anti_replay_expired_and_future_skew() -> None:
    payload = '{"event":"ping"}'
    signed = mod.sign_webhook(payload, DEMO_KEY, timestamp=BASE_TS)

    expired = mod.verify_webhook(payload, signed["signature_header"], DEMO_KEY, now_timestamp=BASE_TS + 301, max_age_seconds=300)
    assert expired["valid"] is False
    assert "expired" in expired["reason"]

    skewed = mod.verify_webhook(payload, signed["signature_header"], DEMO_KEY, now_timestamp=BASE_TS - 120, max_future_skew_seconds=60)
    assert skewed["valid"] is False
    assert "future" in skewed["reason"]

    ext_ok = mod.sign_webhook(f"{BASE_TS}.{payload}", DEMO_KEY, scheme="raw")
    verified_ext = mod.verify_webhook(payload, ext_ok["signature_header"], DEMO_KEY, now_timestamp=BASE_TS + 5, timestamp_header=str(BASE_TS))
    assert verified_ext["valid"] is True


def test_multi_v1_timestamped_header_and_tampered_payload() -> None:
    payload = '{"event":"deploy"}'
    wrong = mod.sign_webhook(payload, DEMO_OLD_KEY, timestamp=BASE_TS)["digest"]
    right = mod.sign_webhook(payload, DEMO_KEY, timestamp=BASE_TS)["digest"]
    header = f"t={BASE_TS},v1={wrong},v1={right}"
    res = mod.verify_webhook(payload, header, DEMO_KEY, now_timestamp=BASE_TS + 2)
    assert res["valid"] is True
    assert res["matched_v1_index"] == 1

    tampered = mod.verify_webhook(payload + "!", header, DEMO_KEY, now_timestamp=BASE_TS + 2)
    assert tampered["valid"] is False
    assert tampered["reason"] == "signature_mismatch"


def test_verify_with_rotation_active_retiring_and_revoked() -> None:
    payload = '{"event":"invoice.created"}'
    keys = [
        {"id": "k-new", "key": DEMO_KEY, "status": "active"},
        {"id": "k-old", "key": DEMO_OLD_KEY, "status": "retiring"},
        {"id": "k-dead", "key": DEMO_REVOKED_KEY, "status": "revoked"},
    ]
    sig_new = mod.sign_webhook(payload, DEMO_KEY, timestamp=BASE_TS)["signature_header"]
    res_new = mod.verify_with_rotation(payload, sig_new, keys, now_timestamp=BASE_TS + 5)
    assert res_new["valid"] is True
    assert res_new["matched_key_id"] == "k-new"
    assert res_new["rotation_warning"] is None
    assert res_new["skipped_revoked"] == 1

    sig_old = mod.sign_webhook(payload, DEMO_OLD_KEY, timestamp=BASE_TS)["signature_header"]
    res_old = mod.verify_with_rotation(payload, sig_old, keys, now_timestamp=BASE_TS + 5)
    assert res_old["valid"] is True
    assert res_old["matched_key_id"] == "k-old"
    assert "retiring" in res_old["rotation_warning"]

    sig_dead = mod.sign_webhook(payload, DEMO_REVOKED_KEY, timestamp=BASE_TS)["signature_header"]
    res_dead = mod.verify_with_rotation(payload, sig_dead, keys, now_timestamp=BASE_TS + 5)
    assert res_dead["valid"] is False


def test_inspect_signature_header() -> None:
    sig_ts = mod.sign_webhook("body", DEMO_KEY, timestamp=BASE_TS)["signature_header"]
    info = mod.inspect_signature_header(sig_ts)
    assert info["valid_structure"] is True
    assert info["details"]["scheme"] == "timestamped"
    assert info["details"]["inferred_algorithms"] == ["sha256"]

    bad = mod.inspect_signature_header("t=notnum,v1=zz!!")
    assert bad["valid_structure"] is False
    assert len(bad["warnings"]) >= 2


def test_generate_test_vectors_roundtrip() -> None:
    pack = mod.generate_test_vectors(signing_key=DEMO_KEY, timestamp=BASE_TS, algorithm="sha256")
    assert len(pack["vectors"]) == 7
    for vec in pack["vectors"]:
        res = mod.verify_webhook(
            vec["payload"],
            vec["signature_header"],
            DEMO_KEY,
            algorithm=pack["algorithm"],
            now_timestamp=pack["now_timestamp"],
            max_age_seconds=pack["max_age_seconds"],
        )
        assert res["valid"] is vec["expected_valid"], f"Failed vector {vec['case']}"


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("sign_webhook", {"payload": "x", "signing_key": DEMO_KEY, "algorithm": "md5"})["ok"] is False
    assert mod.handle_tool("verify_with_rotation", {"payload": "x", "signature_header": "ab", "keys": []})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "inspect_signature_header", "--args", json.dumps({"signature_header": "sha256=" + "a" * 64})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["details"]["prefix"] == "sha256"
