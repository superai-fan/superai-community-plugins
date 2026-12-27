"""Unit tests for api-rate-doc-gen plugin."""

from __future__ import annotations

import json

import pytest

from src.api_rate_doc_gen import (
    PLUGIN_ID,
    TOOL_SPEC,
    handle_tool_call,
    main,
    render_rate_docs_html,
    render_rate_docs_markdown,
    simulate_retry_schedule,
    validate_rate_policy,
)

POLICY = {
    "title": "Acme API <v2>",
    "tiers": [
        {"name": "Free", "rpm": 60, "tpm": 20000, "burst": 10, "concurrency": 2},
        {"name": "Pro", "rpm": 600, "tpm": 200000, "burst": 50, "concurrency": 10},
        {"name": "Enterprise", "rpm": 3000, "tpm": 1000000, "burst": 200, "concurrency": 50},
    ],
    "endpoints": [
        {"path": "/v2/batch", "method": "POST", "cost_multiplier": 5, "notes": "Batch job submission"},
    ],
}


def test_plugin_id_and_spec() -> None:
    assert PLUGIN_ID == "superai-api-rate-doc-gen"
    assert {t["name"] for t in TOOL_SPEC} == {
        "validate_rate_policy",
        "render_rate_docs_markdown",
        "render_rate_docs_html",
        "simulate_retry_schedule",
    }


def test_validate_rate_policy_clean() -> None:
    res = validate_rate_policy(POLICY)
    assert res["valid"] is True
    assert res["tier_count"] == 3
    assert res["error_count"] == 0


def test_validate_rate_policy_flags_issues() -> None:
    bad = {
        "tiers": [
            {"name": "Pro", "rpm": 600, "tpm": 1000, "burst": 1, "concurrency": 5},
            {"name": "pro", "rpm": 100, "tpm": 500, "burst": 10, "concurrency": 2},
        ],
        "headers": [{"name": "X-Custom"}],
    }
    res = validate_rate_policy(bad)
    assert res["valid"] is False
    codes = {i["code"] for i in res["issues"]}
    assert {"duplicate_tier", "burst_lt_concurrency", "non_monotonic_rpm", "missing_retry_after"}.issubset(codes)


def test_render_rate_docs_markdown_bilingual() -> None:
    out = render_rate_docs_markdown(POLICY, lang="bilingual")
    assert "Tier / 档位" in out["markdown"]
    assert "`/v2/batch`" in out["markdown"]
    assert "https://api.example.com/v1/resource" in out["markdown"]


def test_render_rate_docs_html_escaped_zero_cdn() -> None:
    out = render_rate_docs_html(POLICY)
    assert "Acme API &lt;v2&gt;" in out["html"]
    assert "<script" not in out["html"].lower()
    assert "https://" not in out["html"]


def test_simulate_retry_schedule() -> None:
    sched = simulate_retry_schedule(max_retries=3, base_seconds=1.0, max_seconds=10.0, retry_after_sec=3.0)
    assert sched["attempts"][0]["wait_seconds"] == 3.0
    assert sched["attempts"][1]["wait_seconds"] == 2.0
    assert sched["attempts"][2]["wait_seconds"] == 4.0
    assert sched["total_wait_seconds"] == 9.0


def test_invalid_inputs_raise() -> None:
    with pytest.raises(ValueError, match="non-empty list"):
        validate_rate_policy({"tiers": []})
    with pytest.raises(ValueError, match="Unsupported lang"):
        render_rate_docs_markdown(POLICY, lang="fr")


def test_dispatch_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("simulate_retry_schedule", {"max_retries": 2})
    assert res["max_retries"] == 2
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)) == 4
