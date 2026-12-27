"""Tests for a11y-html-auditor."""

from __future__ import annotations

import json
from pathlib import Path
import sys

PLUGIN_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN_DIR / "src"))

import a11y_html_auditor as mod  # noqa: E402

GOOD_HTML = """<!doctype html>
<html lang="en">
<head><meta charset="utf-8"><title>Accessible Page</title></head>
<body>
  <header><nav aria-label="Main"><a href="#content">Skip to content</a></nav></header>
  <main id="content">
    <h1>Welcome</h1>
    <h2>Section</h2>
    <img src="logo.png" alt="SuperAI Logo">
    <form>
      <label for="email">Email</label>
      <input id="email" type="email">
      <button type="submit">Subscribe</button>
    </form>
  </main>
</body>
</html>
"""

BAD_HTML = """<!doctype html>
<html>
<head><meta charset="utf-8"></head>
<body>
  <h1>Main</h1>
  <h3>Skipped</h3>
  <img src="pic.png">
  <input id="dup" type="text">
  <input id="dup" type="text">
  <a href="#x">click here</a>
  <button style="width:16px;height:16px;color:#aaaaaa;background-color:#ffffff;"></button>
  <div role="bogusrole" aria-labelledby="missing-id" aria-label="   ">Hi</div>
</body>
</html>
"""


def test_audit_html_good_scores_perfect() -> None:
    res = mod.handle_tool("audit_html", {"html": GOOD_HTML})
    assert res["ok"] is True
    assert res["result"]["score"] == 100
    assert res["result"]["grade"] == "A"
    assert res["result"]["counts"]["total"] == 0


def test_audit_html_catches_all_issue_types() -> None:
    res = mod.handle_tool("audit_html", {"html": BAD_HTML})
    assert res["ok"] is True
    rules = {f["rule"] for f in res["result"]["findings"]}
    expected = {
        "html-has-lang",
        "document-title",
        "heading-order",
        "image-alt",
        "form-label",
        "duplicate-id",
        "link-text-clarity",
        "button-name",
        "aria-invalid-role",
        "aria-dangling-ref",
        "aria-empty-label",
        "tap-target-size",
        "color-contrast-low",
    }
    assert expected.issubset(rules)
    assert res["result"]["score"] < 50


def test_check_contrast_wcag_math() -> None:
    bw = mod.handle_tool("check_contrast", {"foreground": "#000", "background": "#fff"})
    assert bw["ok"] is True
    assert bw["result"]["ratio"] == 21.0
    assert bw["result"]["aaa_normal"] is True

    low = mod.handle_tool("check_contrast", {"foreground": "#999999", "background": "#ffffff"})
    assert low["ok"] is True
    assert low["result"]["aa_normal"] is False


def test_summarize_landmarks_and_headings() -> None:
    res = mod.handle_tool("summarize_landmarks", {"html": GOOD_HTML})
    assert res["ok"] is True
    assert res["result"]["has_main"] is True
    assert [h["level"] for h in res["result"]["headings"]] == [1, 2]
    roles = {lm["role"] for lm in res["result"]["landmarks"]}
    assert "main" in roles and "nav" in roles


def test_error_handling() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("audit_html", {"html": "   "})["ok"] is False
    assert mod.handle_tool("check_contrast", {"foreground": "red", "background": "#fff"})["ok"] is False
    assert mod.handle_tool("summarize_landmarks", {"html": ""})["ok"] is False


def test_cli_main_and_manifest(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == "superai-a11y-html-auditor"
    assert mod.main(["--tool", "check_contrast", "--args", '{"foreground":"#000","background":"#fff"}']) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True and out["result"]["ratio"] == 21.0

    manifest = json.loads((PLUGIN_DIR / "superai-plugin.json").read_text(encoding="utf-8"))
    assert manifest["slug"] == "a11y-html-auditor"
    assert manifest["category"] == "UI 增强"
