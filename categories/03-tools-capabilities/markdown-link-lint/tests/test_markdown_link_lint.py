"""Tests for markdown-link-lint plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import markdown_link_lint as mod

DOC = """# Guide Title

## Getting Started

```bash
# Not a heading
```

### Install

## Getting Started

See [install](#install), [broken](#geting-started), [rel](docs/setup.md), [empty](), and [ref][okref].

[okref]: https://example.com/docs
[unused]: https://example.com/old
"""


def test_manifest_strict_v2() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-markdown-link-lint"
    assert manifest["category"] == "工具与能力"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["zero_trust_verified"] is True


def test_extract_headings_skips_fences_and_dedupes_slugs() -> None:
    res = mod.extract_headings(DOC)
    assert res["heading_count"] == 4
    assert res["anchors"] == ["guide-title", "getting-started", "install", "getting-started-1"]


def test_build_toc_nested() -> None:
    res = mod.build_toc(DOC, min_level=2, max_level=3)
    assert res["entry_count"] == 3
    assert "- [Getting Started](#getting-started)" in res["toc"]
    assert "  - [Install](#install)" in res["toc"]


def test_audit_links_detects_anchor_empty_rel_and_orphan() -> None:
    res = mod.audit_links(DOC, known_files=["README.md"])
    rules = {i["rule"] for i in res["issues"]}
    assert "broken-anchor" in rules
    assert "empty-link" in rules
    assert "missing-relative-file" in rules
    assert "orphan-ref-def" in rules
    assert res["valid"] is False


def test_audit_links_blocks_unsafe_scheme() -> None:
    res = mod.audit_links("# Top\nClick [x](javascript:alert(1)).\n")
    assert any(i["rule"] == "unsafe-scheme" for i in res["issues"])


def test_fix_broken_anchors() -> None:
    res = mod.fix_broken_anchors("# Guide\n## Getting Started\nSee [here](#geting-started) and [nope](#zzzzzz).\n")
    assert res["fixed_count"] == 1
    assert res["changes"][0]["to"] == "#getting-started"
    assert "(#getting-started)" in res["markdown"]
    assert res["unresolved_count"] == 1


def test_check_heading_structure() -> None:
    bad = "# One\n### Skipped\n# Two\n## Dup\n## Dup\n```py\n"
    res = mod.check_heading_structure(bad)
    rules = {i["rule"] for i in res["issues"]}
    assert {"skipped-level", "multiple-h1", "duplicate-heading", "unclosed-code-fence"}.issubset(rules)


def test_error_handling_and_envelope() -> None:
    assert mod.handle_tool("build_toc", {"markdown": "# A", "min_level": 4, "max_level": 2})["ok"] is False
    assert mod.handle_tool("fix_broken_anchors", {"markdown": "# A", "min_similarity": 0})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    ok = mod.handle_tool("extract_headings", {"markdown": "# 中文标题\n"})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["tool"] == "extract_headings"
    assert ok["result"]["anchors"] == ["中文标题"]


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"markdown": "# Top\n## Sub\n"})
    assert mod.main(["--tool", "build_toc", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert "[Sub](#sub)" in out["result"]["toc"]
