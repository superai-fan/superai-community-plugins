"""Unit tests for md-diff-changelog plugin."""

from __future__ import annotations

import json

import pytest

from src.md_diff_changelog import (
    PLUGIN_ID,
    TOOL_SPEC,
    diff_code_blocks,
    diff_doc_sections,
    diff_markdown_tables,
    generate_migration_notes,
    handle_tool_call,
    main,
)

V1 = """# SDK Guide

## Auth
Use legacy key header.

```python
client = OldClient()
```

## Endpoints
| Path | Method |
| --- | --- |
| /v1/users | GET |
| /v1/old | POST |

## Deprecated
Will be removed.
"""

V2 = """# SDK Guide

## Auth
Use bearer token header.

```python
client = NewClient()
```

## Endpoints
| Path | Method |
| --- | --- |
| /v2/users | GET |

## Streaming
New SSE endpoint.
"""


def test_plugin_id_and_spec() -> None:
    assert PLUGIN_ID == "superai-md-diff-changelog"
    assert {t["name"] for t in TOOL_SPEC} == {
        "diff_doc_sections",
        "diff_code_blocks",
        "diff_markdown_tables",
        "generate_migration_notes",
    }


def test_diff_doc_sections() -> None:
    res = diff_doc_sections(V1, V2)
    assert res["added_count"] == 1
    assert res["removed_count"] == 1
    assert res["modified_count"] == 2
    assert res["added"][0]["title"] == "Streaming"
    assert res["removed"][0]["title"] == "Deprecated"


def test_diff_code_blocks() -> None:
    res = diff_code_blocks(V1, V2)
    assert res["old_count"] == 1
    assert res["new_count"] == 1
    assert res["added_count"] == 1
    assert res["removed_count"] == 1


def test_diff_markdown_tables() -> None:
    res = diff_markdown_tables(V1, V2)
    assert res["change_count"] == 1
    ch = res["changes"][0]
    assert ch["kind"] == "modified_table"
    assert len(ch["added_rows"]) == 1
    assert len(ch["removed_rows"]) == 2


def test_generate_migration_notes() -> None:
    out = generate_migration_notes(V1, V2, from_version="1.0", to_version="2.0")
    assert out["has_changes"] is True
    assert out["breaking_section_count"] == 1
    assert "# Migration Notes (1.0 -> 2.0)" in out["markdown"]
    assert "## Removed Sections (Action Required)" in out["markdown"]
    assert "`Deprecated`" in out["markdown"]


def test_identical_docs_no_changes() -> None:
    out = generate_migration_notes(V1, V1)
    assert out["has_changes"] is False
    assert out["breaking_section_count"] == 0


def test_invalid_inputs_raise() -> None:
    with pytest.raises(ValueError, match="must be a string"):
        diff_doc_sections(123, V2)  # type: ignore[arg-type]


def test_dispatch_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("diff_doc_sections", {"old_md": V1, "new_md": V2})
    assert res["added_count"] == 1
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})
    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)) == 4
