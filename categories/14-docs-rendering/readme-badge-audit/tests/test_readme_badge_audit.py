"""Unit tests for readme-badge-audit plugin."""

from __future__ import annotations

import json

import pytest

from src.readme_badge_audit import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_readme,
    audit_readme_links,
    generate_readme_skeleton,
    handle_tool_call,
    main,
    render_audit_report_markdown,
)

GOOD_README = """# Sample Tool
## Overview / 简介
Compact bilingual overview of the tool.

## Installation
```bash
python -m pip install sample-tool
```

## Features & API
- Clean API

## Usage
```bash
sample-tool --help
```

## Testing
```bash
python -m pytest -q
```

## License
MIT License
"""


def test_plugin_id_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-readme-badge-audit"
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_readme",
        "audit_readme_links",
        "generate_readme_skeleton",
        "render_audit_report_markdown",
    }


def test_audit_readme_perfect_score() -> None:
    res = audit_readme(GOOD_README, require_bilingual=True)
    assert res["score"] == 100
    assert res["grade"] == "A"
    assert res["bilingual"] is True
    assert res["missing_sections"] == []


def test_audit_readme_detects_placeholders_and_fences() -> None:
    bad = "## Usage\nTODO finish <your-name> section.\n```\nunclosed"
    res = audit_readme(bad, require_bilingual=True)
    assert res["score"] < 50
    codes = {f["code"] for f in res["findings"]}
    assert "MISSING_H1" in codes
    assert "STALE_PLACEHOLDERS" in codes
    assert "UNCLOSED_CODE_FENCE" in codes
    assert "NOT_BILINGUAL" in codes


def test_audit_readme_links_relative_alt_and_unsafe() -> None:
    md = "![](badge.svg)\n[Guide](docs/guide.md)\n[Broken](docs/nope.md)\n[Bad](javascript:void(0))\n[Ext](https://api.example.com)"
    res = audit_readme_links(md, known_files=["docs/guide.md"])
    assert res["valid"] is False
    assert res["missing_alt_count"] == 1
    assert res["broken_relative_count"] == 1
    assert res["unsafe_count"] == 1
    assert res["external_link_count"] == 1


def test_generate_readme_skeleton_scores_100() -> None:
    skel = generate_readme_skeleton("My MCP Tool", project_type="mcp_plugin")
    assert "python -m src.my_mcp_tool --list-tools" in skel["markdown"]
    scored = audit_readme(skel["markdown"], require_bilingual=True)
    assert scored["score"] == 100


def test_render_audit_report_markdown() -> None:
    out = render_audit_report_markdown(GOOD_README, title="QA Check")
    assert "# QA Check" in out["markdown"]
    assert "`100/100`" in out["markdown"]


def test_invalid_project_type_raises() -> None:
    with pytest.raises(ValueError, match="Unsupported project_type"):
        generate_readme_skeleton("Demo", project_type="ruby")


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    out = handle_tool_call("audit_readme", {"markdown": GOOD_README})
    assert out["grade"] == "A"
