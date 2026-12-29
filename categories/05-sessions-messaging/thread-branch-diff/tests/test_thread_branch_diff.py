"""Tests for superai-thread-branch-diff."""

from __future__ import annotations

import json
from pathlib import Path

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main


def test_manifest_and_exports() -> None:
    manifest = json.loads((Path(__file__).resolve().parent.parent / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == PLUGIN_ID == "superai-thread-branch-diff"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["category"] == "会话与消息"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["homepage"].endswith("/plugins/thread-branch-diff")
    assert len({t.lower() for t in manifest["intent_tags"]}) == len(manifest["intent_tags"])
    assert len(TOOL_SPEC) == 5


def test_find_shared_prefix_and_divergence() -> None:
    left = [
        {"role": "pm", "text": "Kickoff cache design"},
        {"role": "eng", "text": "Define TTL defaults"},
        {"role": "eng", "text": "Use 300s TTL"},
    ]
    right = [
        {"role": "pm", "text": "Kickoff cache design"},
        {"role": "eng", "text": "Define TTL defaults"},
        {"role": "ops", "text": "Use 60s TTL"},
        {"role": "ops", "text": "Add purge hook"},
    ]
    res = handle_tool("find_shared_prefix", {"branch_left": left, "branch_right": right})["result"]
    assert res["shared_prefix_len"] == 2
    assert res["fork_index"] == 2
    assert res["left_divergent_count"] == 1
    assert res["right_divergent_count"] == 2
    assert res["identical"] is False


def test_extract_branch_positions_bilingual() -> None:
    branch = [
        {"role": "eng", "text": "Decision: adopt JSON format. Timeout must stay under 500ms."},
        {"role": "ops", "text": "风险：冷启动可能增加延迟。决定：保留监控告警。"},
    ]
    res = handle_tool("extract_branch_positions", {"branch": branch})["result"]
    assert res["decision_count"] == 2
    assert res["constraint_count"] >= 1
    assert res["risk_count"] == 1
    assert res["metric_count"] == 1
    assert res["metrics"][0]["unit_group"] == "time"


def test_detect_branch_contradictions_polarity_and_metric() -> None:
    left = [
        {"role": "pm", "text": "Shared intro"},
        {"role": "eng", "text": "Decision: allow automatic retries on payment gateway timeout 30s."},
    ]
    right = [
        {"role": "pm", "text": "Shared intro"},
        {"role": "ops", "text": "Decision: forbid automatic retries on payment gateway timeout 60s."},
    ]
    res = handle_tool("detect_branch_contradictions", {"branch_left": left, "branch_right": right})["result"]
    assert res["has_conflicts"] is True
    types = {c["type"] for c in res["contradictions"]}
    assert "polarity_conflict" in types
    assert "numeric_mismatch" in types


def test_diff_thread_branches_clean_vs_conflict() -> None:
    base = [{"role": "pm", "text": "Align on v2 rollout"}]
    clean = handle_tool(
        "diff_thread_branches",
        {"branch_left": base + [{"role": "eng", "text": "Decision: add smoke tests."}], "branch_right": base + [{"role": "ops", "text": "Decision: enable audit logging."}]},
    )["result"]
    assert clean["merge_status"] == "clean"
    assert clean["contradiction_count"] == 0

    conflict = handle_tool(
        "diff_thread_branches",
        {"branch_left": base + [{"role": "eng", "text": "Decision: allow public webhooks."}], "branch_right": base + [{"role": "sec", "text": "Decision: forbid public webhooks."}]},
    )["result"]
    assert conflict["merge_status"] == "requires_resolution"
    assert conflict["convergence_score"] < clean["convergence_score"]


def test_render_branch_merge_summary_formats() -> None:
    left = [{"role": "eng", "text": "Decision: keep gateway timeout at 30s."}]
    right = [{"role": "ops", "text": "Decision: set gateway timeout at 90s."}]
    md = handle_tool("render_branch_merge_summary", {"branch_left": left, "branch_right": right, "left_label": "eng", "right_label": "ops", "format": "markdown"})
    assert md["ok"] is True
    assert "# Branch Merge Summary: eng vs ops" in md["result"]["markdown"]
    assert "## Conflicts Requiring Sign-Off" in md["result"]["markdown"]

    js = handle_tool("render_branch_merge_summary", {"branch_left": left, "branch_right": right, "format": "json"})
    assert js["ok"] is True
    assert js["result"]["format"] == "json"


def test_identical_branches_report_no_divergence() -> None:
    same = [{"role": "pm", "text": "Ship Friday"}]
    res = handle_tool("find_shared_prefix", {"branch_left": same, "branch_right": same})["result"]
    assert res["identical"] is True
    assert res["divergence_ratio"] == 0.0


def test_error_handling_and_cli(capsys) -> None:
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("find_shared_prefix", {"branch_left": "bad", "branch_right": []})["ok"] is False
    assert handle_tool("render_branch_merge_summary", {"branch_left": [], "branch_right": [], "format": "xml"})["ok"] is False

    assert main(["--list-tools"]) == 0
    assert json.loads(capsys.readouterr().out)["plugin_id"] == PLUGIN_ID

    assert main(["--tool", "find_shared_prefix", "--args", json.dumps({"branch_left": ["a"], "branch_right": ["a"]})]) == 0
    assert json.loads(capsys.readouterr().out)["result"]["identical"] is True
