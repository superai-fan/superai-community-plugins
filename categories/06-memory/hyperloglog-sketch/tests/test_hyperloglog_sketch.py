"""Tests for hyperloglog-sketch plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import hyperloglog_sketch as mod


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert len(manifest) == 14
    assert manifest["id"] == mod.PLUGIN_ID == "superai-hyperloglog-sketch"
    assert manifest["slug"] == "hyperloglog-sketch"
    assert manifest["category"] == "记忆"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_hll_estimate_accuracy() -> None:
    items = [f"user-{i % 400}" for i in range(1200)]
    res = mod.hll_estimate(items, precision=10)
    assert res["exact_cardinality"] == 400
    assert abs(res["estimate"] - 400) < 40


def test_hll_merge_union() -> None:
    a = mod.hll_estimate([f"a-{i}" for i in range(150)], precision=9, include_registers=True)
    b = mod.hll_estimate([f"b-{i}" for i in range(150)], precision=9, include_registers=True)
    merged = mod.hll_merge([a["registers"], b["registers"]], precision=9)
    assert 240 <= merged["estimate"] <= 360


def test_cms_heavy_hitters() -> None:
    stream = ["hot"] * 50 + ["warm"] * 20 + [f"tail-{i}" for i in range(30)]
    res = mod.cms_heavy_hitters(stream, width=128, depth=4, top_k=3)
    assert res["top_items"][0]["key"] == "hot"
    assert res["top_items"][0]["estimated_count"] >= 50
    assert res["top_items"][0]["overestimate"] >= 0


def test_cms_merge_sums_counts() -> None:
    m1 = mod.cms_heavy_hitters(["x"] * 5 + ["y"] * 2, width=64, depth=3, include_matrix=True)
    m2 = mod.cms_heavy_hitters(["x"] * 7 + ["z"] * 3, width=64, depth=3, include_matrix=True)
    merged = mod.cms_merge([m1["matrix"], m2["matrix"]], query_keys=["x", "y", "z"])
    assert merged["queries"]["x"] >= 12
    assert merged["queries"]["y"] >= 2
    assert merged["queries"]["z"] >= 3


def test_sketch_sizing() -> None:
    sz = mod.sketch_sizing(target_rel_error=0.02, cms_epsilon=0.005, cms_delta=0.01)
    assert sz["hll"]["actual_std_rel_error"] <= 0.02
    assert sz["cms"]["actual_epsilon"] <= 0.005
    assert sz["cms"]["actual_delta"] <= 0.01


def test_validation_errors() -> None:
    assert mod.handle_tool("hll_estimate", {"items": [], "precision": 2})["ok"] is False
    assert mod.handle_tool("cms_heavy_hitters", {"items": ["a"], "width": 2})["ok"] is False


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    payload = {"items": ["a", "b", "c", "a"], "precision": 8}
    assert mod.main(["--tool", "hll_estimate", "--args", json.dumps(payload)]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["plugin_id"] == mod.PLUGIN_ID
    assert ran["result"]["exact_cardinality"] == 3
