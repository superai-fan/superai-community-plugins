"""Tests for debate-arg-mapper plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import debate_arg_mapper as mod

REQUIRED_MANIFEST_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def _sample_debate() -> str:
    return (
        "Alice: We should adopt queue batching.\n"
        "Alice: Benchmarks show 40% lower CPU usage.\n"
        "Bob: However, batching increases tail latency under burst traffic.\n"
        "Bob: That approach assumes consumers can tolerate delayed acks.\n"
    )


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == REQUIRED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-debate-arg-mapper"
    assert manifest["slug"] == "debate-arg-mapper"
    assert manifest["category"] == "会话与消息"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_extract_argument_map_all_four_categories() -> None:
    amap = mod.extract_argument_map(_sample_debate())
    c = amap["counts"]
    assert c["claims"] == 1
    assert c["evidence"] == 1
    assert c["counterarguments"] == 1
    assert c["assumptions"] == 1


def test_detect_rhetorical_fallacies() -> None:
    tx = (
        "Alice: It is either ship today or lose the market completely.\n"
        "Bob: All users always hate redesigns.\n"
        "Carol: You just don't understand distributed systems.\n"
    )
    res = mod.detect_rhetorical_fallacies(tx)
    assert res["fallacy_count"] == 3
    assert {"false_dilemma", "hasty_generalization", "ad_hominem"} == set(res["fallacy_types"])


def test_score_debate_balance() -> None:
    balanced = mod.score_debate_balance(mod.extract_argument_map(_sample_debate()))
    one_sided = mod.score_debate_balance(mod.extract_argument_map("Alice: I think we should ship now."))
    assert balanced["balance_score"] > one_sided["balance_score"]
    assert balanced["quality"] == "well_balanced"
    assert one_sided["quality"] == "one_sided"


def test_synthesize_discussion_bilingual() -> None:
    tx = (
        "张三: 建议切换到新的缓存架构，因为数据显示延迟下降30%。\n"
        "李四: 然而迁移存在双写一致性风险，前提是旧集群能撑住峰值。\n"
    )
    syn = mod.synthesize_discussion(tx)
    assert syn["argument_map"]["counts"]["claims"] >= 1
    assert syn["argument_map"]["counts"]["evidence"] >= 1
    assert syn["argument_map"]["counts"]["counterarguments"] >= 1
    assert syn["argument_map"]["counts"]["assumptions"] >= 1


def test_render_argument_report_markdown_and_json() -> None:
    syn = mod.synthesize_discussion(_sample_debate())
    md = mod.render_argument_report(syn, fmt="markdown", title="Design Debate")
    assert "# Design Debate" in md["rendered"]
    assert "## Counterarguments" in md["rendered"]
    assert "## Assumptions" in md["rendered"]

    js = mod.render_argument_report(syn, fmt="json")
    assert json.loads(js["rendered"])["balance"]["quality"] == "well_balanced"


def test_edge_cases_and_error_handling() -> None:
    assert mod.handle_tool("extract_argument_map", {"transcript": "   "})["ok"] is False
    assert mod.handle_tool("detect_rhetorical_fallacies", {"transcript": ""})["ok"] is False
    assert mod.handle_tool("render_argument_report", {"payload": {}, "fmt": "csv"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    rc = mod.main([
        "--tool", "extract_argument_map",
        "--args", json.dumps({"transcript": "Alice: We should migrate because metrics show 20% savings."}),
    ])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["counts"]["evidence"] == 1
