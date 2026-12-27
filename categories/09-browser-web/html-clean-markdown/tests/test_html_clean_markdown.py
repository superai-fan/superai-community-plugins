"""Tests for html-clean-markdown plugin."""

from __future__ import annotations

import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import html_clean_markdown as mod  # noqa: E402

SAMPLE_HTML = """<!doctype html>
<html lang="en">
<head>
  <title>Clean Web Guide</title>
  <meta name="description" content="Convert messy HTML to Markdown cleanly.">
  <meta name="author" content="Ada">
  <meta name="keywords" content="html, markdown, parser">
  <meta property="og:title" content="OG Clean Web Guide">
  <meta property="og:image" content="/assets/cover.png">
  <link rel="canonical" href="/guide/clean">
  <style>.hidden { display: none; }</style>
</head>
<body>
  <nav><a href="/home">Home</a><a href="/pricing">Pricing</a></nav>
  <div class="ad-banner">Buy something now!</div>
  <article>
    <h1>Main Title</h1>
    <p>Hello <strong>world</strong> and <em>friends</em>. Read <a href="/docs">Docs</a>.</p>
    <h2>Steps</h2>
    <ol><li>First item</li><li>Second item</li></ol>
    <pre><code class="language-python">print("hi")</code></pre>
    <table>
      <tr><th>Name</th><th>Role</th></tr>
      <tr><td>Alice</td><td>Admin | Dev</td></tr>
    </table>
    <p><img src="/img/pic.png" alt="Sample"></p>
  </article>
  <footer>Copyright notice</footer>
  <script>var tracking = 1;</script>
</body>
</html>"""


def test_html_to_markdown_strips_noise_and_preserves_structure() -> None:
    res = mod.handle_tool(
        "html_to_markdown",
        {"html": SAMPLE_HTML, "base_url": "https://example.com/blog/"},
    )
    assert res["ok"] is True
    md = res["result"]["markdown"]
    assert "# Main Title" in md
    assert "**world**" in md
    assert "*friends*" in md
    assert "[Docs](https://example.com/docs)" in md
    assert "![Sample](https://example.com/img/pic.png)" in md
    assert "1. First item" in md
    assert "```python\nprint(\"hi\")\n```" in md
    assert "| Alice | Admin \\| Dev |" in md
    assert "Buy something" not in md
    assert "tracking" not in md
    assert "Copyright notice" not in md
    assert "Pricing" not in md


def test_extract_metadata() -> None:
    res = mod.handle_tool(
        "extract_metadata",
        {"html": SAMPLE_HTML, "base_url": "https://example.com"},
    )
    assert res["ok"] is True
    meta = res["result"]
    assert meta["title"] == "Clean Web Guide"
    assert meta["lang"] == "en"
    assert meta["author"] == "Ada"
    assert meta["keywords"] == ["html", "markdown", "parser"]
    assert meta["canonical"] == "https://example.com/guide/clean"
    assert meta["opengraph"]["og:image"] == "https://example.com/assets/cover.png"
    assert [h["level"] for h in meta["headings"]] == [1, 2]


def test_strip_html_noise_and_unsafe_urls() -> None:
    noisy = (
        '<div class="cookie-banner">Accept cookies</div>'
        '<p><a href="javascript:alert(1)">Bad</a> '
        '<a href="https://example.org/ok">Good</a></p>'
        '<script>var x = 2;</script>'
    )
    res = mod.handle_tool("strip_html_noise", {"html": noisy})
    assert res["ok"] is True
    cleaned = res["result"]["clean_html"]
    assert res["result"]["removed_blocks"] >= 2
    assert "Accept cookies" not in cleaned
    assert "javascript:" not in cleaned
    assert "https://example.org/ok" in cleaned


def test_include_images_false_and_strip_header() -> None:
    html_doc = '<header><h1>Site Top</h1></header><p>Body <img src="https://example.com/a.png" alt="A"></p>'
    res = mod.handle_tool(
        "html_to_markdown",
        {"html": html_doc, "strip_header": True, "include_images": False, "include_metadata": False},
    )
    assert res["ok"] is True
    assert "Site Top" not in res["result"]["markdown"]
    assert "![A]" not in res["result"]["markdown"]
    assert "metadata" not in res["result"]


def test_handle_tool_error_cases() -> None:
    assert mod.handle_tool("unknown", {"html": "<p>x</p>"})["ok"] is False
    assert mod.handle_tool("html_to_markdown", {"html": 123})["ok"] is False
    assert mod.handle_tool("html_to_markdown", {"html": "<p>x</p>", "base_url": 99})["ok"] is False


def test_cli_main(capsys) -> None:
    rc = mod.main(["--list-tools"])
    assert rc == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == "superai-html-clean-markdown"
    assert len(listed["tools"]) == 3

    rc2 = mod.main(["--tool", "html_to_markdown", "--args", json.dumps({"html": "<h2>Hi</h2>"})])
    assert rc2 == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["result"]["markdown"] == "## Hi"

    rc3 = mod.main(["--tool", "html_to_markdown", "--args", "{bad"])
    assert rc3 == 1


def test_manifest_valid() -> None:
    manifest_path = Path(__file__).resolve().parents[1] / "superai-plugin.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["id"] == mod.PLUGIN_ID
    assert manifest["slug"] == "html-clean-markdown"
    assert manifest["category"] == "浏览器与网页"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True
