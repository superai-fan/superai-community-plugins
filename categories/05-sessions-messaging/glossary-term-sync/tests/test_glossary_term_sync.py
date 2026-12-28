"""Tests for glossary-term-sync plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import glossary_term_sync as mod

REQUIRED_MANIFEST_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == REQUIRED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-glossary-term-sync"
    assert manifest["slug"] == "glossary-term-sync"
    assert manifest["category"] == "会话与消息"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_extract_glossary_terms_acronyms_and_definitions() -> None:
    texts = [
        "SLO (Service Level Objective) defines our uptime target. SLO is tracked daily.",
        "Configure rateLimit and retry_policy. 限流是指控制每秒请求上限。",
    ]
    res = mod.extract_glossary_terms(texts)
    by_term = {t["term"]: t for t in res["terms"]}
    assert "SLO" in by_term
    assert by_term["SLO"]["definition"] == "Service Level Objective"
    assert by_term["SLO"]["count"] == 2
    assert "rateLimit" in by_term
    assert "retry_policy" in by_term
    assert "限流" in by_term


def test_detect_term_variants_styles_and_aliases() -> None:
    texts = [
        "Update rateLimit and rateLimit docs.",
        "Avoid rate_limit or rate-limit in new configs.",
        "Our SLA and 服务等级协议 must match.",
    ]
    res = mod.detect_term_variants(texts, known_aliases={"SLA": ["服务等级协议"]})
    assert res["conflict_count"] == 2
    style_cluster = next(c for c in res["clusters"] if c["kind"] == "style_variant")
    assert style_cluster["suggested_canonical"] == "rateLimit"
    alias_cluster = next(c for c in res["clusters"] if c["kind"] == "alias_variant")
    assert alias_cluster["suggested_canonical"] == "SLA"


def test_check_terminology_consistency_flags_violations() -> None:
    text = "Use rateLimit everywhere.\nLegacy rate_limit header and rate-limit policy remain."
    out = mod.check_terminology_consistency(text, {"rateLimit": ["rate_limit", "rate-limit"]})
    assert out["consistent"] is False
    assert out["canonical_hits"] == 1
    assert out["violation_count"] == 2
    assert out["consistency_score"] == 33.3
    assert all(v["line"] == 2 for v in out["violations"])


def test_check_terminology_consistency_clean_bilingual() -> None:
    text = "请统一使用 灰度发布 方案，不要再混用别名。"
    out = mod.check_terminology_consistency(text, {"灰度发布": ["金丝雀上线"]})
    assert out["consistent"] is True
    assert out["consistency_score"] == 100.0


def test_suggest_canonical_map() -> None:
    texts = ["batchSize batchSize batch_size batch-size"]
    suggested = mod.suggest_canonical_map(texts)
    assert suggested["canonical_count"] == 1
    assert suggested["canonical_glossary"]["batchSize"] == ["batch_size", "batch-size"]


def test_export_glossary_table_all_formats() -> None:
    terms = [{"term": "SLO", "kind": "acronym", "count": 4, "definition": "Service Level Objective"}]
    md = mod.export_glossary_table(terms, fmt="markdown", title="API Glossary")
    assert "# API Glossary" in md["rendered"]
    assert "| `SLO` | acronym | 4 | Service Level Objective |" in md["rendered"]

    cs = mod.export_glossary_table(terms, fmt="csv")
    assert "term,kind,count,definition" in cs["rendered"]
    assert "SLO,acronym,4,Service Level Objective" in cs["rendered"]

    js = mod.export_glossary_table(terms, fmt="json")
    assert json.loads(js["rendered"])["terms"][0]["term"] == "SLO"


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("extract_glossary_terms", {"texts": []})["ok"] is False
    assert mod.handle_tool("check_terminology_consistency", {"text": " ", "canonical_glossary": {"a": ["b"]}})["ok"] is False
    assert mod.handle_tool("export_glossary_table", {"terms": [], "fmt": "xml"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    rc = mod.main([
        "--tool", "detect_term_variants",
        "--args", json.dumps({"texts": ["retryCount and retry_count"]}),
    ])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["conflict_count"] == 1
