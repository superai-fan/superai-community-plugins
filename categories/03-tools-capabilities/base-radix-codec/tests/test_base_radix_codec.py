"""Tests for base-radix-codec plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import base_radix_codec as mod


def test_manifest_strict_v2() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-base-radix-codec"
    assert manifest["category"] == "工具与能力"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_convert_radix_and_endianness() -> None:
    res = mod.convert_radix("0x0102", to_base=16, byte_width=2)
    assert res["decimal"] == 258
    assert res["big_endian_hex"] == "01 02"
    assert res["little_endian_hex"] == "02 01"
    assert mod.convert_radix("z", from_base=36)["decimal"] == 35


def test_base32_and_base58_roundtrip() -> None:
    b32_enc = mod.encode_decode_bytes("hello", codec="base32", mode="encode")
    assert b32_enc["output"] == "NBSWY3DP"
    b32_dec = mod.encode_decode_bytes(b32_enc["output"], codec="base32", mode="decode")
    assert b32_dec["utf8"] == "hello"

    b58_enc = mod.encode_decode_bytes("000102ff", codec="base58", mode="encode", input_encoding="hex")
    assert b58_enc["output"].startswith("1")
    b58_dec = mod.encode_decode_bytes(b58_enc["output"], codec="base58", mode="decode")
    assert b58_dec["hex"] == "000102ff"


def test_varint_zigzag_and_vlq_roundtrip() -> None:
    vi = mod.varint_codec("encode", "varint", value=300)
    assert vi["hex"] == "ac 02"
    assert mod.varint_codec("decode", "varint", hex_bytes=vi["hex"])["value"] == 300

    zz = mod.varint_codec("encode", "zigzag", value=-42)
    assert mod.varint_codec("decode", "zigzag", hex_bytes=zz["hex"])["value"] == -42

    vlq = mod.varint_codec("encode", "vlq", value=16384)
    assert mod.varint_codec("decode", "vlq", hex_bytes=vlq["hex"])["value"] == 16384


def test_inspect_bitmask_flags() -> None:
    flags = {"READ": 1, "WRITE": 2, "EXEC": 4, "ADMIN": 8}
    res = mod.inspect_bitmask("0b0101", bit_width=8, flags=flags)
    assert res["decimal"] == 5
    assert res["set_bits"] == [0, 2]
    assert res["popcount"] == 2
    assert res["active_flags"] == ["READ", "EXEC"]
    assert res["complement_hex"] == "0xfa"


def test_format_hex_dump() -> None:
    res = mod.format_hex_dump("Hi!\n\x00A", bytes_per_line=8)
    assert res["byte_length"] == 6
    assert "48 69 21 0a 00 41" in res["dump"]
    assert "|Hi!..A|" in res["dump"]


def test_negative_and_boundary_errors() -> None:
    assert mod.handle_tool("convert_radix", {"value": "10", "from_base": 40})["ok"] is False
    assert mod.handle_tool("encode_decode_bytes", {"data": "0!?", "codec": "base58", "mode": "decode"})["ok"] is False
    assert mod.handle_tool("varint_codec", {"mode": "encode", "encoding": "varint", "value": -1})["ok"] is False
    assert mod.handle_tool("varint_codec", {"mode": "decode", "encoding": "varint", "hex_bytes": "80"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"value": 255})
    assert mod.main(["--tool", "convert_radix", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["hex"] == "0xff"
