"""Tests for graph-db-skill."""

from __future__ import annotations

import json
import pathlib

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main

ROOT = pathlib.Path(__file__).resolve().parents[1]


def test_manifest_and_skill_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == PLUGIN_ID == "superai-graph-db-skill"
    assert manifest["execution_mode"] == "skill_md"
    assert manifest["compat"] == ["superai", "mcp", "dsh", "skill_md"]
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len(tags) == len({t.strip().lower() for t in tags})
    skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    assert skill.startswith("---") and "name: graph-db-skill" in skill
    assert len(TOOL_SPEC) == 5


def test_audit_supernode_risk() -> None:
    good = handle_tool("audit_supernode_risk", {"node_labels": [{"label": "Account", "max_degree": 200, "avg_degree": 12}]})
    assert good["ok"] is True and good["result"]["status"] == "READY"

    bad = handle_tool("audit_supernode_risk", {"node_labels": [{"label": "Merchant", "max_degree": 50000, "avg_degree": 20, "bucketed": False}]})
    assert bad["ok"] is True and bad["result"]["status"] == "BLOCKED"
    assert bad["result"]["labels"][0]["risk"] == "high"


def test_audit_traversal_queries() -> None:
    good = handle_tool("audit_traversal_queries", {
        "queries": [{"name": "neighbors", "max_hops": 3, "has_limit": True, "timeout_ms": 1000, "parameterized": True, "uses_index_entry": True}]
    })
    assert good["ok"] is True and good["result"]["status"] == "READY"

    bad = handle_tool("audit_traversal_queries", {
        "queries": [{"name": "unbounded", "max_hops": 0, "has_limit": False, "timeout_ms": 0, "parameterized": False}]
    })
    assert bad["ok"] is True and bad["result"]["status"] == "BLOCKED"
    assert len(bad["result"]["blockers"]) == 3


def test_audit_graph_schema_indexes() -> None:
    good = handle_tool("audit_graph_schema_indexes", {"unique_constraints_defined": True, "consistent_edge_verbs": True, "stores_large_blobs_in_props": False, "models_nary_events_as_nodes": True})
    assert good["ok"] is True and good["result"]["status"] == "READY"

    bad = handle_tool("audit_graph_schema_indexes", {"unique_constraints_defined": False, "stores_large_blobs_in_props": True})
    assert bad["ok"] is True and bad["result"]["status"] == "BLOCKED"


def test_audit_graph_backup_ops() -> None:
    good = handle_tool("audit_graph_backup_ops", {"encrypted_backups": True, "consistent_snapshot": True, "days_since_last_restore_drill": 30, "read_replicas_configured": True})
    assert good["ok"] is True and good["result"]["status"] == "READY"

    bad = handle_tool("audit_graph_backup_ops", {"encrypted_backups": False, "consistent_snapshot": False})
    assert bad["ok"] is True and bad["result"]["status"] == "BLOCKED"


def test_render_graph_db_review() -> None:
    rep = handle_tool("render_graph_db_review", {
        "graph_name": "fraud-graph",
        "node_labels": [{"label": "Card", "max_degree": 50, "avg_degree": 5}],
        "queries": [{"name": "q1", "max_hops": 2, "has_limit": True, "timeout_ms": 800, "parameterized": True, "uses_index_entry": True}],
        "schema": {"unique_constraints_defined": True, "consistent_edge_verbs": True, "stores_large_blobs_in_props": False, "models_nary_events_as_nodes": True},
        "backup": {"encrypted_backups": True, "consistent_snapshot": True, "days_since_last_restore_drill": 20, "read_replicas_configured": True},
    })
    assert rep["ok"] is True and rep["result"]["gate_status"] == "READY"
    assert "Overall Gate: READY" in rep["result"]["markdown"]


def test_error_handling() -> None:
    assert handle_tool("missing", {})["ok"] is False
    assert handle_tool("audit_supernode_risk", {"node_labels": []})["ok"] is False


def test_cli_entrypoints(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    args = json.dumps({"node_labels": [{"label": "Tag", "max_degree": 100, "avg_degree": 10}]})
    assert main(["--tool", "audit_supernode_risk", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True and out["result"]["status"] == "READY"
    assert main(["--tool", "audit_supernode_risk", "--args", "{bad"]) == 2
