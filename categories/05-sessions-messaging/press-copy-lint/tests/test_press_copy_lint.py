"""Tests for superai-press-copy-lint."""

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
    assert manifest["id"] == PLUGIN_ID == "superai-press-copy-lint"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["category"] == "会话与消息"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["homepage"].endswith("/plugins/press-copy-lint")
    assert len({t.lower() for t in manifest["intent_tags"]}) == len(manifest["intent_tags"])
    assert len(TOOL_SPEC) == 5


def test_audit_buzzwords_and_hype_bilingual() -> None:
    res = handle_tool("audit_buzzwords_and_hype", {"text": "Our revolutionary game-changing platform brings synergy and 颠覆性 experience."})["result"]
    assert res["buzzword_count"] == 4
    assert res["status"] == "hype_heavy"


def test_flag_unsupported_superlatives() -> None:
    text = "It is the fastest database ever built. According to our benchmark test, it is the fastest engine."
    res = handle_tool("flag_unsupported_superlatives", {"text": text})["result"]
    assert res["unsupported_count"] == 1
    assert res["supported_count"] == 1


def test_check_passive_voice() -> None:
    text = "The release was deployed yesterday. The schema was updated automatically. Users ship faster."
    res = handle_tool("check_passive_voice", {"text": text})["result"]
    assert res["passive_count"] == 2
    assert res["status"] == "passive_heavy"


def test_check_claim_citations() -> None:
    text = "Queries run 3x faster than before. Exports are 40% faster in our benchmark [1]."
    res = handle_tool("check_claim_citations", {"text": text})["result"]
    assert res["uncited_count"] == 1
    assert res["cited_count"] == 1


def test_render_copy_lint_report_clean_vs_hype() -> None:
    clean = handle_tool("render_copy_lint_report", {"text": "Release v2.0 adds CSV exports and cuts memory by 20% in benchmark [1].", "format": "markdown"})
    assert clean["ok"] is True
    assert "# Press Copy Editorial Lint Report" in clean["result"]["markdown"]
    assert clean["result"]["summary"]["credibility_score"] == 100.0

    hype = handle_tool("render_copy_lint_report", {"text": "Revolutionary #1 platform is 5x faster and seamless.", "format": "json"})
    assert hype["ok"] is True
    assert hype["result"]["report"]["credibility_score"] < 70


def test_chinese_claim_citation_gap() -> None:
    res = handle_tool("check_claim_citations", {"text": "新版本性能提升 50%。"})["result"]
    assert res["uncited_count"] == 1


def test_error_handling_and_cli(capsys) -> None:
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("audit_buzzwords_and_hype", {"text": ""})["ok"] is False
    assert handle_tool("render_copy_lint_report", {"text": "hi", "format": "xml"})["ok"] is False

    assert main(["--list-tools"]) == 0
    assert json.loads(capsys.readouterr().out)["plugin_id"] == PLUGIN_ID

    assert main(["--tool", "audit_buzzwords_and_hype", "--args", json.dumps({"text": "Simple fast API release."})]) == 0
    assert json.loads(capsys.readouterr().out)["result"]["status"] == "clean"
