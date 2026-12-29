"""Unit tests for rag-doc-freshness plugin."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_freshness,
    build_refresh_queue,
    handle_tool_call,
    scan_deprecated_refs,
    summarize_kb_health,
)
from src.rag_doc_freshness import main


def _docs() -> list[dict]:
    return [
        {"id": "d1", "title": "Auth Guide", "category": "security", "owner": "sec", "updated_at": "2026-12-01", "monthly_queries": 500, "text": "Use v2 tokens."},
        {"id": "d2", "title": "Legacy Pricing", "category": "pricing", "owner": "biz", "updated_at": "2026-08-01", "monthly_queries": 900, "text": "Plan OldTier costs $10."},
        {"id": "d3", "title": "Old Runbook", "category": "runbook", "owner": "ops", "updated_at": "2025-01-01", "monthly_queries": 100, "text": "Manual failover steps."},
        {"id": "d4", "title": "API Notes", "category": "api", "owner": "dev", "updated_at": "2026-09-20", "monthly_queries": 300, "text": "Current endpoint notes."},
    ]


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-rag-doc-freshness"
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_freshness",
        "build_refresh_queue",
        "scan_deprecated_refs",
        "summarize_kb_health",
    }


def test_audit_freshness_statuses():
    res = audit_freshness(_docs(), as_of="2026-12-26", deprecated_terms={"OldTier": "ProTier"})
    st = {d["id"]: d["status"] for d in res["docs"]}
    assert st["d1"] == "fresh"
    assert st["d2"] == "expired"
    assert st["d3"] == "expired"
    assert st["d4"] == "review_soon"


def test_build_refresh_queue_prioritizes_traffic():
    q = build_refresh_queue(_docs(), as_of="2026-12-26", deprecated_terms={"OldTier": "ProTier"})
    assert q["total_needing_action"] == 3
    assert q["queue"][0]["id"] in {"d2", "d3"}
    assert "biz" in q["by_owner"]


def test_scan_deprecated_refs():
    res = scan_deprecated_refs(_docs(), {"OldTier": "ProTier"})
    assert res["affected_doc_count"] == 1
    assert res["findings"][0]["id"] == "d2"


def test_summarize_kb_health():
    summary = summarize_kb_health(_docs(), as_of="2026-12-26")
    assert 0 < summary["health_score"] < 100
    assert summary["stale_traffic_exposure"] > 0.5


def test_explicit_expiry_date():
    docs = [{"id": "x", "updated_at": "2026-12-20", "expires_at": "2026-12-25", "category": "general"}]
    res = audit_freshness(docs, as_of="2026-12-26")
    assert res["docs"][0]["status"] == "expired"
    assert res["docs"][0]["explicit_expired"] is True


def test_handle_tool_call_and_errors():
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    with pytest.raises(ValueError, match="non-empty"):
        audit_freshness([], as_of="2026-12-26")
    res = handle_tool_call("summarize_kb_health", {"docs": _docs(), "as_of": "2026-12-26"})
    assert res["doc_count"] == 4


def test_cli_list_tools_and_invoke(capsys):
    assert main(["--list-tools"]) == 0
    spec = json.loads(capsys.readouterr().out)
    assert spec["plugin_id"] == PLUGIN_ID
    args = json.dumps({"docs": _docs(), "as_of": "2026-12-26"})
    assert main(["--tool", "audit_freshness", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["doc_count"] == 4
