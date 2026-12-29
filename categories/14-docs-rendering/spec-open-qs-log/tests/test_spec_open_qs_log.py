"""Unit tests for spec-open-qs-log plugin."""

from __future__ import annotations

import json

import pytest

from src.spec_open_qs_log import (
    PLUGIN_ID,
    TOOL_SPEC,
    check_signoff_gate,
    extract_open_items,
    handle_tool_call,
    main,
    render_status_table,
    summarize_by_owner,
)

RFC_DOC = """# Caching RFC

## Architecture
- [DECISION] Use write-through invalidation @alice due:2026-12-10
- [OPEN][P0] Confirm max TTL policy @bob due:2026-12-20

## Rollout
- [TBD][P1] Canary percentage for phase 1

```md
- [OPEN][P0] Ignored inside code block
```
"""


def test_plugin_id_and_spec() -> None:
    assert PLUGIN_ID == "superai-spec-open-qs-log"
    assert {t["name"] for t in TOOL_SPEC} == {
        "extract_open_items",
        "check_signoff_gate",
        "render_status_table",
        "summarize_by_owner",
    }


def test_extract_open_items_skips_code_fence() -> None:
    res = extract_open_items(RFC_DOC)
    assert res["total_count"] == 3
    assert res["open_count"] == 2
    assert res["closed_count"] == 1
    assert res["items"][1]["priority"] == "P0"
    assert res["items"][1]["owner"] == "bob"


def test_check_signoff_gate_blocked() -> None:
    gate = check_signoff_gate(RFC_DOC, as_of="2026-12-26")
    assert gate["ready_for_signoff"] is False
    assert gate["blocker_count"] == 1
    assert gate["warning_count"] == 2
    codes = {w["code"] for w in gate["warnings"]}
    assert codes == {"overdue", "missing_owner"}


def test_check_signoff_gate_ready() -> None:
    clean = "# RFC\n- [DECISION] Approved schema @alice\n- [OPEN][P2] Nice-to-have polish @carol due:2027-01-15\n"
    gate = check_signoff_gate(clean, as_of="2026-12-26")
    assert gate["ready_for_signoff"] is True
    assert gate["warning_count"] == 0


def test_summarize_by_owner() -> None:
    res = summarize_by_owner(RFC_DOC, as_of="2026-12-26")
    by_o = {r["owner"]: r for r in res["owners"]}
    assert by_o["alice"]["closed"] == 1
    assert by_o["bob"]["p0_open"] == 1
    assert by_o["bob"]["overdue"] == 1
    assert by_o["unassigned"]["open"] == 1


def test_render_status_table() -> None:
    out = render_status_table(RFC_DOC, title="RFC Tracker", as_of="2026-12-26")
    assert out["ready_for_signoff"] is False
    assert "BLOCKED (1 P0)" in out["markdown"]
    assert "2026-12-20 (!)" in out["markdown"]


def test_invalid_date_raises() -> None:
    with pytest.raises(ValueError, match="YYYY-MM-DD"):
        check_signoff_gate(RFC_DOC, as_of="12/26/2026")


def test_dispatch_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("extract_open_items", {"markdown": RFC_DOC})
    assert res["total_count"] == 3
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)) == 4
