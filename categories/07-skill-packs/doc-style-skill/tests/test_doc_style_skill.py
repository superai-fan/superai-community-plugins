"""Tests for doc-style-skill plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import doc_style_skill as mod

EXPECTED_MANIFEST_KEYS = {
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


def test_manifest_and_skill_md() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-doc-style-skill"
    assert manifest["category"] == "技能包"
    assert manifest["execution_mode"] == "skill_md"
    assert manifest["compat"] == ["superai", "mcp", "dsh", "skill_md"]
    assert 6 <= len(manifest["intent_tags"]) <= 10
    assert manifest["zero_trust_verified"] is True

    skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    assert skill.startswith("---\n")
    assert "name: doc-style-skill" in skill
    assert "active voice" in skill.lower() and "parity" in skill.lower()


def test_audit_markdown_structure_clean_and_broken() -> None:
    clean = mod.audit_markdown_structure("# Title\n\n## Usage\n\n```bash\npytest -q\n```\n")
    assert clean["structure_score"] == 100
    assert clean["issues"] == []

    broken = mod.audit_markdown_structure("# One\n# Two\n### Skip\n\n```\nhello\n")
    rules = {i["rule"] for i in broken["issues"]}
    assert "multiple_h1" in rules
    assert "skipped_heading_level" in rules
    assert "missing_code_lang" in rules
    assert "unclosed_code_fence" in rules


def test_audit_prose_style_flags_passive_weasel_and_acronym() -> None:
    md = (
        "# Overview\n\n"
        "Simply run the build and it can easily be verified by engineers using the XYZR tool.\n"
        "This sentence intentionally keeps running with many extra filler phrases so that it clearly exceeds a reasonable short reading limit for documentation readers everywhere today.\n"
    )
    res = mod.audit_prose_style(md, max_sentence_words=20)
    rules = {f["rule"] for f in res["findings"]}
    assert "weasel_word" in rules
    assert "passive_voice" in rules
    assert "long_sentence" in rules
    assert "XYZR" in res["undefined_acronyms"]


def test_defined_acronym_is_accepted() -> None:
    res = mod.audit_prose_style("We use Fast Event Bus (FEB) for routing. FEB stays lightweight.")
    assert "FEB" not in res["undefined_acronyms"]


def test_check_bilingual_parity() -> None:
    en = "# Title\n\nSee [Guide](https://example.com).\n\n```bash\npytest\n```\n"
    zh = "# 标题\n\n参见 [指南](https://example.com)。\n\n```bash\npytest\n```\n"
    ok = mod.check_bilingual_parity(en, zh)
    assert ok["aligned"] is True

    bad = mod.check_bilingual_parity(en, "# Title only\n")
    assert bad["aligned"] is False
    assert len(bad["gaps"]) >= 2


def test_score_readability_with_parity() -> None:
    en = "# Guide\n\nRun checks locally.\n\n```python\nprint(1)\n```\n"
    zh = "# 指南\n\n在本地运行检查。\n\n```python\nprint(1)\n```\n"
    res = mod.score_readability(en, zh_markdown=zh)
    assert res["score"] == 100
    assert res["grade"] == "A"
    assert res["bilingual_parity"]["aligned"] is True


def test_suggest_doc_edits_envelope() -> None:
    out = mod.handle_tool("suggest_doc_edits", {"markdown": "# T\n### Jump\nJust click it.\n"})
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["tool"] == "suggest_doc_edits"
    assert out["result"]["edit_count"] >= 2


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("audit_markdown_structure", {})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "score_readability", "--args", json.dumps({"markdown": "# Hi\n\nRun tests.\n"})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["grade"] == "A"
