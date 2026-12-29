"""Tests for rle-huffman-codec plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import rle_huffman_codec as mod


def test_manifest_strict_v2() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-rle-huffman-codec"
    assert manifest["category"] == "工具与能力"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_rle_roundtrip() -> None:
    enc = mod.rle_codec("encode", text="aaabbbccdaa")
    assert enc["run_count"] == 5
    dec = mod.rle_codec("decode", runs=enc["runs"])
    assert dec["text"] == "aaabbbccdaa"


def test_mtf_roundtrip() -> None:
    enc = mod.mtf_codec("encode", text="bananaaa")
    assert enc["zero_count"] >= 2
    dec = mod.mtf_codec("decode", indices=enc["indices"])
    assert dec["text"] == "bananaaa"


def test_bwt_roundtrip_and_run_reduction() -> None:
    sample = "abracadabra" * 3
    enc = mod.bwt_codec("encode", text=sample)
    assert enc["runs_after"] <= enc["runs_before"]
    dec = mod.bwt_codec("decode", transformed=enc["transformed"], primary_index=enc["primary_index"])
    assert dec["text"] == sample


def test_huffman_canonical_roundtrip() -> None:
    sample = "abracadabra!"
    enc = mod.huffman_codec("encode", text=sample)
    assert enc["avg_bits_per_symbol"] >= enc["entropy_bits_per_symbol"] - 1e-4
    dec = mod.huffman_codec("decode", bitstring=enc["bitstring"], codebook=enc["codebook"])
    assert dec["text"] == sample


def test_compare_pipeline() -> None:
    res = mod.compare_pipeline("the quick brown fox jumps over the lazy dog " * 3)
    assert res["entropy_lower_bound_bytes"] <= res["huffman_encoded_bytes"]
    assert res["bwt_mtf_zero_ratio"] > 0


def test_error_handling_and_envelope() -> None:
    assert mod.handle_tool("rle_codec", {"mode": "decode", "runs": [["a", -1]]})["ok"] is False
    assert mod.handle_tool("bwt_codec", {"mode": "decode", "transformed": "abc", "primary_index": 9})["ok"] is False
    assert mod.handle_tool("huffman_codec", {"mode": "decode", "bitstring": "102", "codebook": {"a": "0"}})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    ok = mod.handle_tool("bwt_codec", {"mode": "encode", "text": "aba"})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["tool"] == "bwt_codec"


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"mode": "encode", "text": "aaab"})
    assert mod.main(["--tool", "rle_codec", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["runs"] == [["a", 3], ["b", 1]]
