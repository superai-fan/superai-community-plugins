"""Unit tests for superai-alert-silence-qa."""

from __future__ import annotations

import pytest

from src.alert_silence_qa import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_silence_rules,
    handle_tool_call,
    main,
    render_silence_audit_md,
    simulate_silence_blast_radius,
    suggest_silence_hygiene,
)


def _sample_silences():
    return [
        {
            "id": "s-broad",
            "matchers": [{"name": "env", "value": ".*", "is_regex": True}],
            "starts_at": "2026-10-01T00:00:00Z",
            "ends_at": "2026-10-20T00:00:00Z",
            "created_by": "",
            "comment": "",
        },
        {
            "id": "s-expired",
            "matchers": [{"name": "service", "value": "worker"}],
            "starts_at": "2026-09-01T00:00:00Z",
            "ends_at": "2026-09-02T00:00:00Z",
            "created_by": "ops",
            "comment": "Planned patch",
        },
        {
            "id": "s-good",
            "matchers": [{"name": "env", "value": "staging"}, {"name": "service", "value": "billing"}],
            "starts_at": "2026-10-01T10:00:00Z",
            "ends_at": "2026-10-01T16:00:00Z",
            "created_by": "alice",
            "comment": "DB upgrade CHG-42",
        },
    ]


def test_audit_silence_rules_flags_broad_expired_and_metadata():
    res = audit_silence_rules(_sample_silences(), as_of="2026-10-01T12:00:00Z", max_duration_hours=48)
    assert res["active_count"] == 2
    assert res["expired_count"] == 1
    assert res["risky_count"] == 1
    broad_codes = {i["code"] for i in res["findings"][0]["issues"]}
    assert "wildcard_regex_matcher" in broad_codes
    assert "excessive_duration" in broad_codes
    assert "missing_owner" in broad_codes
    assert "missing_comment" in broad_codes


def test_unbounded_and_empty_matcher_critical():
    res = audit_silence_rules(
        [{"id": "s-wild", "matchers": [], "created_by": "bob", "comment": "temp"}],
        as_of="2026-10-01T12:00:00Z",
    )
    codes = {i["code"] for i in res["findings"][0]["issues"]}
    assert "unbounded_duration" in codes
    assert "empty_matchers" in codes


def test_simulate_silence_blast_radius_catches_prod_critical():
    alerts = [
        {"id": "a1", "labels": {"env": "prod", "severity": "critical", "service": "auth"}},
        {"id": "a2", "labels": {"env": "staging", "severity": "warn", "service": "billing"}},
    ]
    res = simulate_silence_blast_radius(_sample_silences(), alerts, as_of="2026-10-01T12:00:00Z")
    assert res["suppressed_count"] == 2
    assert res["prod_critical_suppressed"] == ["a1"]


def test_suggest_silence_hygiene_and_duplicates():
    silences = [
        {"id": "s1", "matchers": [{"name": "svc", "value": "api"}], "starts_at": "2026-10-01T00:00:00Z", "ends_at": "2026-10-01T02:00:00Z", "created_by": "a", "comment": "ok"},
        {"id": "s2", "matchers": [{"name": "svc", "value": "api"}], "starts_at": "2026-10-01T00:00:00Z", "ends_at": "2026-10-01T02:00:00Z", "created_by": "b", "comment": "dup"},
    ]
    h = suggest_silence_hygiene(silences, as_of="2026-10-01T01:00:00Z")
    actions = [a["action"] for a in h["actions"]]
    assert "deduplicate" in actions


def test_render_silence_audit_md():
    doc = render_silence_audit_md(_sample_silences(), as_of="2026-10-01T12:00:00Z", title="Silence QA")
    assert "# Silence QA" in doc["markdown"]
    assert "narrow_scope" in doc["markdown"]
    assert "prune" in doc["markdown"]


def test_clean_silence_scores_100():
    good = [
        {
            "id": "s-clean",
            "matchers": [{"name": "env", "value": "dev"}],
            "starts_at": "2026-10-01T10:00:00Z",
            "ends_at": "2026-10-01T14:00:00Z",
            "created_by": "alice",
            "comment": "Scheduled test",
        }
    ]
    res = audit_silence_rules(good, as_of="2026-10-01T12:00:00Z")
    assert res["hygiene_score"] == 100
    assert res["risky_count"] == 0


def test_validation_errors():
    with pytest.raises(ValueError):
        audit_silence_rules(_sample_silences(), as_of="")
    with pytest.raises(ValueError):
        simulate_silence_blast_radius(_sample_silences(), [], as_of="2026-10-01T12:00:00Z")


def test_dispatch_and_cli(capsys):
    assert PLUGIN_ID == "superai-alert-silence-qa"
    assert len(TOOL_SPEC) == 4
    ok = handle_tool_call("audit_silence_rules", {"silences": _sample_silences(), "as_of": "2026-10-01T12:00:00Z"})
    assert ok["ok"] is True
    assert handle_tool_call("unknown", {})["ok"] is False
    assert main(["--list-tools"]) == 0
    assert PLUGIN_ID in capsys.readouterr().out
