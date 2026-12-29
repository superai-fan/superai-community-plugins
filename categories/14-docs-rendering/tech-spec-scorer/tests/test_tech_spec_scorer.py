"""Unit tests for tech-spec-scorer plugin."""

from __future__ import annotations

import json

import pytest

from src.tech_spec_scorer import (
    PLUGIN_ID,
    TOOL_SPEC,
    compare_spec_revisions,
    generate_spec_template,
    handle_tool_call,
    main,
    render_scorecard_markdown,
    score_tech_spec,
)

COMPLETE_SPEC = """# Async Job Queue Design
## Context & Problem
Synchronous request handling causes tail latency spikes under heavy report generation traffic across multi-tenant clusters during peak morning hours.

## Goals & Success Metrics
Reduce p99 request latency below 250ms, process 1000 jobs per minute reliably, and expose real-time queue depth visibility for operators.

## Non-Goals
We will not replace the existing relational database, redesign billing tiers, or build custom mobile notification screens in this milestone.

## Architecture
Workers pull idempotent tasks from partitioned queues backed by durable leases and dead-letter storage for failed job inspection.
```mermaid
flowchart LR
  API --> Queue --> Worker
```

## Alternatives Considered
Option A used cron polling every minute, which introduced unacceptable delay. Option B adopted durable task queues with faster throughput.

## Security & Privacy
Every queued payload carries tenant scoping, encrypted sensitive columns, strict input schema validation, and least-privilege worker credentials with audit logging.

## Rollout & Rollback
Deploy behind a feature flag at 5%, 25%, and 100% traffic ramps. If errors exceed 1%, disable flag and drain workers.

## Observability & Testing
Track queue depth, retry counts, and worker crash loops with automated alerts plus integration tests simulating partial downstream outages.
"""

DRAFT_SPEC = """# Quick Idea
## Context
Slow jobs.
## Design
TBD
"""


def test_plugin_id_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-tech-spec-scorer"
    assert {t["name"] for t in TOOL_SPEC} == {
        "score_tech_spec",
        "compare_spec_revisions",
        "generate_spec_template",
        "render_scorecard_markdown",
    }


def test_score_tech_spec_complete() -> None:
    res = score_tech_spec(COMPLETE_SPEC, profile="standard")
    assert res["score"] >= 90
    assert res["grade"] == "A"
    assert res["verdict"] == "ready"
    assert res["has_diagram"] is True


def test_score_tech_spec_incomplete_draft() -> None:
    res = score_tech_spec(DRAFT_SPEC, profile="standard")
    assert res["verdict"] == "incomplete"
    assert res["missing_count"] >= 5
    assert res["has_diagram"] is False


def test_compare_spec_revisions_shows_delta() -> None:
    diff = compare_spec_revisions(DRAFT_SPEC, COMPLETE_SPEC)
    assert diff["delta"] > 50
    assert len(diff["improved"]) >= 6
    assert diff["regressed"] == []


def test_generate_spec_template_profiles() -> None:
    light = generate_spec_template(title="Mini RFC", profile="lightweight")
    assert light["section_count"] == 5
    assert "# Mini RFC" in light["markdown"]
    assert "Security" not in light["markdown"]

    std = generate_spec_template(title="Full RFC", profile="standard")
    assert std["section_count"] == 8
    assert "Observability" in std["markdown"]


def test_render_scorecard_markdown() -> None:
    out = render_scorecard_markdown(DRAFT_SPEC, title="Draft Review")
    assert "# Draft Review" in out["markdown"]
    assert "## Action Items" in out["markdown"]


def test_invalid_profile_raises() -> None:
    with pytest.raises(ValueError, match="Unsupported profile"):
        score_tech_spec(DRAFT_SPEC, profile="unknown")


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    out = handle_tool_call("score_tech_spec", {"markdown": COMPLETE_SPEC})
    assert out["grade"] == "A"
