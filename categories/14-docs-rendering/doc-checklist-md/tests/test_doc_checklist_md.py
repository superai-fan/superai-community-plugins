"""Unit tests for doc-checklist-md plugin."""

from __future__ import annotations

import json

import pytest

from src.doc_checklist_md import (
    PLUGIN_ID,
    TOOL_SPEC,
    compute_checklist_rollup,
    extract_action_digest,
    handle_tool_call,
    main,
    parse_task_checklists,
    render_progress_markdown,
)

CHECKLIST = """# Launch Checklist

## Docs
- [x] Write quickstart @alice
- [x] Review API guide @alice

## QA
- [ ] Run load tests @bob due:2026-12-20 [P1]
- [ ] Sign off security [BLOCKED] @carol [P0]

```md
- [ ] Ignored fenced task
```
"""


def test_plugin_id_and_spec() -> None:
    assert PLUGIN_ID == "superai-doc-checklist-md"
    assert {t["name"] for t in TOOL_SPEC} == {
        "parse_task_checklists",
        "compute_checklist_rollup",
        "render_progress_markdown",
        "extract_action_digest",
    }


def test_parse_task_checklists_skips_fence() -> None:
    res = parse_task_checklists(CHECKLIST)
    assert res["total_count"] == 4
    assert res["done_count"] == 2
    assert res["open_count"] == 2


def test_compute_checklist_rollup() -> None:
    r = compute_checklist_rollup(CHECKLIST, as_of="2026-12-26")
    assert r["completion_pct"] == 50.0
    assert r["overdue_count"] == 1
    assert r["blocked_count"] == 1
    by_sec = {s["section"]: s for s in r["sections"]}
    assert by_sec["Docs"]["completion_pct"] == 100.0
    assert by_sec["QA"]["completion_pct"] == 0.0


def test_extract_action_digest_sorted_by_priority() -> None:
    d = extract_action_digest(CHECKLIST, as_of="2026-12-26")
    assert d["urgent_count"] == 2
    assert d["items"][0]["priority"] == "P0"
    assert d["items"][0]["reason"] == "blocked"
    assert d["items"][1]["reason"] == "overdue"


def test_render_progress_markdown() -> None:
    rep = render_progress_markdown(CHECKLIST, title="Release Readiness")
    assert "# Release Readiness" in rep["markdown"]
    assert "50.0%" in rep["markdown"]
    assert "## Attention Needed" in rep["markdown"]


def test_empty_checklist() -> None:
    r = compute_checklist_rollup("# Nothing here\n")
    assert r["total_count"] == 0
    assert r["completion_pct"] == 100.0


def test_invalid_inputs_raise() -> None:
    with pytest.raises(ValueError, match="YYYY-MM-DD"):
        compute_checklist_rollup(CHECKLIST, as_of="bad-date")
    with pytest.raises(ValueError, match="must be a string"):
        parse_task_checklists(123)  # type: ignore[arg-type]


def test_dispatch_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("compute_checklist_rollup", {"markdown": CHECKLIST})
    assert res["completion_pct"] == 50.0
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)) == 4
