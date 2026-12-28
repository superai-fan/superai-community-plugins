"""Unit tests for doc-heading-lint plugin."""

from __future__ import annotations

import json

import pytest

from src.doc_heading_lint import (
    PLUGIN_ID,
    TOOL_SPEC,
    auto_number_headings,
    extract_heading_outline,
    handle_tool_call,
    lint_headings,
    main,
    strip_heading_numbers,
)

MESSY_DOC = """# Main Title

## Overview.

#### Deep Jump

##### Too Deep

## Overview

# Extra H1

```bash
# Not a heading comment
```
"""


def test_plugin_id_and_spec() -> None:
    assert PLUGIN_ID == "superai-doc-heading-lint"
    assert {t["name"] for t in TOOL_SPEC} == {
        "lint_headings",
        "auto_number_headings",
        "strip_heading_numbers",
        "extract_heading_outline",
    }


def test_lint_headings_detects_all_rules() -> None:
    res = lint_headings(MESSY_DOC, max_depth=4)
    assert res["valid"] is False
    codes = {i["code"] for i in res["issues"]}
    assert "skipped_level" in codes
    assert "max_depth_exceeded" in codes
    assert "trailing_punctuation" in codes
    assert "duplicate_heading" in codes
    assert "multiple_h1" in codes
    assert res["heading_count"] == 6


def test_lint_headings_missing_h1_and_clean() -> None:
    no_h1 = "## Only H2\n"
    res = lint_headings(no_h1, require_h1=True)
    assert res["valid"] is False
    assert res["issues"][0]["code"] == "missing_h1"

    clean = "# Doc\n\n## Intro\n\n### Scope\n"
    ok = lint_headings(clean)
    assert ok["valid"] is True
    assert ok["warning_count"] == 0


def test_auto_number_headings_and_strip() -> None:
    doc = "# Guide\n\n## Setup\n\n### Install\n\n### Verify\n\n## Deploy\n"
    num = auto_number_headings(doc, start_level=2, max_level=4)
    assert num["numbered_count"] == 4
    assert "## 1. Setup" in num["markdown"]
    assert "### 1.1 Install" in num["markdown"]
    assert "### 1.2 Verify" in num["markdown"]
    assert "## 2. Deploy" in num["markdown"]

    stripped = strip_heading_numbers(num["markdown"])
    assert stripped["stripped_count"] == 4
    assert stripped["markdown"] == doc


def test_auto_number_skips_code_fence() -> None:
    doc = "# Title\n\n```sh\n## fake comment\n```\n\n## Real\n"
    res = auto_number_headings(doc)
    assert "## fake comment" in res["markdown"]
    assert "## 1. Real" in res["markdown"]


def test_extract_heading_outline() -> None:
    doc = "# Root\n\n## Alpha\n\n### Beta\n"
    out = extract_heading_outline(doc)
    assert out["heading_count"] == 3
    assert out["max_level"] == 3
    assert out["outline_markdown"] == "- Root\n  - Alpha\n    - Beta"


def test_invalid_params_raise() -> None:
    with pytest.raises(ValueError, match="max_depth"):
        lint_headings("# A\n", max_depth=9)
    with pytest.raises(ValueError, match="start_level"):
        auto_number_headings("# A\n", start_level=4, max_level=2)


def test_dispatch_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("extract_heading_outline", {"markdown": "# Hi\n## Sub\n"})
    assert res["heading_count"] == 2
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})
    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)) == 4
