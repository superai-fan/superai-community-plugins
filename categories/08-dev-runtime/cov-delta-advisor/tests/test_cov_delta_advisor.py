"""Tests for cov-delta-advisor plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import cov_delta_advisor as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}


def _cov_json(exec_a: list[int], miss_a: list[int], exec_b: list[int] | None = None, miss_b: list[int] | None = None) -> str:
    files = {
        "src/app.py": {
            "executed_lines": exec_a,
            "missing_lines": miss_a,
            "summary": {"num_statements": len(exec_a) + len(miss_a), "covered_lines": len(exec_a), "num_branches": 4, "covered_branches": 2},
        }
    }
    if exec_b is not None or miss_b is not None:
        eb = exec_b or []
        mb = miss_b or []
        files["src/util.py"] = {
            "executed_lines": eb,
            "missing_lines": mb,
            "summary": {"num_statements": len(eb) + len(mb), "covered_lines": len(eb), "num_branches": 2, "covered_branches": 2},
        }
    return json.dumps({"files": files})


def test_manifest_strict_schema() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-cov-delta-advisor"
    assert manifest["category"] == "开发与运行时"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["license"] == "MIT"
    assert manifest["zero_trust_verified"] is True
    assert 6 <= len(manifest["intent_tags"]) <= 10


def test_parse_coverage_json_and_lcov() -> None:
    js = _cov_json([1, 2, 3], [4])
    out_j = mod.handle_tool("parse_coverage", {"content": js})
    assert out_j["ok"] is True
    assert out_j["plugin_id"] == mod.PLUGIN_ID
    assert out_j["result"]["summary"]["line_pct"] == 75.0
    assert out_j["result"]["summary"]["branch_pct"] == 50.0

    lcov = (
        "SF:src/worker.py\n"
        "DA:1,3\nDA:2,1\nDA:3,0\nDA:4,0\n"
        "BRDA:2,0,0,1\nBRDA:2,0,1,0\n"
        "end_of_record\n"
    )
    out_l = mod.handle_tool("parse_coverage", {"content": lcov})
    assert out_l["ok"] is True
    assert out_l["result"]["format"] == "lcov"
    assert out_l["result"]["summary"]["line_pct"] == 50.0
    assert out_l["result"]["summary"]["branch_pct"] == 50.0


def test_compare_coverage_detects_regression() -> None:
    base = _cov_json([1, 2, 3, 4], [], [10, 11], [])
    cand = _cov_json([1, 2], [3, 4], [10, 11], [])
    out = mod.handle_tool("compare_coverage", {"baseline": base, "candidate": cand, "max_drop_pct": 1.0})
    assert out["ok"] is True
    res = out["result"]
    assert res["gate_passed"] is False
    assert res["line_delta_pct"] < 0
    assert res["regressions"][0]["file"] == "src/app.py"
    assert res["regressions"][0]["newly_missed_ranges"] == ["3-4"]


def test_check_patch_gate_pass_and_fail() -> None:
    cov = _cov_json([1, 2, 3, 4], [5, 6])
    ok_res = mod.handle_tool("check_patch_gate", {"coverage": cov, "changed_lines": {"src/app.py": [1, 2, 3, 4]}, "min_patch_pct": 80})
    assert ok_res["ok"] is True
    assert ok_res["result"]["passed"] is True
    assert ok_res["result"]["patch_pct"] == 100.0

    bad_res = mod.handle_tool("check_patch_gate", {"coverage": cov, "changed_lines": {"src/app.py": [4, 5, 6]}, "min_patch_pct": 80})
    assert bad_res["ok"] is True
    assert bad_res["result"]["passed"] is False
    assert bad_res["result"]["files"][0]["missed_ranges"] == ["5-6"]


def test_rank_test_targets_impact_order() -> None:
    cov = _cov_json([1], [2, 3, 4, 5, 6, 7], [1, 2, 3], [4])
    out = mod.handle_tool("rank_test_targets", {"content": cov, "top_n": 1})
    assert out["ok"] is True
    assert out["result"]["total_candidates"] == 2
    assert out["result"]["targets"][0]["file"] == "src/app.py"
    assert out["result"]["targets"][0]["missing_ranges"] == ["2-7"]


def test_summarize_hotspots_threshold() -> None:
    cov = _cov_json([1, 2], [3, 4, 5, 6], [1, 2, 3, 4], [])
    out = mod.handle_tool("summarize_hotspots", {"content": cov, "threshold_pct": 80})
    assert out["ok"] is True
    assert out["result"]["hotspot_count"] == 1
    assert out["result"]["hotspots"][0]["file"] == "src/app.py"


def test_error_handling_invalid_inputs() -> None:
    assert mod.handle_tool("parse_coverage", {"content": ""})["ok"] is False
    assert mod.handle_tool("parse_coverage", {"content": "{bad"})["ok"] is False
    assert mod.handle_tool("parse_coverage", {"content": "no records here"})["ok"] is False
    assert mod.handle_tool("check_patch_gate", {"coverage": _cov_json([1], []), "changed_lines": "bad"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == mod.PLUGIN_ID
    assert len(listed["tools"]) == 5

    args = json.dumps({"content": "SF:a.py\nDA:1,1\nDA:2,0\nend_of_record\n"})
    assert mod.main(["--tool", "parse_coverage", "--args", args]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["summary"]["line_pct"] == 50.0
