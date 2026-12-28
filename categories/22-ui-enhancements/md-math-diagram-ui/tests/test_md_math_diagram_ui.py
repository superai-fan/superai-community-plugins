"""Tests for md-math-diagram-ui."""

from __future__ import annotations

import json
from pathlib import Path
import sys

PLUGIN_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN_DIR / "src"))

import md_math_diagram_ui as mod  # noqa: E402

SAMPLE_MD = """# Physics Notes

Einstein wrote $E = mc^2$ and escaped \\$5 costs. Inline code `$not_math$` is skipped.

$$
\\frac{a}{b} = c
$$

```python
x = "$also_not_math$"
```

```mermaid
flowchart LR
  A[Start] --> B[End]
```
"""


def test_inspect_markdown_valid_blocks() -> None:
    res = mod.handle_tool("inspect_markdown", {"markdown": SAMPLE_MD})
    assert res["ok"] is True
    out = res["result"]
    assert out["valid"] is True
    assert out["counts"]["inline_math"] == 1
    assert out["counts"]["display_math"] == 1
    assert out["counts"]["code_blocks"] == 1
    assert out["counts"]["mermaid_blocks"] == 1
    assert out["mermaid_blocks"][0]["diagram_type"] == "flowchart"


def test_inspect_markdown_detects_unclosed_and_unbalanced() -> None:
    bad = "Broken $x + {1$ and unclosed $y\n\n$$\n\\frac{1\n$$\n\n```js\nconst a = 1;"
    res = mod.handle_tool("inspect_markdown", {"markdown": bad})
    assert res["ok"] is True
    codes = {i["code"] for i in res["result"]["issues"]}
    assert "unbalanced_braces" in codes
    assert "unclosed_inline_math" in codes
    assert "unclosed_code_fence" in codes


def test_inspect_markdown_unclosed_display_math() -> None:
    res = mod.handle_tool("inspect_markdown", {"markdown": "$$\nE = mc^2\n"})
    assert res["ok"] is True
    assert res["result"]["valid"] is False
    assert res["result"]["issues"][0]["code"] == "unclosed_display_math"


def test_render_preview_html_self_contained_and_escaped() -> None:
    md = "# Title <raw>\nFormula $a < b$\n```mermaid\nsequenceDiagram\nA->>B: Hi\n```"
    res = mod.handle_tool("render_preview_html", {"markdown": md, "theme": "light", "title": "T & 1"})
    assert res["ok"] is True
    html_out = res["result"]["html"]
    assert "Title &lt;raw&gt;" in html_out
    assert 'data-math-mode="inline"' in html_out
    assert 'data-diagram-type="sequencediagram"' in html_out
    assert "https://" not in html_out
    assert "http://" not in html_out


def test_extract_outline_stats() -> None:
    res = mod.handle_tool("extract_outline", {"markdown": "# Intro\nHello world\n## Details\nMore text."})
    assert res["ok"] is True
    out = res["result"]
    assert [h["slug"] for h in out["headings"]] == ["intro", "details"]
    assert out["word_count"] >= 6
    assert out["reading_time_min"] == 1


def test_error_handling() -> None:
    assert mod.handle_tool("nope", {})["ok"] is False
    assert mod.handle_tool("inspect_markdown", {"markdown": 123})["ok"] is False
    assert mod.handle_tool("render_preview_html", {"markdown": "hi", "theme": "purple"})["ok"] is False


def test_cli_main_and_manifest(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == "superai-md-math-diagram-ui"
    assert mod.main(["--tool", "extract_outline", "--args", '{"markdown":"# H"}']) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["ok"] is True and payload["result"]["counts"]["headings"] == 1

    manifest = json.loads((PLUGIN_DIR / "superai-plugin.json").read_text(encoding="utf-8"))
    assert manifest["slug"] == "md-math-diagram-ui"
    assert manifest["category"] == "UI 增强"
