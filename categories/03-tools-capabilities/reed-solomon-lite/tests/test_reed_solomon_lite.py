"""Tests for superai-reed-solomon-lite."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main

PLUGIN_DIR = Path(__file__).resolve().parent.parent


def test_manifest_contract() -> None:
    manifest = json.loads((PLUGIN_DIR / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id",
        "slug",
        "name_en",
        "name_zh",
        "version",
        "category",
        "execution_mode",
        "compat",
        "license",
        "intent_tags",
        "summary_en",
        "summary_zh",
        "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == PLUGIN_ID == "superai-reed-solomon-lite"
    assert manifest["category"] == "工具与能力"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["homepage"].endswith("/plugins/reed-solomon-lite")
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 5


def test_rs_encode_decode_clean() -> None:
    enc = handle_tool("rs_encode", {"text": "hello world", "nsym": 6})
    assert enc["ok"] is True
    cw = enc["result"]["codeword"]
    dec = handle_tool("rs_decode", {"codeword": cw, "nsym": 6})
    assert dec["ok"] is True
    assert dec["result"]["text"] == "hello world"
    assert dec["result"]["errors_corrected"] == 0


def test_rs_corrects_multiple_byte_errors() -> None:
    enc = handle_tool("rs_encode", {"text": "SuperAI FEC test!", "nsym": 8})
    cw = list(enc["result"]["codeword"])
    for pos, mask in [(0, 0xFF), (4, 0x3C), (10, 0x81), (len(cw) - 1, 0x55)]:
        cw[pos] ^= mask
    dec = handle_tool("rs_decode", {"codeword": cw, "nsym": 8})
    assert dec["ok"] is True
    assert dec["result"]["text"] == "SuperAI FEC test!"
    assert dec["result"]["errors_corrected"] == 4


def test_rs_rejects_excess_errors() -> None:
    enc = handle_tool("rs_encode", {"text": "payload", "nsym": 4})
    cw = list(enc["result"]["codeword"])
    cw[0] ^= 0x01
    cw[1] ^= 0x02
    cw[2] ^= 0x03
    dec = handle_tool("rs_decode", {"codeword": cw, "nsym": 4})
    assert dec["ok"] is False


def test_simulate_burst_error_within_and_beyond_budget() -> None:
    ok_sim = handle_tool("simulate_burst_error", {"text": "telemetry", "nsym": 6, "corrupt_indices": [1, 3, 5]})
    assert ok_sim["ok"] is True
    assert ok_sim["result"]["recovered"] is True

    fail_sim = handle_tool("simulate_burst_error", {"text": "telemetry", "nsym": 4, "corrupt_indices": [0, 1, 2]})
    assert fail_sim["ok"] is True
    assert fail_sim["result"]["recovered"] is False


def test_hamming_secded_single_correction_and_double_detection() -> None:
    enc = handle_tool("hamming_secded_encode", {"nibbles": [0b1010, 0b0111], "secded": True})
    assert enc["ok"] is True
    c0, c1 = enc["result"]["codewords"]
    # Flip 1 bit in c0, flip 2 bits in c1
    dec = handle_tool("hamming_secded_decode", {"codewords": [c0 ^ (1 << 2), c1 ^ (1 << 0) ^ (1 << 4)], "secded": True})
    assert dec["ok"] is True
    assert dec["result"]["decoded_nibbles"] == [0b1010, None]
    assert dec["result"]["corrected_count"] == 1
    assert dec["result"]["double_error_count"] == 1


def test_hamming_74_roundtrip() -> None:
    enc = handle_tool("hamming_secded_encode", {"nibbles": list(range(16)), "secded": False})
    assert enc["ok"] is True
    corrupted = [cw ^ (1 << (i % 7)) for i, cw in enumerate(enc["result"]["codewords"])]
    dec = handle_tool("hamming_secded_decode", {"codewords": corrupted, "secded": False})
    assert dec["ok"] is True
    assert dec["result"]["decoded_nibbles"] == list(range(16))


def test_error_handling_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert handle_tool("nope", {})["ok"] is False
    assert handle_tool("rs_encode", {"nsym": 1, "text": "a"})["ok"] is False
    assert handle_tool("hamming_secded_encode", {"nibbles": [16]})["ok"] is False

    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    rc = main(["--tool", "rs_encode", "--args", '{"text":"hi","nsym":4}'])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert len(out["result"]["codeword"]) == 6
    assert main(["--tool", "rs_encode", "--args", "{bad"]) == 1
