"""Unit tests for doc-freshness-map plugin."""

from __future__ import annotations

import json

import pytest

from src.doc_freshness_map import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_doc_freshness,
    build_refresh_schedule,
    handle_tool_call,
    main,
    render_freshness_html,
    summarize_owner_decay,
)

DOCS = [
    {"path": "auth.md", "owner": "security", "last_reviewed": "2026-01-01", "ttl_days": 180, "monthly_views": 5000},
    {"path": "api.md", "owner": "platform", "last_reviewed": "2026-07-15", "ttl_days": 180, "monthly_views": 1000},
    {"path": "intro.md", "owner": "docs", "last_reviewed": "2026-11-20", "ttl_days": 180, "monthly_views": 3000},
    {"path": "legacy.md", "owner": "", "last_reviewed": "", "ttl_days": 90, "monthly_views": 500},
]


def test_plugin_id_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-doc-freshness-map"
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_doc_freshness",
        "build_refresh_schedule",
        "summarize_owner_decay",
        "render_freshness_html",
    }


def test_audit_doc_freshness_statuses_and_priority() -> None:
    res = audit_doc_freshness(DOCS, reference_date="2026-12-26", due_soon_days=30)
    assert res["counts"]["stale"] == 1
    assert res["counts"]["due_soon"] == 1
    assert res["counts"]["fresh"] == 1
    assert res["counts"]["missing_date"] == 1
    assert res["unowned_count"] == 1
    assert res["docs"][0]["path"] == "auth.md"


def test_build_refresh_schedule_batches() -> None:
    sched = build_refresh_schedule(DOCS, reference_date="2026-12-26", docs_per_week=2)
    assert sched["queued_count"] == 3
    assert sched["weeks_needed"] == 2
    assert sched["batches"][0]["count"] == 2


def test_summarize_owner_decay() -> None:
    s = summarize_owner_decay(DOCS, reference_date="2026-12-26")
    assert s["owner_count"] == 4
    by_owner = {o["owner"]: o for o in s["owners"]}
    assert by_owner["security"]["views_at_risk"] == 5000
    assert by_owner["docs"]["fresh_pct"] == 100.0


def test_render_freshness_html_zero_cdn_and_escaped() -> None:
    docs = [dict(DOCS[0], path="<xss>.md")]
    out = render_freshness_html(docs, title="Decay <Map>", reference_date="2026-12-26")
    doc = out["html"]
    assert "<!DOCTYPE html>" in doc
    assert "https://" not in doc
    assert "<script" not in doc
    assert "&lt;xss&gt;.md" in doc
    assert "Decay &lt;Map&gt;" in doc


def test_invalid_docs_per_week_raises() -> None:
    with pytest.raises(ValueError, match="must be positive"):
        build_refresh_schedule(DOCS, docs_per_week=0)


def test_empty_docs_raises() -> None:
    with pytest.raises(ValueError, match="non-empty list"):
        audit_doc_freshness([])


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    out = handle_tool_call("audit_doc_freshness", {"docs": DOCS, "reference_date": "2026-12-26"})
    assert out["doc_count"] == 4
