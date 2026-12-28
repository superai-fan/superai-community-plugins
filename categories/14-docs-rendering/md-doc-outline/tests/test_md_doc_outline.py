"""Unit tests for md-doc-outline plugin."""

from __future__ import annotations

import json
from pathlib import Path
import sys

PLUGIN_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN_ROOT / "src"))

import md_doc_outline as mod  # noqa: E402

SAMPLE_MD = """# Product Spec
Intro paragraph with **bold** text and [docs](https://example.com/docs).

## Architecture
- API Gateway
- Worker Pool

```python
# not a heading
def run():
    return 1
```

### Data Flow
> Speaker note about latency

| Stage | SLA |
| --- | --- |
| Ingest | 50ms |

## Architecture
Duplicate section title for anchor check.
"""


def test_build_outline_nested_and_unique_anchors() -> None:
    res = mod.handle_tool("build_outline", {"markdown": SAMPLE_MD, "max_depth": 4})
    assert res["ok"] is True
    data = res["result"]
    assert data["heading_count"] == 4
    anchors = [h["anchor"] for h in data["headings"]]
    assert anchors == ["product-spec", "architecture", "data-flow", "architecture-1"]
    assert data["tree"][0]["children"][0]["children"][0]["title"] == "Data Flow"
    assert "- [Data Flow](#data-flow)" in data["toc_markdown"]
    assert data["word_count"] > 10


def test_render_print_html_self_contained_and_escaped() -> None:
    evil_md = "# Title\n\n<script>alert(1)</script>\n\n[bad](javascript:alert(1))\n\n[ok](https://example.org)"
    res = mod.handle_tool("render_print_html", {"markdown": evil_md, "page_size": "Letter"})
    assert res["ok"] is True
    html_out = res["result"]["html"]
    assert res["result"]["self_contained"] is True
    assert "@page { size: Letter;" in html_out
    assert "<script>" not in html_out
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html_out
    assert 'href="javascript:' not in html_out
    assert 'href="https://example.org"' in html_out
    assert "<iframe" not in html_out.lower()
    assert "<link" not in html_out.lower()


def test_render_print_html_tables_and_code() -> None:
    res = mod.handle_tool("render_print_html", {"markdown": SAMPLE_MD, "include_toc": True})
    assert res["ok"] is True
    html_out = res["result"]["html"]
    assert "<table><thead><tr><th>Stage</th><th>SLA</th></tr></thead>" in html_out
    assert '<code class="language-python">' in html_out
    assert '<nav class="toc">' in html_out


def test_split_slide_outline_bullets_and_notes() -> None:
    res = mod.handle_tool("split_slide_outline", {"markdown": SAMPLE_MD, "split_level": 2, "max_bullets_per_slide": 4})
    assert res["ok"] is True
    data = res["result"]
    assert data["slide_count"] == 3
    arch = data["slides"][1]
    assert arch["title"] == "Architecture"
    assert "API Gateway" in arch["bullets"]
    assert arch["code_block_count"] == 1
    assert "latency" in arch["speaker_notes"]
    assert "## Slide 2: Architecture" in data["slides_markdown"]


def test_error_handling_invalid_inputs() -> None:
    assert mod.handle_tool("unknown_tool", {})["ok"] is False
    assert mod.handle_tool("build_outline", {"markdown": 123})["ok"] is False
    assert mod.handle_tool("build_outline", {"markdown": "# H", "max_depth": 9})["ok"] is False
    assert mod.handle_tool("render_print_html", {"markdown": "# H", "page_size": "A3"})["ok"] is False
    assert mod.handle_tool("split_slide_outline", {"markdown": "# H", "split_level": 0})["ok"] is False


def test_cli_main_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == "superai-md-doc-outline"
    assert len(listed["tools"]) == 3

    code = mod.main(["--tool", "build_outline", "--args", json.dumps({"markdown": "# One\n## Two"})])
    assert code == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["heading_count"] == 2

    assert mod.main(["--tool", "build_outline", "--args", "{bad-json"]) == 1


def test_manifest_contract() -> None:
    manifest = json.loads((PLUGIN_ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert manifest["id"] == mod.PLUGIN_ID
    assert manifest["slug"] == "md-doc-outline"
    assert manifest["category"] == "文档与渲染"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["license"] == "MIT"
    assert manifest["zero_trust_verified"] is True
    assert len(manifest) == 14
