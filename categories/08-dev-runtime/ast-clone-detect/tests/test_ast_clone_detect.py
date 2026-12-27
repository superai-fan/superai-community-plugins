"""Tests for superai-ast-clone-detect."""

from __future__ import annotations

import json
from pathlib import Path

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main

PLUGIN_DIR = Path(__file__).resolve().parents[1]
EXPECTED_MANIFEST_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}

_CLONE_SAMPLE = (
    "def sum_orders(orders):\n"
    "    total = 0\n"
    "    for item in orders:\n"
    "        total += item.price\n"
    "    return total\n\n"
    "def sum_invoices(invoices):\n"
    "    acc = 0\n"
    "    for row in invoices:\n"
    "        acc += row.price\n"
    "    return acc\n\n"
    "def diff_fn(a, b):\n"
    "    return a - b\n"
)


def test_manifest_contract() -> None:
    data = json.loads((PLUGIN_DIR / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(data.keys()) == EXPECTED_MANIFEST_KEYS
    assert data["id"] == PLUGIN_ID == "superai-ast-clone-detect"
    assert data["slug"] == "ast-clone-detect"
    assert data["category"] == "开发与运行时"
    assert data["execution_mode"] == "local_bridge"
    assert data["zero_trust_verified"] is True
    tags = data["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len(tags) == len({t.lower() for t in tags})
    assert all(len(t) <= 40 for t in tags)
    assert 12 <= len(data["summary_en"]) <= 280
    assert 8 <= len(data["summary_zh"]) <= 200
    assert len(TOOL_SPEC) == 5


def test_detect_clones_type2_finds_renamed_clone() -> None:
    res = handle_tool("detect_clones", {"source": _CLONE_SAMPLE, "mode": "type2", "min_nodes": 8})
    assert res["ok"] is True
    assert res["plugin_id"] == PLUGIN_ID
    assert res["result"]["cluster_count"] == 1
    names = {m["name"] for m in res["result"]["clusters"][0]["members"]}
    assert names == {"sum_orders", "sum_invoices"}


def test_detect_clones_type1_distinguishes_renamed_vars() -> None:
    res = handle_tool("detect_clones", {"source": _CLONE_SAMPLE, "mode": "type1", "min_nodes": 8})
    assert res["ok"] is True
    assert res["result"]["cluster_count"] == 0

    exact = (
        "def fn_one(items):\n    total = 0\n    for x in items:\n        total += x\n    return total\n"
        "def fn_two(items):\n    total = 0\n    for x in items:\n        total += x\n    return total\n"
    )
    res2 = handle_tool("detect_clones", {"source": exact, "mode": "type1", "min_nodes": 8})
    assert res2["ok"] is True
    assert res2["result"]["cluster_count"] == 1


def test_detect_clones_batch_across_files() -> None:
    files = [
        {"path": "a.py", "source": "def calc_a(vals):\n    s = 1\n    for v in vals:\n        s *= v\n    return s\n"},
        {"path": "b.py", "source": "def calc_b(nums):\n    p = 1\n    for n in nums:\n        p *= n\n    return p\n"},
    ]
    res = handle_tool("detect_clones_batch", {"files": files, "mode": "type2", "min_nodes": 8})
    assert res["ok"] is True
    assert res["result"]["file_count"] == 2
    assert res["result"]["cluster_count"] == 1
    paths = {m["path"] for m in res["result"]["clusters"][0]["members"]}
    assert paths == {"a.py", "b.py"}


def test_compare_functions_similarity() -> None:
    fn_a = "def add_fee(price):\n    rate = 10\n    return price + rate\n"
    fn_b = "def add_tax(amount):\n    pct = 20\n    return amount + pct\n"
    res = handle_tool("compare_functions", {"source_a": fn_a, "source_b": fn_b, "mode": "type2"})
    assert res["ok"] is True
    assert res["result"]["exact_structural_match"] is True
    assert res["result"]["similarity"] == 1.0
    assert res["result"]["literal_differences"] == ["10", "20"]


def test_compute_duplication_ratio() -> None:
    res = handle_tool("compute_duplication_ratio", {"source": _CLONE_SAMPLE, "mode": "type2", "min_nodes": 8})
    assert res["ok"] is True
    assert res["result"]["node_duplication_ratio"] > 0.3
    assert res["result"]["severity_tier"] == "high"


def test_suggest_extractions() -> None:
    source = (
        "def add_ten(val):\n    base = 10\n    return val + base\n"
        "def add_twenty(num):\n    offset = 20\n    return num + offset\n"
    )
    res = handle_tool("suggest_extractions", {"source": source, "mode": "type2", "min_nodes": 6})
    assert res["ok"] is True
    assert res["result"]["suggestion_count"] == 1
    sg = res["result"]["suggestions"][0]
    assert sg["suggested_helper"].startswith("def _add_shared_helper(")
    assert "value" in sg["suggested_helper"]


def test_error_handling() -> None:
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("detect_clones", {"source": "def bad(:"})["ok"] is False
    assert handle_tool("detect_clones", {"source": "x=1", "mode": "type9"})["ok"] is False
    assert handle_tool("detect_clones_batch", {"files": []})["ok"] is False
    assert handle_tool("compare_functions", {"source_a": "x = 1", "source_b": "def f(): return 1"})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert len(listed["tools"]) == 5
    payload = json.dumps({"source": _CLONE_SAMPLE, "mode": "type2", "min_nodes": 8})
    assert main(["--tool", "detect_clones", "--args", payload]) == 0
    invoked = json.loads(capsys.readouterr().out)
    assert invoked["ok"] is True
    assert invoked["result"]["cluster_count"] == 1
    assert main(["--tool", "detect_clones", "--args", "{bad"]) == 1
