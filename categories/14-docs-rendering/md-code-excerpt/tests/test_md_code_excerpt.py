"""Unit tests for md-code-excerpt plugin."""

from __future__ import annotations

import json

import pytest

from src.md_code_excerpt import (
    PLUGIN_ID,
    TOOL_SPEC,
    extract_code_excerpts,
    handle_tool_call,
    main,
    render_excerpt_report,
    sync_code_excerpts,
    verify_code_excerpts,
)

SOURCES = {
    "app.py": "def add(a, b):\n    return a + b\n\n# region greeting\ndef hello():\n    return 'hi'\n# endregion\n",
}

DOC = """# Usage

<!-- excerpt: app.py#L1-L2 -->
```python
def add(a, b):
    return a - b
```

<!-- excerpt: app.py#greeting -->
```python
def hello():
    return 'hi'
```
"""


def test_plugin_id_and_spec() -> None:
    assert PLUGIN_ID == "superai-md-code-excerpt"
    assert {t["name"] for t in TOOL_SPEC} == {
        "extract_code_excerpts",
        "verify_code_excerpts",
        "sync_code_excerpts",
        "render_excerpt_report",
    }


def test_extract_code_excerpts() -> None:
    res = extract_code_excerpts(DOC)
    assert res["excerpt_count"] == 2
    assert res["excerpts"][0]["source"] == "app.py"
    assert res["excerpts"][0]["anchor"] == "L1-L2"
    assert res["excerpts"][1]["anchor"] == "greeting"


def test_verify_detects_drift_and_sync_matches() -> None:
    res = verify_code_excerpts(DOC, SOURCES)
    assert res["in_sync"] is False
    assert res["drifted_count"] == 1
    assert res["missing_count"] == 0
    assert "return a + b" in res["results"][0]["diff"]


def test_sync_code_excerpts_fixes_drift() -> None:
    synced = sync_code_excerpts(DOC, SOURCES)
    assert synced["updated_count"] == 1
    assert "return a + b" in synced["markdown"]
    after = verify_code_excerpts(synced["markdown"], SOURCES)
    assert after["in_sync"] is True


def test_verify_missing_source_and_bad_range() -> None:
    md = "<!-- excerpt: nope.py#L1-L2 -->\n```py\nx\n```\n<!-- excerpt: app.py#L1-L99 -->\n```py\ny\n```\n"
    res = verify_code_excerpts(md, SOURCES)
    assert res["missing_count"] == 2
    statuses = [r["status"] for r in res["results"]]
    assert statuses == ["missing_source", "invalid_anchor"]


def test_render_excerpt_report() -> None:
    rep = render_excerpt_report(DOC, SOURCES, title="Snippet Audit")
    assert rep["in_sync"] is False
    assert "# Snippet Audit" in rep["markdown"]
    assert "```diff" in rep["markdown"]


def test_invalid_inputs_raise() -> None:
    with pytest.raises(ValueError, match="must be a dict"):
        verify_code_excerpts(DOC, "bad")  # type: ignore[arg-type]


def test_dispatch_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("extract_code_excerpts", {"markdown": DOC})
    assert res["excerpt_count"] == 2
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)) == 4
