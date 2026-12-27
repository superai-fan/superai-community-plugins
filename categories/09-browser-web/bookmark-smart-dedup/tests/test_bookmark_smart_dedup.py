"""Tests for bookmark-smart-dedup plugin."""

from __future__ import annotations

import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import bookmark_smart_dedup as mod  # noqa: E402

NETSCAPE_HTML = """<!DOCTYPE NETSCAPE-Bookmark-file-1>
<DL><p>
  <DT><H3>Work</H3>
  <DL><p>
    <DT><A HREF="https://www.example.com/docs/?utm_source=news&amp;b=2&amp;a=1#top" ADD_DATE="200" TAGS="ref,docs">Docs</A>
    <DT><A HREF="https://example.com/docs?a=1&amp;b=2&amp;fbclid=xyz" ADD_DATE="100" TAGS="guide">Full Docs Guide</A>
    <DT><A HREF="https://github.com/superai-fan" ADD_DATE="150">SuperAI</A>
  </DL><p>
</DL><p>"""

CHROMIUM_JSON = json.dumps({
    "roots": {
        "bookmark_bar": {
            "name": "Bookmarks Bar",
            "children": [
                {"name": "PyPI", "url": "https://pypi.org/project/pytest/"},
                {"name": "Research", "children": [{"name": "Paper", "url": "https://arxiv.org/abs/1234"}]},
            ],
        }
    }
})


def test_parse_netscape_html() -> None:
    res = mod.handle_tool("parse_bookmarks", {"content": NETSCAPE_HTML})
    assert res["ok"] is True
    assert res["result"]["format"] == "html"
    assert res["result"]["count"] == 3
    assert res["result"]["bookmarks"][0]["folder"] == "Work"


def test_parse_chromium_json() -> None:
    res = mod.handle_tool("parse_bookmarks", {"content": CHROMIUM_JSON})
    assert res["ok"] is True
    assert res["result"]["format"] == "json"
    assert res["result"]["count"] == 2
    assert res["result"]["bookmarks"][1]["folder"] == "bookmark_bar/Bookmarks Bar/Research"


def test_canonicalize_and_dedup_merge() -> None:
    parsed = mod.parse_bookmarks(NETSCAPE_HTML)["bookmarks"]
    res = mod.handle_tool("dedup_bookmarks", {"bookmarks": parsed})
    assert res["ok"] is True
    assert res["result"]["original_count"] == 3
    assert res["result"]["unique_count"] == 2
    assert res["result"]["removed_count"] == 1
    first = res["result"]["bookmarks"][0]
    assert first["url"] == "https://example.com/docs?a=1&b=2"
    assert first["title"] == "Full Docs Guide"
    assert first["added_at"] == "100"
    assert first["tags"] == ["docs", "guide", "ref"]


def test_categorize_domains_and_keywords() -> None:
    bms = [
        {"url": "https://github.com/superai-fan", "title": "SuperAI"},
        {"url": "https://example.com/api-guide", "title": "API Guide"},
        {"url": "https://custom.example.org/app", "title": "Portal"},
    ]
    res = mod.handle_tool(
        "categorize_bookmarks",
        {"bookmarks": bms, "custom_domains": {"custom.example.org": "Internal"}},
    )
    assert res["ok"] is True
    cats = [b["category"] for b in res["result"]["bookmarks"]]
    assert cats == ["Developer", "Documentation", "Internal"]


def test_export_all_formats() -> None:
    bms = [{"url": "https://example.com/a?x=1", "title": "A <B>", "category": "Docs", "tags": ["t1"]}]
    html_out = mod.handle_tool("export_bookmarks", {"bookmarks": bms, "format": "html"})
    assert html_out["ok"] is True
    assert "A &lt;B&gt;" in html_out["result"]["content"]
    assert "TAGS=\"t1\"" in html_out["result"]["content"]

    md_out = mod.handle_tool("export_bookmarks", {"bookmarks": bms, "format": "markdown"})
    assert md_out["ok"] is True
    assert "## Docs" in md_out["result"]["content"]

    js_out = mod.handle_tool("export_bookmarks", {"bookmarks": bms, "format": "json"})
    assert js_out["ok"] is True
    assert json.loads(js_out["result"]["content"])["count"] == 1


def test_error_cases_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("parse_bookmarks", {"content": "{bad", "format": "json"})["ok"] is False
    assert mod.handle_tool("export_bookmarks", {"bookmarks": [], "format": "xml"})["ok"] is False
    assert mod.main(["--list-tools"]) == 0
    assert json.loads(capsys.readouterr().out)["plugin_id"] == mod.PLUGIN_ID

    rc = mod.main(["--tool", "dedup_bookmarks", "--args", json.dumps({"bookmarks": [{"url": "http://example.com:80/", "title": "Root"}]})])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["result"]["bookmarks"][0]["url"] == "http://example.com/"


def test_manifest_valid() -> None:
    manifest = json.loads((Path(__file__).resolve().parents[1] / "superai-plugin.json").read_text(encoding="utf-8"))
    assert manifest["id"] == mod.PLUGIN_ID
    assert manifest["category"] == "浏览器与网页"
    assert manifest["execution_mode"] == "local_bridge"
