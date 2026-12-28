"""Tests for meeting-notes-lint plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import meeting_notes_lint as mod

REQUIRED_MANIFEST_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def _good_notes() -> str:
    return (
        "# Weekly Engineering Sync\n"
        "- **Date**: 2026-05-04\n"
        "- **Attendees**: @Alice, @Bob\n\n"
        "## Context\nReview release checklist.\n\n"
        "## Decisions\n- Adopt v2 schema.\n\n"
        "## Action Items\n- [ ] Update API guide — @Bob (due: 2026-05-08)\n\n"
        "## Parking Lot\n- Discuss Q3 roadmap.\n\n"
        "## Next Sync\n- **Next meeting**: 2026-05-11\n"
    )


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == REQUIRED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-meeting-notes-lint"
    assert manifest["slug"] == "meeting-notes-lint"
    assert manifest["category"] == "会话与消息"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_lint_meeting_notes_clean_passes() -> None:
    res = mod.lint_meeting_notes(_good_notes())
    assert res["passed"] is True
    assert res["score"] == 100
    assert res["grade"] == "A"
    assert res["missing_sections"] == []
    assert res["placeholder_count"] == 0


def test_lint_meeting_notes_sparse_and_placeholders() -> None:
    draft = "# Quick Call\n- **Date**: YYYY-MM-DD\n- [ ] Finish report TBD\n"
    res = mod.lint_meeting_notes(draft)
    assert res["passed"] is False
    assert res["score"] < 50
    assert "decisions" in res["missing_sections"]
    assert "actions" in res["missing_sections"]
    assert res["placeholder_count"] >= 2


def test_check_action_item_hygiene() -> None:
    md = (
        "- [ ] Update docs — @Bob (due: 2026-05-10)\n"
        "- [ ] Check alerts\n"
        "- [x] Ship patch — @Alice\n"
    )
    hy = mod.check_action_item_hygiene(md)
    assert hy["total_actions"] == 3
    assert hy["clean_actions"] == 1
    assert hy["missing_owner_count"] == 1
    assert hy["missing_due_count"] == 2


def test_scaffold_missing_sections() -> None:
    out = mod.scaffold_missing_sections("# Sprint Planning\n- **Date**: 2026-05-04\n")
    assert "decisions" in out["added_sections"]
    assert "## Decisions" in out["markdown"]
    assert "## Action Items" in out["markdown"]


def test_generate_notes_template_en_and_zh() -> None:
    en = mod.generate_notes_template("Ops Sync", language="en")
    assert "# Ops Sync" in en["markdown"]
    assert "## Action Items" in en["markdown"]

    zh = mod.generate_notes_template("研发例会", language="zh")
    assert "# 研发例会" in zh["markdown"]
    assert "## 行动项" in zh["markdown"]


def test_render_lint_report_markdown_and_json() -> None:
    lint = mod.lint_meeting_notes(_good_notes())
    md = mod.render_lint_report(lint, fmt="markdown", title="Notes QA")
    assert "# Notes QA" in md["rendered"]
    assert "100/100" in md["rendered"]

    js = mod.render_lint_report(lint, fmt="json")
    assert json.loads(js["rendered"])["passed"] is True


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("lint_meeting_notes", {"markdown": "  "})["ok"] is False
    assert mod.handle_tool("generate_notes_template", {"language": "de"})["ok"] is False
    assert mod.handle_tool("render_lint_report", {"lint": {}, "fmt": "xml"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    rc = mod.main([
        "--tool", "generate_notes_template",
        "--args", json.dumps({"title": "Sync", "language": "en"}),
    ])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert "## Decisions" in out["result"]["markdown"]
