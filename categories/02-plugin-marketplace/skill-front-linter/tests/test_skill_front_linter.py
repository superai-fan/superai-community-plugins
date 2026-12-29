"""Tests for skill-front-linter plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import skill_front_linter as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}

GOOD_SKILL = """---
name: api-review
description: Use when reviewing REST API contracts for breaking changes and schema consistency.
tags:
  - api
  - review
---
# API Review Skill

## Workflow
1. Inspect endpoint schemas.
2. Flag breaking changes.

## Examples
```json
{"status": "ok"}
```
See [guide](docs/guide.md) and [site](https://example.com).
"""


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-skill-front-linter"
    assert manifest["category"] == "插件市场与管理"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["zero_trust_verified"] is True


def test_parse_skill_frontmatter_lists_and_folded() -> None:
    parsed = mod.parse_skill_frontmatter(GOOD_SKILL)
    assert parsed["has_frontmatter"] is True
    assert parsed["frontmatter"]["name"] == "api-review"
    assert parsed["frontmatter"]["tags"] == ["api", "review"]
    assert parsed["parse_errors"] == []

    folded = "---\nname: fold\ndescription: >\n  Line one\n  line two\n---\n# Title\n"
    res = mod.parse_skill_frontmatter(folded)
    assert res["frontmatter"]["description"] == "Line one line two"


def test_lint_skill_structure_good_and_broken() -> None:
    ok = mod.lint_skill_structure(GOOD_SKILL)
    assert ok["valid"] is True
    assert ok["error_count"] == 0
    assert ok["code_block_count"] == 1

    bad = "---\nname: Bad_Name\n---\n# H1\n### Skipped\n```python\nprint(1)\n"
    res = mod.lint_skill_structure(bad)
    assert res["valid"] is False
    assert any("description" in e for e in res["errors"])
    assert any("Unclosed fenced" in e for e in res["errors"])
    assert any("jumped from H1 to H3" in w for w in res["warnings"])


def test_check_relative_links_broken_and_unsafe() -> None:
    ok = mod.check_relative_links(GOOD_SKILL, available_files=["docs/guide.md"])
    assert ok["valid"] is True
    assert ok["relative_count"] == 1
    assert ok["external_count"] == 1

    bad_scheme = "java" + "script:alert(1)"
    doc = f"[missing](missing.md) and [bad]({bad_scheme})"
    res = mod.check_relative_links(doc, available_files=["other.md"])
    assert res["valid"] is False
    assert len(res["broken"]) == 1
    assert len(res["unsafe"]) == 1


def test_score_discoverability_grades() -> None:
    high = mod.score_discoverability(GOOD_SKILL)
    assert high["grade"] == "A"
    assert high["score"] >= 90

    low = mod.score_discoverability("# Bare doc with no frontmatter\n")
    assert low["grade"] == "F"
    assert low["score"] < 40


def test_suggest_skill_fixes() -> None:
    doc = "---\nname: My_Skill\ndescription: Helps format files\n---\nSee [x](missing.md)\n"
    res = mod.suggest_skill_fixes(doc, available_files=[])
    assert res["lint_valid"] is False
    assert res["fix_count"] >= 2
    assert "name: my-skill" in res["normalized_frontmatter"]
    assert "Use when" in res["normalized_frontmatter"]


def test_error_handling_and_envelope() -> None:
    ok = mod.handle_tool("parse_skill_frontmatter", {"content": GOOD_SKILL})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["tool"] == "parse_skill_frontmatter"

    assert mod.handle_tool("parse_skill_frontmatter", {"content": 123})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "score_discoverability", "--args", json.dumps({"content": GOOD_SKILL})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["grade"] == "A"

    assert mod.main(["--tool", "score_discoverability", "--args", "{bad"]) == 2
