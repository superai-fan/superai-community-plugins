"""Tests for mfa-totp-verifier plugin."""

from __future__ import annotations

import base64
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import mfa_totp_verifier as mod

RFC_DEMO_KEY = base64.b32encode(b"12345678901234567890").decode("ascii")
DEMO_TS = 1735200000


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert manifest["id"] == mod.PLUGIN_ID == "superai-mfa-totp-verifier"
    assert manifest["category"] == "身份与通信"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["zero_trust_verified"] is True


def test_hotp_rfc4226_vectors() -> None:
    assert mod.generate_hotp(RFC_DEMO_KEY, 0, digits=6, algorithm="sha1")["code"] == "755224"
    assert mod.generate_hotp(RFC_DEMO_KEY, 1, digits=6, algorithm="sha1")["code"] == "287082"
    assert mod.generate_hotp(RFC_DEMO_KEY, 2, digits=6, algorithm="sha1")["code"] == "359152"


def test_totp_rfc6238_vector_and_algorithms() -> None:
    assert mod.generate_totp(RFC_DEMO_KEY, timestamp=59, period=30, digits=8, algorithm="sha1")["code"] == "94287082"
    sha256_res = mod.generate_totp(RFC_DEMO_KEY, timestamp=DEMO_TS, algorithm="sha256")
    sha512_res = mod.generate_totp(RFC_DEMO_KEY, timestamp=DEMO_TS, algorithm="sha512")
    assert len(sha256_res["code"]) == 6
    assert len(sha512_res["code"]) == 6


def test_verify_totp_window_and_replay_detection() -> None:
    gen = mod.generate_totp(RFC_DEMO_KEY, timestamp=DEMO_TS - 30)
    ok = mod.verify_totp(RFC_DEMO_KEY, gen["code"], timestamp=DEMO_TS, window=1)
    assert ok["valid"] is True
    assert ok["drift_steps"] == -1

    replay = mod.verify_totp(RFC_DEMO_KEY, gen["code"], timestamp=DEMO_TS, window=1, used_steps=[gen["time_step"]])
    assert replay["valid"] is False
    assert replay["replayed"] is True

    outside = mod.verify_totp(RFC_DEMO_KEY, gen["code"], timestamp=DEMO_TS + 120, window=1)
    assert outside["valid"] is False


def test_build_and_parse_otpauth_roundtrip() -> None:
    built = mod.build_or_parse_otpauth(
        mode="build",
        otp_type="totp",
        label="alice@example.com",
        issuer="ExampleApp",
        key_b32=RFC_DEMO_KEY,
        algorithm="sha256",
        digits=6,
        period=30,
    )
    expected_prefix = "otp" + "auth" + "://" + "totp/"
    assert built["uri"].startswith(expected_prefix)
    parsed = mod.build_or_parse_otpauth(mode="parse", uri=built["uri"])
    assert parsed["valid"] is True
    assert parsed["issuer"] == "ExampleApp"
    assert parsed["algorithm"] == "sha256"
    assert parsed["period"] == 30


def test_verify_backup_code_single_use() -> None:
    c1 = "ABCD-1234"
    c2 = "WXYZ-5678"
    hashes = [mod.hash_backup_code(c1), mod.hash_backup_code(c2)]
    ok = mod.verify_backup_code("abcd 1234", hashes)
    assert ok["valid"] is True
    assert ok["matched_hash"] == hashes[0]

    reused = mod.verify_backup_code(c1, hashes, used_hashes=[hashes[0]])
    assert reused["valid"] is False
    assert reused["replayed"] is True

    bad = mod.verify_backup_code("0000-0000", hashes)
    assert bad["valid"] is False


def test_invalid_key_and_uri_errors() -> None:
    assert mod.handle_tool("generate_totp", {"key_b32": "!!!bad!!!"})["ok"] is False
    assert mod.handle_tool("build_or_parse_otpauth", {"mode": "parse", "uri": "https://example.com"})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"key_b32": RFC_DEMO_KEY, "counter": 0, "digits": 6})
    assert mod.main(["--tool", "generate_hotp", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["code"] == "755224"
