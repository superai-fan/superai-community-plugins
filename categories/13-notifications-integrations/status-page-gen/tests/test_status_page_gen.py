"""Unit tests for status-page-gen."""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET

import pytest

from src.status_page_gen import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_status_summary_json,
    compute_sla_uptime,
    handle_tool_call,
    main,
    render_status_feeds,
    render_status_html,
)


def _sample_components() -> list[dict[str, object]]:
    return [
        {"name": "API Gateway", "group": "Core", "status": "operational", "downtime_30d_minutes": 10, "downtime_90d_minutes": 20},
        {"name": "Billing Sync", "group": "Platform", "status": "degraded", "downtime_30d_minutes": 60, "downtime_90d_minutes": 120},
    ]


def _sample_incidents() -> list[dict[str, object]]:
    return [
        {
            "id": "INC-101",
            "title": "Elevated webhook latency",
            "status": "monitoring",
            "severity": "minor",
            "timestamp": "2026-06-22T11:30:00Z",
            "summary": "Fix deployed; monitoring queue depth.",
            "components": ["Billing Sync"],
        },
        {
            "id": "INC-099",
            "title": "API edge timeout",
            "status": "resolved",
            "severity": "major",
            "timestamp": "2026-06-18T08:00:00Z",
            "summary": "Traffic shifted to healthy pool.",
            "components": ["API Gateway"],
        },
    ]


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-status-page-gen"
    assert [t["name"] for t in TOOL_SPEC] == [
        "compute_sla_uptime",
        "build_status_summary_json",
        "render_status_html",
        "render_status_feeds",
    ]


def test_compute_sla_uptime_and_nines_tiers() -> None:
    res = compute_sla_uptime(_sample_components(), target_sla_pct=99.9)
    assert res["allowed_downtime_30d_minutes"] == 43.2
    assert res["all_meeting_target_30d"] is False
    api = res["components"][0]
    assert api["sla_30d_met"] is True
    assert api["nines_30d"] == "three_nines_five"
    billing = res["components"][1]
    assert billing["sla_30d_met"] is False
    assert billing["budget_30d_remaining_minutes"] == -16.8


def test_compute_sla_validation() -> None:
    with pytest.raises(ValueError, match="target_sla_pct"):
        compute_sla_uptime(_sample_components(), target_sla_pct=0)
    with pytest.raises(ValueError, match="negative"):
        compute_sla_uptime([{"name": "API", "downtime_30d_minutes": -5}])


def test_build_status_summary_json_overall_state() -> None:
    summary = build_status_summary_json(
        service_title="Acme Cloud",
        components=_sample_components(),
        incidents=_sample_incidents(),
    )
    assert summary["overall_status"] == "degraded"
    assert summary["active_incident_count"] == 1
    assert summary["feeds"]["rss_url"] == "https://status.example.test/feed.rss"
    assert summary["incidents"][0]["id"] == "INC-101"


def test_render_status_html_zero_cdn_and_escaped() -> None:
    out = render_status_html(
        service_title="Acme <Status>",
        components=_sample_components(),
        incidents=_sample_incidents(),
    )
    doc = out["html"]
    assert out["zero_cdn"] is True
    assert "Acme &lt;Status&gt;" in doc
    assert "cdn." not in doc
    assert "<script" not in doc
    assert "API Gateway" in doc
    assert "Elevated webhook latency" in doc


def test_render_status_feeds_valid_rss_and_atom() -> None:
    feeds = render_status_feeds(
        service_title="Acme Cloud",
        base_url="https://status.example.test",
        incidents=_sample_incidents(),
    )
    assert feeds["item_count"] == 2
    rss_root = ET.fromstring(feeds["rss_xml"])
    assert rss_root.tag == "rss"
    items = rss_root.findall("./channel/item")
    assert len(items) == 2
    assert items[0].findtext("link") == "https://status.example.test/incidents/inc-101"

    atom_root = ET.fromstring(feeds["atom_xml"])
    assert atom_root.tag.endswith("feed")
    entries = atom_root.findall("{http://www.w3.org/2005/Atom}entry")
    assert len(entries) == 2


def test_base_url_scheme_validation() -> None:
    with pytest.raises(ValueError, match="scheme"):
        build_status_summary_json(base_url="ftp://status.example.test")


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    out = handle_tool_call("compute_sla_uptime", {"components": _sample_components()})
    assert out["ok"] is True
    assert len(out["result"]["components"]) == 2

    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("unknown", {})

    rc = main(["--list-tools"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
