"""Tests for superai-lz77-deflate-lab."""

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
    assert manifest["id"] == PLUGIN_ID == "superai-lz77-deflate-lab"
    assert manifest["category"] == "工具与能力"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["homepage"].endswith("/plugins/lz77-deflate-lab")
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 5


def test_compress_and_decompress_repetitive() -> None:
    text = "abracadabraabracadabraabracadabra"
    enc = handle_tool("compress_lz77", {"text": text, "window_size": 32, "lookahead_size": 32})
    assert enc["ok"] is True
    tokens = enc["result"]["tokens"]
    assert len(tokens) < len(text)
    dec = handle_tool("decompress_lz77", {"tokens": tokens})
    assert dec["ok"] is True
    assert dec["result"]["text"] == text


def test_overlapping_copy_rle_roundtrip() -> None:
    text = "A" * 40 + "B" * 20
    res = handle_tool("verify_roundtrip", {"text": text, "window_size": 8, "lookahead_size": 32})
    assert res["ok"] is True
    assert res["result"]["exact_match"] is True
    assert res["result"]["token_count"] <= 6


def test_empty_and_unicode_roundtrip() -> None:
    empty = handle_tool("verify_roundtrip", {"text": ""})
    assert empty["ok"] is True
    assert empty["result"]["exact_match"] is True
    assert empty["result"]["token_count"] == 0

    uni = "你好世界你好世界测试数据测试数据"
    r_uni = handle_tool("verify_roundtrip", {"text": uni})
    assert r_uni["ok"] is True
    assert r_uni["result"]["exact_match"] is True


def test_analyze_tokens_histogram() -> None:
    text = "the quick brown fox jumps over the quick brown dog"
    res = handle_tool("analyze_tokens", {"text": text, "window_size": 64})
    assert res["ok"] is True
    data = res["result"]
    assert data["backref_tokens"] >= 1
    assert data["matched_chars"] > 0
    assert data["max_match_length"] >= 10
    assert sum(data["match_length_histogram"].values()) == data["backref_tokens"]


def test_sweep_windows_improves_or_matches() -> None:
    pattern = "0123456789abcdef" * 4
    res = handle_tool("sweep_windows", {"text": pattern, "windows": [4, 8, 16, 64]})
    assert res["ok"] is True
    data = res["result"]
    assert len(data["results"]) == 4
    by_win = {r["window_size"]: r["compression_ratio"] for r in data["results"]}
    assert by_win[64] > by_win[4]


def test_decompress_object_tokens() -> None:
    tokens = [
        {"offset": 0, "length": 0, "next": "a"},
        {"offset": 0, "length": 0, "next": "b"},
        {"offset": 2, "length": 4, "next": None},
    ]
    res = handle_tool("decompress_lz77", {"tokens": tokens})
    assert res["ok"] is True
    assert res["result"]["text"] == "ababab"


def test_error_handling_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert handle_tool("nope", {})["ok"] is False
    assert handle_tool("compress_lz77", {"text": 123})["ok"] is False
    assert handle_tool("decompress_lz77", {"tokens": [[5, 2, "a"]]})["ok"] is False
    assert handle_tool("sweep_windows", {"text": "abc", "windows": []})["ok"] is False

    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    rc = main(["--tool", "verify_roundtrip", "--args", '{"text":"abcabcabc"}'])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["exact_match"] is True
    assert main(["--tool", "compress_lz77", "--args", "{bad"]) == 1
