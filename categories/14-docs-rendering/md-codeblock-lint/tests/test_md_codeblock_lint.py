"""Unit tests for md-codeblock-lint plugin."""

from __future__ import annotations

import json

import pytest

from src.md_codeblock_lint import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_code_blocks,
    extract_code_blocks,
    handle_tool_call,
    main,
    render_codeblock_report_markdown,
    summarize_code_languages,
)

GOOD_DOC = """# Examples
```json
{"name": "demo", "count": 3}
```

```python
def add(a: int, b: int) -> int:
    return a + b
```

```ini
[server]
port = 8080
```
"""


def test_plugin_id_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-md-codeblock-lint"
    assert {t["name"] for t in TOOL_SPEC} == {
        "extract_code_blocks",
        "audit_code_blocks",
        "summarize_code_languages",
        "render_codeblock_report_markdown",
    }


def test_extract_code_blocks_counts_and_tilde() -> None:
    md = GOOD_DOC + "\n~~~bash\necho hi\n~~~\n"
    res = extract_code_blocks(md)
    assert res["block_count"] == 4
    assert res["has_unclosed_fence"] is False


def test_audit_code_blocks_clean_pass() -> None:
    res = audit_code_blocks(GOOD_DOC, max_line_width=80)
    assert res["valid"] is True
    assert res["syntax_checked"] == 3
    assert res["syntax_error_count"] == 0


def test_audit_code_blocks_catches_syntax_and_style() -> None:
    bad = (
        "```json\n{bad json}\n```\n"
        "```python\ndef broken(:\n```\n"
        "```ini\nno_section = 1\n```\n"
        "```\n" + ("x" * 120) + "\n"
    )
    res = audit_code_blocks(bad, max_line_width=100)
    assert res["valid"] is False
    codes = {f["code"] for f in res["findings"]}
    assert "SYNTAX_ERROR" in codes
    assert "MISSING_LANGUAGE_TAG" in codes
    assert "LINE_WIDTH_OVERFLOW" in codes
    assert "UNCLOSED_FENCE" in codes


def test_summarize_code_languages() -> None:
    s = summarize_code_languages(GOOD_DOC)
    assert s["block_count"] == 3
    assert s["total_lines"] == 5
    langs = {row["language"] for row in s["languages"]}
    assert langs == {"json", "python", "ini"}


def test_render_codeblock_report_markdown() -> None:
    out = render_codeblock_report_markdown(GOOD_DOC, title="Snippet Audit")
    assert out["valid"] is True
    assert "# Snippet Audit" in out["markdown"]
    assert "`PASS`" in out["markdown"]


def test_invalid_max_line_width_raises() -> None:
    with pytest.raises(ValueError, match="must be positive"):
        audit_code_blocks(GOOD_DOC, max_line_width=0)


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    out = handle_tool_call("audit_code_blocks", {"markdown": GOOD_DOC})
    assert out["valid"] is True
