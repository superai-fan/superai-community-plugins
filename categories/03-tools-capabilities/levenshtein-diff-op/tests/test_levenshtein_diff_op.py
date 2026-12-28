"""Tests for levenshtein-diff-op plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import levenshtein_diff_op as mod


def test_manifest_strict_v2() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-levenshtein-diff-op"
    assert manifest["category"] == "工具与能力"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_edit_script_and_replay_roundtrip() -> None:
    sc = mod.edit_script("kitten", "sitting", allow_swap=False)
    assert sc["distance"] == 3
    replayed = mod.apply_edit_script("kitten", sc["ops"])
    assert replayed["result"] == "sitting"

    sw = mod.edit_script("ca", "ac", allow_swap=True)
    assert sw["distance"] == 1
    assert sw["ops"][0]["op"] == "swap"
    assert mod.apply_edit_script("ca", sw["ops"])["result"] == "ac"


def test_apply_edit_script_mismatch_rejected() -> None:
    sc = mod.edit_script("abc", "axc")
    out = mod.handle_tool("apply_edit_script", {"source": "zzz", "ops": sc["ops"]})
    assert out["ok"] is False
    assert "mismatch" in out["error"]


def test_lcs_alignment() -> None:
    res = mod.lcs_alignment("ABCBDAB", "BDCABA")
    assert res["lcs_length"] == 4
    assert res["source_coverage"] == round(4 / 7, 4)


def test_word_level_diff() -> None:
    res = mod.word_level_diff("fast red fox", "quick red dog")
    assert res["equal"] is False
    assert "[-fast-]{+quick+}" in res["inline_markup"]
    assert "[-fox-]{+dog+}" in res["inline_markup"]


def test_similarity_matrix() -> None:
    res = mod.similarity_matrix(["apple", "aple", "zebra"])
    assert res["closest_pair"]["a"] == "apple" and res["closest_pair"]["b"] == "aple"
    assert res["farthest_pair"]["b"] == "zebra"
    assert res["distance_matrix"][0][0] == 0


def test_error_handling_and_envelope() -> None:
    assert mod.handle_tool("similarity_matrix", {"items": []})["ok"] is False
    assert mod.handle_tool("apply_edit_script", {"source": "a", "ops": [{"op": "bogus"}]})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    ok = mod.handle_tool("edit_script", {"source": "a", "target": "a"})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["tool"] == "edit_script"
    assert ok["result"]["distance"] == 0


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"source": "abc", "target": "abd"})
    assert mod.main(["--tool", "edit_script", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["distance"] == 1
