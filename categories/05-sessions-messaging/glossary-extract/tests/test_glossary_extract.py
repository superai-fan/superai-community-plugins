"""Tests for superai-glossary-extract."""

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
    assert manifest["id"] == PLUGIN_ID == "superai-glossary-extract"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["category"] == "会话与消息"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["homepage"].endswith("/plugins/glossary-extract")
    assert len({t.lower() for t in manifest["intent_tags"]}) == len(manifest["intent_tags"])
    assert len(TOOL_SPEC) == 5


def test_extract_acronyms_both_orders() -> None:
    docs = [
        "We track Service Level Objective (SLO) across teams.",
        "MTTR (Mean Time To Recovery) is reviewed weekly. SLO stays green.",
    ]
    res = handle_tool("extract_acronyms", {"documents": docs})["result"]
    amap = {a["acronym"]: a for a in res["acronyms"]}
    assert amap["SLO"]["expansion"] == "Service Level Objective"
    assert amap["SLO"]["count"] == 2
    assert amap["MTTR"]["expansion"] == "Mean Time To Recovery"


def test_score_term_candidates_bilingual() -> None:
    docs = [
        "Error budget guides release freeze. Error budget tracks uptime.",
        "Error budget works with canary rollout. Canary rollout cuts blast radius.",
        "错误预算用于控制发布节奏，灰度发布降低故障半径。错误预算与灰度发布协同。",
    ]
    res = handle_tool("score_term_candidates", {"documents": docs, "min_freq": 2})["result"]
    terms = [t["term"] for t in res["terms"]]
    assert "error budget" in terms
    assert any("错误预算" in t or "灰度发布" in t for t in terms)


def test_pair_definitions_explicit_cue() -> None:
    docs = [
        "Canary rollout refers to exposing a new build to a small slice of traffic.",
        "熔断器是指在下游持续失败时快速切断调用的保护机制。",
    ]
    res = handle_tool("pair_definitions", {"documents": docs, "terms": ["canary rollout", "熔断器"]})["result"]
    assert res["paired_count"] == 2
    assert all(d["has_explicit_cue"] for d in res["definitions"])


def test_build_glossary_draft() -> None:
    docs = [
        "Dead Letter Queue (DLQ) stores failed events for retry.",
        "Dead Letter Queue alerts fire when backlog grows. DLQ review runs daily.",
    ]
    res = handle_tool("build_glossary_draft", {"documents": docs, "min_freq": 2})["result"]
    assert res["entry_count"] >= 2
    assert any(e["term"] == "DLQ" and e["kind"] == "acronym" for e in res["entries"])


def test_render_glossary_report_formats() -> None:
    docs = ["Service Level Objective (SLO) is a reliability target.", "Track SLO and error budget."]
    md = handle_tool("render_glossary_report", {"documents": docs, "min_freq": 1, "format": "markdown"})
    assert md["ok"] is True
    assert "# Bilingual Glossary Draft" in md["result"]["markdown"]
    assert "SLO" in md["result"]["markdown"]

    js = handle_tool("render_glossary_report", {"documents": docs, "min_freq": 1, "format": "json"})
    assert js["ok"] is True
    assert js["result"]["format"] == "json"


def test_single_doc_fallback() -> None:
    res = handle_tool("score_term_candidates", {"documents": ["distributed consensus raft leader election"], "min_freq": 1})
    assert res["ok"] is True
    assert res["result"]["candidate_count"] >= 1


def test_error_handling_and_cli(capsys) -> None:
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("extract_acronyms", {"documents": []})["ok"] is False
    assert handle_tool("pair_definitions", {"documents": ["abc"], "terms": []})["ok"] is False

    assert main(["--list-tools"]) == 0
    assert json.loads(capsys.readouterr().out)["plugin_id"] == PLUGIN_ID

    assert main(["--tool", "extract_acronyms", "--args", json.dumps({"documents": ["API (Application Programming Interface)"]})]) == 0
    assert json.loads(capsys.readouterr().out)["result"]["acronym_count"] == 1
