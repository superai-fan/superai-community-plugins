"""Tests for superai-huffman-arith-lab."""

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
    assert manifest["id"] == PLUGIN_ID == "superai-huffman-arith-lab"
    assert manifest["category"] == "工具与能力"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["homepage"].endswith("/plugins/huffman-arith-lab")
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 4


def test_arith_roundtrip_skewed_text() -> None:
    text = "aaaaaaaabbbccdaaaaaaaaabbbccccdddd"
    enc = handle_tool("arith_encode", {"text": text})
    assert enc["ok"] is True
    data = enc["result"]
    assert data["bits_per_symbol"] < 2.2
    dec = handle_tool("arith_decode", {"bits": data["bits"], "freqs": data["freqs"], "length": data["length"]})
    assert dec["ok"] is True
    assert dec["result"]["text"] == text


def test_arith_roundtrip_unicode() -> None:
    text = "你好世界你好算术编码测试你好"
    enc = handle_tool("arith_encode", {"text": text})
    assert enc["ok"] is True
    dec = handle_tool("arith_decode", {"bits": enc["result"]["bits"], "freqs": enc["result"]["freqs"], "length": len(text)})
    assert dec["ok"] is True
    assert dec["result"]["text"] == text


def test_arith_single_symbol_and_empty() -> None:
    single = handle_tool("arith_encode", {"text": "zzzzzzzz"})
    assert single["ok"] is True
    assert single["result"]["shannon_entropy"] == pytest.approx(0.0)
    dec = handle_tool("arith_decode", {"bits": single["result"]["bits"], "freqs": single["result"]["freqs"], "length": 8})
    assert dec["result"]["text"] == "zzzzzzzz"

    empty = handle_tool("arith_encode", {"text": ""})
    assert empty["ok"] is True
    assert empty["result"]["bit_length"] == 0


def test_rans_roundtrip_skewed() -> None:
    text = ("a" * 40 + "b" * 10 + "c" * 5 + "d" * 2) * 3
    res = handle_tool("rans_roundtrip", {"text": text})
    assert res["ok"] is True
    data = res["result"]
    assert data["exact_match"] is True
    assert data["bits_per_symbol"] < 2.0


def test_rans_roundtrip_empty() -> None:
    res = handle_tool("rans_roundtrip", {"text": ""})
    assert res["ok"] is True
    assert res["result"]["exact_match"] is True
    assert res["result"]["encoded_bytes"] == 0


def test_compare_coders_approaches_entropy() -> None:
    text = "aaaabbbccd" * 25
    res = handle_tool("compare_coders", {"text": text})
    assert res["ok"] is True
    data = res["result"]
    assert data["rans"]["exact_match"] is True
    assert data["arithmetic"]["bits_per_symbol"] < data["fixed_width_bps"]
    assert data["arithmetic"]["overhead_bps"] < 0.1


def test_error_handling_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert handle_tool("nope", {})["ok"] is False
    assert handle_tool("arith_encode", {"text": 42})["ok"] is False
    assert handle_tool("arith_decode", {"bits": "012", "freqs": {"a": 1}, "length": 1})["ok"] is False

    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 4

    rc = main(["--tool", "rans_roundtrip", "--args", '{"text":"abracadabra"}'])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["exact_match"] is True
    assert main(["--tool", "arith_encode", "--args", "{bad"]) == 1
