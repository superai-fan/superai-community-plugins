"""Tests for base58-bech32-kit plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import base58_bech32_kit as mod


def test_manifest_strict_v2() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-base58-bech32-kit"
    assert manifest["category"] == "工具与能力"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_base58check_roundtrip_and_tamper_detect() -> None:
    enc = mod.base58check_codec("encode", version_byte=0, hex_bytes="62e907b15cbf27d5425399ebf6f0fb50ebb88f18")
    dec = mod.base58check_codec("decode", encoded=enc["encoded"])
    assert dec["valid"] is True
    assert dec["version_byte"] == 0
    assert dec["payload_hex"] == "62e907b15cbf27d5425399ebf6f0fb50ebb88f18"

    tampered = enc["encoded"][:-1] + ("1" if enc["encoded"][-1] != "1" else "2")
    assert mod.handle_tool("base58check_codec", {"mode": "decode", "encoded": tampered})["ok"] is False


def test_bech32_and_bech32m_roundtrip() -> None:
    enc_m = mod.bech32_codec("encode", hrp="demo", hex_bytes="751e76e8199196d454941c45d1b3a323", variant="bech32m")
    dec_m = mod.bech32_codec("decode", encoded=enc_m["encoded"])
    assert dec_m["valid"] is True
    assert dec_m["hrp"] == "demo"
    assert dec_m["variant"] == "bech32m"
    assert dec_m["payload_hex"] == "751e76e8199196d454941c45d1b3a323"

    enc_b = mod.bech32_codec("encode", hrp="test", hex_bytes="01020304", variant="bech32")
    assert mod.bech32_codec("decode", encoded=enc_b["encoded"])["variant"] == "bech32"


def test_checksum_luhn_damm_mod97_crc_adler() -> None:
    luhn = mod.checksum_compute("luhn", "7992739871")
    assert luhn["check_digit"] == 3
    assert mod.checksum_compute("luhn", luhn["complete"], verify=True)["valid"] is True

    damm = mod.checksum_compute("damm", "572")
    assert damm["check_digit"] == 4
    assert mod.checksum_compute("damm", damm["complete"], verify=True)["valid"] is True

    mod97 = mod.checksum_compute("mod97", "123456")
    assert mod.checksum_compute("mod97", mod97["complete"], verify=True)["valid"] is True

    assert len(mod.checksum_compute("crc32", "hello")["hex"]) == 8
    assert len(mod.checksum_compute("adler32", "hello")["hex"]) == 8


def test_diagnose_check_digit_finds_transposition() -> None:
    res = mod.diagnose_check_digit("damm", "5274")  # swapped 7 and 2 from valid 5724
    assert res["valid"] is False
    assert any(fix["candidate"] == "5724" for fix in res["transposition_fixes"])


def test_verify_encoding_batch() -> None:
    ok_luhn = mod.checksum_compute("luhn", "7992739871")["complete"]
    res = mod.verify_encoding_batch("luhn", [ok_luhn, "79927398710"])
    assert res["valid_count"] == 1
    assert res["invalid_count"] == 1


def test_error_handling_and_envelope() -> None:
    assert mod.handle_tool("bech32_codec", {"mode": "decode", "encoded": "Demo1abc"})["ok"] is False
    assert mod.handle_tool("checksum_compute", {"algorithm": "luhn", "data": "abc"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    ok = mod.handle_tool("checksum_compute", {"algorithm": "crc32", "data": "test"})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["tool"] == "checksum_compute"


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"algorithm": "luhn", "data": "7992739871"})
    assert mod.main(["--tool", "checksum_compute", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["check_digit"] == 3
