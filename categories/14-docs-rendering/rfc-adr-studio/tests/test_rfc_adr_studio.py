"""Unit tests for rfc-adr-studio plugin."""

from __future__ import annotations

import json

import pytest

from src.rfc_adr_studio import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_decision_index,
    handle_tool_call,
    main,
    render_dependency_mermaid,
    transition_decision_status,
    validate_decision_doc,
)

VALID_ADR = """---
id: ADR-001
title: Adopt PostgreSQL
status: Proposed
date: 2026-12-26
authors: [Alice, Bob]
tags: [database, storage]
---
## Context
We need transactional integrity for billing records.

## Decision
Use PostgreSQL as primary OLTP store.

## Consequences
Requires automated backups and connection pooling.
"""


def test_plugin_id_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-rfc-adr-studio"
    assert {t["name"] for t in TOOL_SPEC} == {
        "validate_decision_doc",
        "transition_decision_status",
        "build_decision_index",
        "render_dependency_mermaid",
    }


def test_validate_decision_doc_valid_adr() -> None:
    res = validate_decision_doc(VALID_ADR, doc_type="adr")
    assert res["valid"] is True
    assert res["normalized_status"] == "Proposed"
    assert res["missing_sections"] == []


def test_validate_decision_doc_missing_fields_and_rfc_sections() -> None:
    bad_rfc = "---\nid: X-1\nstatus: Superseded\ndate: 26-12-2026\n---\n## Summary\nShort."
    res = validate_decision_doc(bad_rfc, doc_type="rfc")
    assert res["valid"] is False
    assert "Motivation" in res["missing_sections"]
    assert "Design" in res["missing_sections"]
    assert any("superseded_by" in e for e in res["errors"])
    assert any("ISO format" in e for e in res["errors"])


def test_transition_decision_status_valid_and_invalid() -> None:
    rec = {"id": "ADR-001", "title": "Use PG", "status": "Proposed"}
    ok = transition_decision_status(rec, "Accepted", reason="Reviewed by arch board")
    assert ok["allowed"] is True
    assert ok["record"]["status"] == "Accepted"

    blocked = transition_decision_status(ok["record"], "Superseded")
    assert blocked["allowed"] is False
    assert "superseded_by" in blocked["error"]

    sup = transition_decision_status(ok["record"], "Superseded", superseded_by="ADR-002")
    assert sup["allowed"] is True
    assert sup["record"]["superseded_by"] == "ADR-002"

    terminal = transition_decision_status(sup["record"], "Accepted")
    assert terminal["allowed"] is False


def test_build_decision_index_and_link_audit() -> None:
    records = [
        {"id": "ADR-001", "title": "Legacy Cache", "status": "Accepted", "date": "2026-01-01", "tags": ["cache"]},
        {"id": "ADR-002", "title": "New Cache", "status": "Accepted", "date": "2026-06-01", "supersedes": ["ADR-001"], "depends_on": ["ADR-999"], "tags": ["cache"]},
    ]
    idx = build_decision_index(records, group_by="status")
    assert idx["record_count"] == 2
    assert idx["issue_count"] >= 2
    types = {i["type"] for i in idx["issues"]}
    assert "DANGLING_DEPENDS_ON" in types
    assert "STATUS_NOT_SUPERSEDED" in types
    assert "## Accepted (2)" in idx["markdown"]


def test_build_decision_index_group_by_tag() -> None:
    records = [{"id": "RFC-001", "title": "Auth", "status": "Draft", "date": "2026-05-01", "tags": ["security", "api"]}]
    idx = build_decision_index(records, group_by="tag")
    assert "## security" in idx["markdown"]
    assert "## api" in idx["markdown"]


def test_render_dependency_mermaid_and_cycle_detection() -> None:
    records = [
        {"id": "ADR-001", "title": "Base (v1)", "status": "Accepted", "depends_on": ["ADR-002"]},
        {"id": "ADR-002", "title": "Layer", "status": "Proposed", "depends_on": ["ADR-001"]},
    ]
    graph = render_dependency_mermaid(records, direction="TD")
    assert "flowchart TD" in graph["mermaid"]
    assert graph["has_cycles"] is True
    assert len(graph["cycles"]) >= 1
    assert 'ADR_001["ADR-001: Base (v1) (Accepted)"]:::accepted' in graph["mermaid"]


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("unknown", {})
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    out = handle_tool_call("validate_decision_doc", {"markdown": VALID_ADR, "doc_type": "adr"})
    assert out["valid"] is True
