"""Unit tests for local-port-guard."""

from __future__ import annotations

import json
from pathlib import Path
import sys

PLUGIN_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN_ROOT / "src"))

import local_port_guard as mod  # noqa: E402


PROC_TCP_FIXTURE = """  sl  local_address rem_address   st tx_queue rx_queue tr tm->when retrnsmt   uid  timeout inode
   0: 00000000:18EB 00000000:0000 0A 00000000:00000000 00:00000000 00000000  1000        0 20001
   1: 0100007F:1F90 00000000:0000 0A 00000000:00000000 00:00000000 00000000  1000        0 20002
   2: 0100007F:1F90 0100007F:C350 01 00000000:00000000 00:00000000 00000000  1000        0 20003
"""


def test_parse_proc_net_fixture() -> None:
    rows = mod.parse_proc_net_text(PROC_TCP_FIXTURE, protocol="tcp")
    assert len(rows) == 3
    assert rows[0]["port"] == 6379
    assert rows[0]["address"] == "0.0.0.0"
    assert rows[0]["state"] == "LISTEN"
    assert rows[1]["port"] == 8080
    assert rows[1]["address"] == "loopback"
    assert rows[2]["state"] == "ESTABLISHED"


def test_analyze_detects_conflicts_and_exposures() -> None:
    entries = [
        {"port": 8080, "address": "0.0.0.0", "process": "svc-a", "state": "LISTEN"},
        {"port": 8080, "address": "loopback", "process": "svc-b", "state": "LISTEN"},
        {"port": 6379, "address": "0.0.0.0", "process": "redis", "state": "LISTEN"},
    ]
    res = mod.analyze_ports(entries=entries, desired_ports=[{"service": "gateway", "port": 8080}])
    assert res["listening_count"] == 3
    assert res["risk_level"] == "critical"
    assert len(res["conflicts"]) == 1
    assert res["conflicts"][0]["type"] == "wildcard_overlap"
    assert len(res["desired_conflicts"]) == 1
    assert any(e["service"] == "redis" for e in res["wildcard_exposures"])


def test_analyze_proc_net_fixture_via_handle_tool() -> None:
    resp = mod.handle_tool("analyze_port_snapshot", {"proc_net_text": PROC_TCP_FIXTURE})
    assert resp["ok"] is True
    data = resp["result"]
    assert data["total_records"] == 3
    assert data["listening_count"] == 2
    assert data["risk_level"] == "critical"


def test_plan_port_remediation_allocates_free_ports() -> None:
    entries = [
        {"port": 18000, "address": "loopback", "process": "existing"},
        {"port": 5432, "address": "0.0.0.0", "process": "postgres"},
        {"port": 5432, "address": "loopback", "process": "postgres-local"},
    ]
    resp = mod.handle_tool(
        "plan_port_remediation",
        {
            "entries": entries,
            "desired_ports": [{"service": "analytics-db", "port": 5432}],
            "preferred_range": [18000, 18010],
        },
    )
    assert resp["ok"] is True
    actions = resp["result"]["actions"]
    suggested = {a["suggested_port"] for a in actions if "suggested_port" in a}
    assert 18000 not in suggested
    assert suggested == {18001, 18002}
    assert any(a["kind"] == "restrict_bind_scope" for a in actions)


def test_lookup_service_ports() -> None:
    resp = mod.handle_tool("lookup_service_ports", {"ports": [22, 5432, 11434, 45678]})
    assert resp["ok"] is True
    mappings = {m["port"]: m for m in resp["result"]["mappings"]}
    assert mappings[22]["port_range"] == "system"
    assert mappings[5432]["service"] == "postgresql"
    assert mappings[11434]["category"] == "ai-runtime"
    assert mappings[45678]["known"] is False


def test_error_handling_and_invalid_inputs() -> None:
    assert mod.handle_tool("unknown_tool", {})["ok"] is False
    assert mod.handle_tool("plan_port_remediation", {})["ok"] is False
    assert mod.handle_tool("lookup_service_ports", {"ports": [70000]})["ok"] is False
    assert mod.handle_tool("analyze_port_snapshot", {"entries": [{"port": "bad"}]})["ok"] is False


def test_cli_main(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == "superai-local-port-guard"
    assert len(listed["tools"]) == 3

    assert mod.main(["--tool", "lookup_service_ports", "--args", '{"ports":[6379]}']) == 0
    invoked = json.loads(capsys.readouterr().out)
    assert invoked["ok"] is True
    assert invoked["result"]["mappings"][0]["service"] == "redis"

    assert mod.main(["--tool", "lookup_service_ports", "--args", "{bad-json"]) == 1
    capsys.readouterr()


def test_manifest_schema_contract() -> None:
    manifest = json.loads((PLUGIN_ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert manifest["id"] == mod.PLUGIN_ID
    assert manifest["slug"] == "local-port-guard"
    assert manifest["category"] == "开发与运行时"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["license"] == "MIT"
    assert manifest["zero_trust_verified"] is True
