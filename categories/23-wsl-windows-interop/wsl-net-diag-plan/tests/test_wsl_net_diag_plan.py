"""Unit tests for wsl-net-diag-plan."""

from __future__ import annotations

import json
import pytest

from src.wsl_net_diag_plan import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_proxy_config,
    audit_resolv_conf,
    handle_tool_call,
    main,
    recommend_mtu,
    render_network_templates,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-wsl-net-diag-plan"
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_resolv_conf",
        "audit_proxy_config",
        "recommend_mtu",
        "render_network_templates",
    }


def test_audit_resolv_conf_clean() -> None:
    cfg = "nameserver 192.0.2.53\nnameserver 198.51.100.53\nsearch example.test\noptions ndots:2\n"
    res = audit_resolv_conf(cfg, generate_resolv_conf=False)
    assert res["valid"] is True
    assert res["health_score"] == 100
    assert res["nameservers"] == ["192.0.2.53", "198.51.100.53"]


def test_audit_resolv_conf_catches_errors() -> None:
    cfg = (
        "nameserver 192.0.2.53\r\n"
        "nameserver 192.0.2.53\r\n"
        "nameserver not-an-ip\r\n"
        "options ndots:9\r\n"
    )
    res = audit_resolv_conf(cfg, generate_resolv_conf=True)
    assert res["valid"] is False
    codes = {f["code"] for f in res["findings"]}
    assert {
        "CRLF_LINE_ENDINGS",
        "AUTO_OVERWRITE_RISK",
        "DUPLICATE_NAMESERVER",
        "INVALID_NAMESERVER_IP",
        "HIGH_OR_INVALID_NDOTS",
    } <= codes


def test_audit_resolv_conf_empty() -> None:
    res = audit_resolv_conf("# empty\n")
    assert res["valid"] is False
    assert any(f["code"] == "NO_NAMESERVERS" for f in res["findings"])


def test_audit_proxy_config_mismatch_and_bypass() -> None:
    res = audit_proxy_config({
        "HTTP_PROXY": "http://localhost:8080",
        "http_proxy": "http://localhost:9090",
        "HTTPS_PROXY": "localhost:8080",
        "NO_PROXY": "internal.example.test",
    })
    assert res["valid"] is False
    codes = {f["code"] for f in res["findings"]}
    assert {"PROXY_CASE_MISMATCH", "MISSING_PROXY_SCHEME", "NO_PROXY_MISSING_LOCALHOST"} <= codes


def test_recommend_mtu_states() -> None:
    risk = recommend_mtu(link_type="vpn_tunnel", configured_mtu=1500)
    assert risk["recommended_mtu"] == 1420
    assert risk["fragmentation_risk"] is True
    assert risk["status"] == "fragmentation_risk"

    ok = recommend_mtu(link_type="vpn_tunnel", configured_mtu=1400)
    assert ok["fragmentation_risk"] is False
    assert ok["status"] == "optimal"

    low = recommend_mtu(link_type="ethernet", configured_mtu=1000)
    assert low["status"] == "below_ipv6_min"


def test_render_network_templates_valid() -> None:
    res = render_network_templates(
        nameservers=["192.0.2.53", "198.51.100.53", "203.0.113.10"],
        search_domains=["example.test"],
        generate_resolv_conf=False,
        hostname="devbox",
    )
    assert res["nameserver_count"] == 3
    assert "generateResolvConf = false" in res["wsl_conf"]
    assert "nameserver 192.0.2.53" in res["resolv_conf"]
    assert "search example.test" in res["resolv_conf"]


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("recommend_mtu", {"link_type": "pppoe", "configured_mtu": 1492})
    assert res["status"] == "optimal"
    with pytest.raises(ValueError):
        handle_tool_call("unknown", {})
    with pytest.raises(ValueError):
        render_network_templates(["bad-ip"])
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
