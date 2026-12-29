"""Tests for topic-thread-split plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import topic_thread_split as mod

REQUIRED_MANIFEST_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == REQUIRED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-topic-thread-split"
    assert manifest["slug"] == "topic-thread-split"
    assert manifest["category"] == "会话与消息"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_split_topic_threads_detects_shift() -> None:
    transcript = (
        "Alice: We need postgres index tuning for slow invoice queries.\n"
        "Bob: Adding a composite index on invoice queries reduces table scan.\n"
        "Alice: Let's verify postgres index query latency after migration.\n"
        "Carol: By the way, office catering lunch menu options for Friday.\n"
        "Dave: Catering lunch menu should include vegan salad and ramen.\n"
        "Carol: Confirmed lunch catering order arrives at noon Friday.\n"
    )
    res = mod.split_topic_threads(transcript=transcript, similarity_threshold=0.2, min_thread_turns=2)
    assert res["thread_count"] == 2
    assert res["threads"][0]["turn_count"] == 3
    assert res["threads"][1]["turn_count"] == 3
    assert any(k in res["threads"][0]["keywords"] for k in ("index", "invoice", "postgres", "queries"))
    assert any(k in res["threads"][1]["keywords"] for k in ("lunch", "catering", "menu", "friday"))


def test_score_topic_shifts_flags_transition_cue() -> None:
    msgs = [
        {"speaker": "A", "content": "Kubernetes pod scaling CPU limits."},
        {"speaker": "B", "content": "Kubernetes autoscaler pod scaling thresholds."},
        {"speaker": "A", "content": "另外，关于年假审批流程和报销发票。"},
        {"speaker": "B", "content": "报销发票和年假审批需要提交给财务。"},
    ]
    scored = mod.score_topic_shifts(messages=msgs, window_size=2)
    assert scored["turn_count"] == 4
    assert 2 in scored["candidate_splits"]
    assert scored["boundaries"][1]["transition_cue"] == "另外"


def test_cluster_interleaved_turns_identifies_interleaving() -> None:
    msgs = [
        {"speaker": "Alice", "content": "Docker container memory limit tuning."},
        {"speaker": "Bob", "content": "Team offsite hotel flight booking budget."},
        {"speaker": "Alice", "content": "Container memory swap limit inside docker."},
        {"speaker": "Bob", "content": "Hotel booking budget and flight schedule offsite."},
    ]
    res = mod.cluster_interleaved_turns(messages=msgs, similarity_threshold=0.18)
    assert res["cluster_count"] == 2
    assert res["is_interleaved"] is True
    assert res["topic_switch_count"] == 3
    assert res["turn_assignments"][0] == res["turn_assignments"][2]
    assert res["turn_assignments"][1] == res["turn_assignments"][3]


def test_merge_short_threads_combines_fragment() -> None:
    threads = [
        {
            "thread_id": "T01", "keywords": ["api", "schema"], "turn_count": 2,
            "turns": [{"index": 0, "speaker": "A", "content": "api schema design"}, {"index": 1, "speaker": "B", "content": "schema review"}],
        },
        {
            "thread_id": "T02", "keywords": ["schema"], "turn_count": 1,
            "turns": [{"index": 2, "speaker": "A", "content": "schema field"}],
        },
        {
            "thread_id": "T03", "keywords": ["deploy", "canary"], "turn_count": 2,
            "turns": [{"index": 3, "speaker": "C", "content": "deploy canary"}, {"index": 4, "speaker": "D", "content": "canary metrics"}],
        },
    ]
    merged = mod.merge_short_threads(threads, min_turns=2)
    assert merged["merged_count"] == 1
    assert merged["thread_count"] == 2
    assert merged["threads"][0]["turn_count"] == 3


def test_export_threaded_outline_markdown_and_json() -> None:
    res = mod.split_topic_threads(
        messages=[
            {"speaker": "Alice", "content": "Redis cache eviction policy tuning."},
            {"speaker": "Bob", "content": "Redis cache memory eviction threshold."},
        ]
    )
    md = mod.export_threaded_outline(res["threads"], fmt="markdown", title="Weekly Sync Topics")
    assert "# Weekly Sync Topics" in md["rendered"]
    assert "## T01" in md["rendered"]

    js = mod.export_threaded_outline(res["threads"], fmt="json")
    parsed = json.loads(js["rendered"])
    assert parsed["thread_count"] == 1


def test_bilingual_cjk_topic_split() -> None:
    transcript = (
        "张三: 数据库查询慢，需要优化索引和执行计划。\n"
        "李四: 执行计划显示全表扫描，建议加索引。\n"
        "王五: 顺便问下，周五团建聚餐去哪家餐厅吃火锅？\n"
        "赵六: 团建聚餐预订市区那家火锅餐厅吧。\n"
    )
    res = mod.split_topic_threads(transcript=transcript, similarity_threshold=0.15, min_thread_turns=2)
    assert res["thread_count"] == 2


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("split_topic_threads", {})["ok"] is False
    assert mod.handle_tool("split_topic_threads", {"transcript": "hi", "similarity_threshold": 2.0})["ok"] is False
    assert mod.handle_tool("score_topic_shifts", {"transcript": "hi", "window_size": 0})["ok"] is False
    assert mod.handle_tool("export_threaded_outline", {"threads": [], "fmt": "csv"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    rc = mod.main([
        "--tool", "split_topic_threads",
        "--args", json.dumps({"transcript": "Alice: billing invoice retry.\nBob: billing invoice retry flow."}),
    ])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["thread_count"] == 1
