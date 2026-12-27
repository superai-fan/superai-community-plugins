"""Unit tests for dev-port-catalog."""

from __future__ import annotations

import json
import pytest

from src.dev_port_catalog import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_catalog,
    export_catalog,
    handle_tool_call,
    lookup_service,
    main,
    reserve_service_ports,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-dev-port-catalog"
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_catalog",
        "reserve_service_ports",
        "lookup_service",
        "export_catalog",
    }


def test_audit_catalog_clean() -> None:
    res = audit_catalog([
        {"name": "web", "project": "app", "distro": "host", "port": 3000},
        {"name": "api", "project": "app", "distro": "ubuntu", "port": 3100},
    ])
    assert res["valid"] is True
    assert res["health_score"] == 100


def test_audit_catalog_detects_collisions_and_warnings() -> None:
    res = audit_catalog([
        {"name": "api", "project": "shop", "distro": "ubuntu", "port": 80},
        {"name": "api", "project": "shop", "distro": "ubuntu", "port": 80},
        {"name": "other", "project": "blog", "distro": "host", "port": 50000},
        {"name": "bad", "project": "blog", "protocol": "icmp", "port": 70000},
    ])
    assert res["valid"] is False
    codes = {f["code"] for f in res["findings"]}
    assert "PORT_COLLISION" in codes
    assert "DUPLICATE_SERVICE_NAME" in codes
    assert "PRIVILEGED_DEV_PORT" in codes
    assert "EPHEMERAL_DEV_PORT" in codes
    assert "INVALID_PROTOCOL" in codes
    assert "INVALID_PORT" in codes


def test_reserve_service_ports_relocates_and_exhausts() -> None:
    existing = [{"name": "web", "project": "shop", "port": 3100}]
    res = reserve_service_ports(
        additions=[
            {"name": "api", "project": "shop", "preferred_port": 3100},
            {"name": "admin", "project": "shop", "preferred_port": 3102},
            {"name": "extra", "project": "shop"},
        ],
        services=existing,
        range_start=3100,
        range_end=3102,
    )
    assert res["reserved_count"] == 2
    assert res["failed_count"] == 1
    assert res["reserved"][0]["allocated_port"] == 3101
    assert res["reserved"][0]["relocated"] is True
    assert res["reserved"][1]["allocated_port"] == 3102
    assert res["failures"][0]["reason"] == "range_exhausted"


def test_lookup_service_filters_correctly() -> None:
    svcs = [
        {"name": "api", "project": "shop", "distro": "ubuntu", "port": 3100, "tags": ["backend"]},
        {"name": "web", "project": "shop", "distro": "host", "port": 3000, "tags": ["frontend"]},
        {"name": "docs", "project": "blog", "distro": "ubuntu", "port": 4000, "tags": ["static"]},
    ]
    by_q = lookup_service(svcs, query="backend")
    assert by_q["match_count"] == 1
    assert by_q["matches"][0]["name"] == "api"

    by_d = lookup_service(svcs, distro="ubuntu")
    assert by_d["match_count"] == 2

    by_p = lookup_service(svcs, port=3000)
    assert by_p["matches"][0]["endpoint"] == "http://localhost:3000"


def test_export_catalog_markdown_json_kv() -> None:
    svcs = [
        {"name": "api", "project": "shop", "distro": "ubuntu", "port": 3100, "scheme": "http"},
        {"name": "web", "project": "shop", "distro": "host", "port": 3000, "scheme": "https"},
    ]
    md = export_catalog(svcs, output_format="markdown")
    assert "| Port | Proto | Project | Service | Distro | Endpoint |" in md["rendered"]
    assert md["rendered"].index("3000") < md["rendered"].index("3100")

    js = export_catalog(svcs, output_format="json")
    parsed = json.loads(js["rendered"])
    assert parsed["host"] == "localhost"
    assert len(parsed["services"]) == 2

    kv = export_catalog(svcs, output_format="kv")
    assert "shop.web=https://localhost:3000" in kv["rendered"]


def test_export_catalog_invalid_format() -> None:
    with pytest.raises(ValueError):
        export_catalog([], output_format="yaml")


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("lookup_service", {"services": [{"name": "a", "port": 3000}], "port": 3000})
    assert res["match_count"] == 1
    with pytest.raises(ValueError):
        handle_tool_call("unknown", {})
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
