"""Unit tests for webhook-dlq-triage."""

from __future__ import annotations

import json

import pytest

from src.webhook_dlq_triage import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_triage_report,
    classify_failure_kind,
    cluster_dlq_failures,
    handle_tool_call,
    main,
    rank_failing_endpoints,
)


def _sample_records() -> list[dict[str, object]]:
    return [
        {"event_id": "e1", "endpoint_url": "https://hooks.example.org/orders", "status_code": 503, "error_body": "timeout after 5000 ms"},
        {"event_id": "e2", "endpoint_url": "https://hooks.example.org/orders", "status_code": 503, "error_body": "timeout after 5120 ms"},
        {"event_id": "e3", "endpoint_url": "https://api.example.com/hook", "status_code": 422, "error_body": "schema mismatch field amount"},
        {"event_id": "e4", "endpoint_url": "https://api.example.com/hook", "status_code": 401, "error_body": "invalid signature"},
    ]


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-webhook-dlq-triage"
    assert [t["name"] for t in TOOL_SPEC] == [
        "classify_failure_kind",
        "cluster_dlq_failures",
        "rank_failing_endpoints",
        "build_triage_report",
    ]


def test_classify_failure_kind_all_buckets() -> None:
    assert classify_failure_kind(503, "upstream timeout")["failure_kind"] == "transient_retryable"
    assert classify_failure_kind(429, "too many")["failure_kind"] == "rate_limited"
    assert classify_failure_kind(401, "unauthorized")["failure_kind"] == "auth_failure"
    assert classify_failure_kind(422, "invalid schema")["failure_kind"] == "poison_payload"
    assert classify_failure_kind(404)["failure_kind"] == "endpoint_missing"


def test_cluster_dlq_failures_normalizes_numbers() -> None:
    res = cluster_dlq_failures(_sample_records())
    assert res["total_records"] == 4
    assert res["cluster_count"] == 3
    assert res["retryable_count"] == 2
    assert res["non_retryable_count"] == 2
    assert res["clusters"][0]["count"] == 2
    assert res["clusters"][0]["host"] == "hooks.example.org"


def test_rank_failing_endpoints() -> None:
    res = rank_failing_endpoints(_sample_records())
    assert res["endpoint_count"] == 2
    api = next(e for e in res["endpoints"] if e["host"] == "api.example.com")
    assert api["non_retryable_pct"] == 100.0


def test_build_triage_report_markdown() -> None:
    rep = build_triage_report(_sample_records(), title="DLQ Weekly Triage")
    assert "# DLQ Weekly Triage" in rep["markdown_report"]
    assert "hooks.example.org" in rep["markdown_report"]
    assert "poison_payload" in rep["markdown_report"]


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="list"):
        cluster_dlq_failures("bad")  # type: ignore[arg-type]


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    out = handle_tool_call("classify_failure_kind", {"status_code": 429})
    assert out["ok"] is True
    assert out["result"]["retryable"] is True

    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})

    rc = main(["--list-tools"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4


def test_empty_records_handled() -> None:
    res = cluster_dlq_failures([])
    assert res["cluster_count"] == 0
    assert res["total_records"] == 0
