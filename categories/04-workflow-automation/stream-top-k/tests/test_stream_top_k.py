"""Tests for superai-stream-top-k."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import stream_top_k as mod  # noqa: E402


def _stream() -> list[str]:
    return ["hot"] * 12 + ["warm"] * 6 + ["x1", "x2", "x3", "x4", "x5"]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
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
    assert manifest["id"] == "superai-stream-top-k"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["zero_trust_verified"] is True
    assert "superai.fan" in manifest["homepage"]
    assert manifest["homepage"].endswith("/plugins/" + manifest["slug"])
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_space_saving_topk() -> None:
    res = mod.handle_tool("space_saving_topk", {"items": _stream(), "capacity": 3, "top_k": 2})
    assert res["ok"] is True
    keys = [e["key"] for e in res["result"]["top_items"]]
    assert keys == ["hot", "warm"]


def test_misra_gries_topk() -> None:
    res = mod.handle_tool("misra_gries_topk", {"items": _stream(), "capacity": 3, "top_k": 2})
    assert res["ok"] is True
    keys = [e["key"] for e in res["result"]["top_items"]]
    assert "hot" in keys


def test_compare_exact_vs_sketch_bounds() -> None:
    res = mod.handle_tool("compare_exact_vs_sketch", {"items": _stream(), "capacity": 4, "top_k": 2})
    assert res["ok"] is True
    data = res["result"]
    assert data["space_saving"]["recall"] == 1.0
    assert data["space_saving"]["max_abs_error"] <= data["space_saving"]["theoretical_bound"]
    assert data["misra_gries"]["max_abs_error"] <= data["misra_gries"]["theoretical_bound"]


def test_detect_burst_keys() -> None:
    base = ["a", "a", "b", "b", "c"]
    cur = ["a", "a", "b", "spike", "spike", "spike"]
    res = mod.handle_tool("detect_burst_keys", {"baseline_items": base, "current_items": cur, "min_ratio": 2.0, "min_current_count": 2})
    assert res["ok"] is True
    burst_keys = {b["key"] for b in res["result"]["bursts"]}
    assert "spike" in burst_keys


def test_size_sketch_counters() -> None:
    res = mod.handle_tool("size_sketch_counters", {"epsilon": 0.01, "bytes_per_counter": 64})
    assert res["ok"] is True
    assert res["result"]["recommended_counters"] == 100
    assert res["result"]["estimated_bytes"] == 6400


def test_error_handling() -> None:
    assert mod.handle_tool("missing")["ok"] is False
    assert mod.handle_tool("space_saving_topk", {"items": [], "capacity": 2})["ok"] is False
    assert mod.handle_tool("misra_gries_topk", {"items": ["a"], "capacity": 0})["ok"] is False
    assert mod.handle_tool("size_sketch_counters", {"epsilon": 1.5})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == "superai-stream-top-k"
    assert len(listed["tools"]) == 5

    payload = json.dumps({"epsilon": 0.05})
    assert mod.main(["--tool", "size_sketch_counters", "--args", payload]) == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True
    assert mod.main(["--tool", "size_sketch_counters", "--args", "{bad"]) == 2
