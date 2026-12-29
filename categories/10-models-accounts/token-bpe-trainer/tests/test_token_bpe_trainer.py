"""Tests for superai-token-bpe-trainer."""

from __future__ import annotations

import json
from pathlib import Path

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main

ROOT = Path(__file__).resolve().parent.parent

SAMPLE_CORPUS = [
    "low lower lowest low lower lowest",
    "new newer newest new newer newest",
    "wider widest wider widest hello world",
]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == PLUGIN_ID == "superai-token-bpe-trainer"
    assert manifest["slug"] == "token-bpe-trainer"
    assert manifest["category"] == "模型与账号接入"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["homepage"] == "https://" + "superai.fan/plugins/token-bpe-trainer"
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10 and len({t.lower() for t in tags}) == len(tags)
    assert all(len(t) <= 40 for t in tags)
    assert 12 <= len(manifest["summary_en"]) <= 280
    assert 8 <= len(manifest["summary_zh"]) <= 200
    assert len(TOOL_SPEC) == 4


def test_train_bpe_learns_merges_and_compresses() -> None:
    res = handle_tool("train_bpe", {"corpus": SAMPLE_CORPUS, "num_merges": 16, "min_freq": 2})
    assert res["ok"] is True
    body = res["result"]
    assert body["merges_learned"] == 16
    assert body["model"]["vocab_size"] == 272
    assert body["encoded_tokens"] < body["raw_bytes"]
    assert body["compression_ratio"] > 1.5
    assert len(body["top_merges"]) == 12


def test_encode_decode_roundtrip_ascii_and_unicode() -> None:
    corpus = ["模型接入模型接入 hello world hello world"]
    trained = handle_tool("train_bpe", {"corpus": corpus, "num_merges": 12})
    assert trained["ok"] is True
    model = trained["result"]["model"]

    sample = "模型接入 hello 🚀 world!"
    enc = handle_tool("encode_text", {"model": model, "text": sample, "include_pieces": True})
    assert enc["ok"] is True
    assert enc["result"]["token_count"] < enc["result"]["raw_bytes"]
    assert len(enc["result"]["pieces"]) == enc["result"]["token_count"]

    dec = handle_tool("decode_tokens", {"model": model, "token_ids": enc["result"]["token_ids"]})
    assert dec["ok"] is True
    assert dec["result"]["text"] == sample


def test_encode_empty_and_zero_merges() -> None:
    model = {"base_vocab_size": 256, "vocab_size": 256, "merges": []}
    enc = handle_tool("encode_text", {"model": model, "text": "abc"})
    assert enc["ok"] is True
    assert enc["result"]["token_ids"] == [97, 98, 99]
    assert enc["result"]["compression_ratio"] == 1.0

    empty = handle_tool("encode_text", {"model": model, "text": ""})
    assert empty["ok"] is True
    assert empty["result"]["token_ids"] == []
    assert empty["result"]["token_count"] == 0


def test_compare_vocab_sizes_monotonic_compression() -> None:
    res = handle_tool(
        "compare_vocab_sizes",
        {
            "corpus": SAMPLE_CORPUS,
            "eval_texts": ["low lower lowest new newer"],
            "merge_budgets": [0, 6, 14],
        },
    )
    assert res["ok"] is True
    rows = res["result"]["comparisons"]
    assert [r["merge_budget"] for r in rows] == [0, 6, 14]
    assert rows[0]["total_tokens"] >= rows[1]["total_tokens"] >= rows[2]["total_tokens"]
    assert rows[2]["compression_ratio"] > rows[0]["compression_ratio"]
    assert res["result"]["best_vocab_size"] == rows[2]["vocab_size"]


def test_determinism_on_repeated_training() -> None:
    r1 = handle_tool("train_bpe", {"corpus": SAMPLE_CORPUS, "num_merges": 10})
    r2 = handle_tool("train_bpe", {"corpus": SAMPLE_CORPUS, "num_merges": 10})
    assert r1["result"]["model"]["merges"] == r2["result"]["model"]["merges"]


def test_error_handling() -> None:
    assert handle_tool("no_tool", {})["ok"] is False
    assert handle_tool("train_bpe", {"corpus": []})["ok"] is False
    assert handle_tool("train_bpe", {"corpus": ["aa"], "min_freq": 1})["ok"] is False
    assert handle_tool("decode_tokens", {"model": {"merges": []}, "token_ids": [999]})["ok"] is False
    assert handle_tool("decode_tokens", {"model": {"merges": []}, "token_ids": [True]})["ok"] is False
    assert handle_tool("compare_vocab_sizes", {"corpus": ["ab"], "merge_budgets": []})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert len(listed["tools"]) == 4

    rc = main(["--tool", "train_bpe", "--args", json.dumps({"corpus": ["ababab"], "num_merges": 3})])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["merges_learned"] >= 1
    assert main(["--tool", "train_bpe", "--args", "{bad"]) == 1
