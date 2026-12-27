"""Tests for eval-dataset-lint plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import eval_dataset_lint as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-eval-dataset-lint"
    assert manifest["slug"] == "eval-dataset-lint"
    assert manifest["category"] == "模型与账号接入"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["license"] == "MIT"
    assert manifest["homepage"] == "https://" + "superai.fan/plugins/eval-dataset-lint"
    assert manifest["zero_trust_verified"] is True
    tags_low = [t.lower() for t in manifest["intent_tags"]]
    assert 6 <= len(tags_low) <= 10 and len(tags_low) == len(set(tags_low))


def test_audit_dataset_clean_pass() -> None:
    items = [
        {"id": "1", "prompt": "Explain binary search trees clearly.", "label": "cs", "expected": "O(log n)"},
        {"id": "2", "prompt": "Summarize quarterly cloud billing trends.", "label": "fin", "rubric": "mentions cost"},
    ]
    res = mod.audit_dataset(items)
    assert res["verdict"] == "pass"
    assert res["quality_score"] == 100


def test_audit_dataset_flags_dups_leakage_and_missing_rubric() -> None:
    items = [
        {"id": "1", "prompt": "the quick brown fox jumps over the lazy dog", "label": "a"},
        {"id": "1", "prompt": "the quick brown fox jumps over the lazy dog", "label": "a"},
        {"id": "3", "prompt": "   ", "label": "a"},
        {"id": "4", "prompt": "unique eval question about caching systems", "label": "b", "expected": "ok"},
    ]
    train = ["the quick brown fox jumps over the lazy dog in winter"]
    res = mod.audit_dataset(items, train_prompts=train, ngram_n=4)
    assert res["verdict"] == "fail"
    codes = {i["code"] for i in res["issues"]}
    assert {"empty_prompt", "missing_rubric", "duplicate_items", "train_eval_leakage"} <= codes


def test_find_duplicates_near() -> None:
    items = [
        {"id": "a", "prompt": "configure retry policy with exponential backoff"},
        {"id": "b", "prompt": "configure retry policy using exponential backoff"},
    ]
    dups = mod.find_duplicates(items, threshold=0.7)
    assert dups["near_duplicate_count"] == 1


def test_detect_leakage() -> None:
    leak = mod.detect_leakage(
        train_prompts=["how to optimize sql index performance"],
        eval_prompts=["how to optimize sql index speed", "completely unrelated poetry question"],
        n=4,
    )
    assert leak["contaminated_count"] == 1
    assert leak["leakage_rate"] == 0.5


def test_profile_distribution_imbalance() -> None:
    items = [{"prompt": "x" * 20, "label": "major"}] * 9 + [{"prompt": "y" * 200, "label": "minor"}]
    prof = mod.profile_distribution(items)
    assert prof["balanced"] is False
    assert prof["unique_labels"] == 2


def test_handle_tool_envelope_and_errors() -> None:
    ok = mod.handle_tool("profile_distribution", {"items": [{"prompt": "hi", "label": "a"}]})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID

    assert mod.handle_tool("audit_dataset", {"items": []})["ok"] is False
    assert mod.handle_tool("detect_leakage", {"train_prompts": [], "eval_prompts": [], "n": 1})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 4

    args = json.dumps({"items": [{"id": "1", "prompt": "Hello world", "expected": "ok"}]})
    assert mod.main(["--tool", "audit_dataset", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["verdict"] == "pass"
