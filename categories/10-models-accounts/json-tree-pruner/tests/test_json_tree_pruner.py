"""Tests for json-tree-pruner plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import json_tree_pruner as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-json-tree-pruner"
    assert manifest["slug"] == "json-tree-pruner"
    assert manifest["category"] == "模型与账号接入"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["license"] == "MIT"
    assert manifest["homepage"] == "https://" + "superai.fan/plugins/json-tree-pruner"
    assert manifest["zero_trust_verified"] is True
    assert 6 <= len(manifest["intent_tags"]) <= 10


def test_prune_json_arrays_strings_keys_and_depth() -> None:
    data = {
        "a": 1, "b": 2, "c": 3, "id": "keep-me",
        "long": "x" * 200,
        "items": list(range(10)),
        "deep": {"l1": {"l2": {"l3": {"val": 99}}}},
    }
    res = mod.prune_json(data, max_depth=3, array_head=2, array_tail=1, max_keys=4, max_str_len=20, priority_keys=["id", "long", "items", "deep"])
    p = res["pruned"]
    assert p["id"] == "keep-me"
    assert p["__omitted_keys__"] == 3
    assert len(p["items"]) == 4
    assert "omitted" in p["items"][2]
    assert "[+180 chars]" in p["long"]
    assert res["telemetry"]["reduction_pct"] > 30.0


def test_fit_token_budget_converges() -> None:
    big = {"id": "job-1", "rows": [{"k": f"value-{i}" * 5} for i in range(40)]}
    res = mod.fit_token_budget(big, target_tokens=150)
    assert res["fits_budget"] is True
    assert res["telemetry"]["after_tokens"] <= 150


def test_fit_token_budget_small_noop() -> None:
    small = {"ok": True}
    res = mod.fit_token_budget(small, target_tokens=500)
    assert res["fits_budget"] is True
    assert res["profile_used"] == "none_needed"


def test_profile_json_tree() -> None:
    data = {"small": 1, "heavy": ["word " * 10 for _ in range(10)]}
    prof = mod.profile_json_tree(data, top_n=3)
    assert prof["max_depth"] >= 2
    assert prof["node_count"] > 10
    assert prof["heaviest_paths"][0]["path"] == "$"


def test_extract_skeleton() -> None:
    data = {"user": {"name": "Ada", "scores": [1, 2, 3]}}
    sk = mod.extract_skeleton(data, max_depth=3)["skeleton"]
    assert sk["user"]["name"] == "str(3)"
    assert sk["user"]["scores"]["list_len"] == 3


def test_handle_tool_envelope_and_errors() -> None:
    ok = mod.handle_tool("extract_skeleton", {"data": {"a": 1}})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID

    assert mod.handle_tool("prune_json", {"data": {}, "max_depth": 0})["ok"] is False
    assert mod.handle_tool("fit_token_budget", {"data": {}, "target_tokens": 2})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 4

    args = json.dumps({"data": {"items": [1, 2, 3, 4, 5]}, "array_head": 1, "array_tail": 1})
    assert mod.main(["--tool", "prune_json", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["telemetry"]["array_items_dropped"] == 3
