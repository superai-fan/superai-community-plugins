"""Tests for superai-dep-isolation-check."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import dep_isolation_check as mod  # noqa: E402


def test_manifest_schema() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert manifest["id"] == mod.PLUGIN_ID == "superai-dep-isolation-check"
    assert manifest["category"] == "插件市场与管理"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["license"] == "MIT"
    assert len(manifest) == 14


def test_evaluate_spec_operators() -> None:
    assert mod.evaluate_spec("1.4.2", ">=1.2.0,<2.0.0")["satisfied"] is True
    assert mod.evaluate_spec("2.0.0", ">=1.2.0,<2.0.0")["satisfied"] is False
    assert mod.evaluate_spec("1.5.0", "^1.2.3")["satisfied"] is True
    assert mod.evaluate_spec("2.0.0", "^1.2.3")["satisfied"] is False
    assert mod.evaluate_spec("0.2.5", "^0.2.1")["satisfied"] is True
    assert mod.evaluate_spec("0.3.0", "^0.2.1")["satisfied"] is False
    assert mod.evaluate_spec("1.2.9", "~=1.2.3")["satisfied"] is True
    assert mod.evaluate_spec("1.3.0", "~=1.2.3")["satisfied"] is False
    assert mod.evaluate_spec("1.0.0rc1", "<1.0.0")["satisfied"] is True
    assert mod.evaluate_spec("1.0.0", "!=1.0.0")["satisfied"] is False


def test_resolve_clean_graph_and_load_order() -> None:
    plugins = [
        {"id": "app", "version": "1.0.0", "dependencies": {"mid": "^1.0.0"}},
        {"id": "mid", "version": "1.2.0", "dependencies": {"core": ">=2.0,<3.0"}},
        {"id": "core", "version": "2.4.1"},
    ]
    res = mod.resolve_constraints(plugins)
    assert res["ok"] is True
    assert res["load_order"] == ["core", "mid", "app"]


def test_resolve_conflicts_missing_and_cycles() -> None:
    plugins = [
        {"id": "a", "version": "1.0.0", "dependencies": {"b": ">=2.0.0", "ghost": "*"}, "conflicts": ["b"]},
        {"id": "b", "version": "1.5.0", "dependencies": {"a": "^1.0.0"}},
    ]
    res = mod.resolve_constraints(plugins)
    assert res["ok"] is False
    assert len(res["missing"]) == 1
    assert res["missing"][0]["requires"] == "ghost"
    assert len(res["version_conflicts"]) == 1
    assert len(res["explicit_conflicts"]) == 1
    assert res["cycles"] == [["a", "b", "a"]]
    assert res["load_order"] == []


def test_check_isolation_healthy_and_collisions() -> None:
    healthy = [
        {"id": "p1", "namespace": "ns1", "ports": [8081], "storage_roots": ["data/p1"], "permissions": ["fs_read"]},
        {"id": "p2", "namespace": "ns2", "ports": [8082], "storage_roots": ["data/p2"], "permissions": ["fs_read"]},
    ]
    h_res = mod.check_isolation(healthy)
    assert h_res["status"] == "healthy"
    assert h_res["health_score"] == 100

    bad = [
        {"id": "p1", "namespace": "shared", "ports": [9000], "storage_roots": ["data"], "shared_globals": ["cache"], "permissions": ["*"]},
        {"id": "p2", "namespace": "shared", "ports": [9000], "storage_roots": ["data/sub"], "shared_globals": ["cache"], "permissions": ["fs_write", "net_egress"], "execution_mode": "local_bridge"},
    ]
    b_res = mod.check_isolation(bad)
    assert b_res["status"] == "attention"
    codes = {f["code"] for f in b_res["findings"]}
    assert {"namespace_collision", "port_collision", "storage_root_overlap", "shared_global_state", "wildcard_or_admin_perm", "broad_permission_combo"}.issubset(codes)


def test_handle_tool_and_errors() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("evaluate_spec", {"version": "not-a-ver", "constraint": "*"})["ok"] is False
    ok = mod.handle_tool("evaluate_spec", {"version": "1.2.3", "constraint": "^1.0.0"})
    assert ok == {"ok": True, "result": {"version": "1.2.3", "constraint": "^1.0.0", "satisfied": True, "clauses": [{"clause": "^1.0.0", "ok": True}]}}


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == "superai-dep-isolation-check"
    assert len(listed["tools"]) == 3

    rc = mod.main(["--tool", "evaluate_spec", "--args", json.dumps({"version": "2.1.0", "constraint": ">=2.0"})])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["result"]["satisfied"] is True
