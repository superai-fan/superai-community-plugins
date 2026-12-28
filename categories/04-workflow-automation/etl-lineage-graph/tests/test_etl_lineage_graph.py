"""Tests for etl-lineage-graph plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import etl_lineage_graph as mod


def _sample_edges() -> list[dict]:
    return [
        {"source": "raw_orders.price", "target": "stg_orders.price", "transform": "cast"},
        {"source": "raw_orders.qty", "target": "stg_orders.qty", "transform": "cast"},
        {"source": "stg_orders.price", "target": "mart_rev.gross", "transform": "mul"},
        {"source": "stg_orders.qty", "target": "mart_rev.gross", "transform": "mul"},
        {"source": "mart_rev.gross", "target": "dash_exec.revenue", "transform": "sum"},
        {"source": "stg_orders.price", "target": "unused_tmp.p_copy", "transform": "copy"},
    ]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert len({t.lower() for t in manifest["intent_tags"]}) == len(manifest["intent_tags"])
    assert manifest["id"] == mod.PLUGIN_ID == "superai-etl-lineage-graph"
    assert manifest["category"] == "工作流与自动化"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_build_lineage_graph() -> None:
    g = mod.build_lineage_graph(_sample_edges())
    assert g["table_count"] == 5
    assert g["has_cycles"] is False
    assert "raw_orders.price" in g["source_roots"]
    assert "dash_exec.revenue" in g["terminal_sinks"]


def test_trace_upstream() -> None:
    up = mod.trace_upstream(_sample_edges(), "dash_exec.revenue")
    assert set(up["origin_columns"]) == {"raw_orders.price", "raw_orders.qty"}
    assert up["upstream_count"] == 5


def test_trace_downstream() -> None:
    down = mod.trace_downstream(_sample_edges(), "raw_orders.price")
    assert "dash_exec.revenue" in down["terminal_sinks"]
    assert "mart_rev" in down["impacted_tables"]


def test_detect_orphans_and_cycles() -> None:
    orp = mod.detect_orphans_and_cycles(_sample_edges(), declared_consumers=["dash_exec.revenue"])
    assert orp["has_cycles"] is False
    assert "unused_tmp.p_copy" in orp["orphan_columns"]

    cyc = mod.detect_orphans_and_cycles([
        {"source": "t1.a", "target": "t2.b"},
        {"source": "t2.b", "target": "t1.a"},
    ])
    assert cyc["has_cycles"] is True


def test_emit_blast_radius_report() -> None:
    rep = mod.emit_blast_radius_report(_sample_edges(), ["raw_orders.price"])
    assert rep["severity"] == "high"
    assert "# Lineage Blast-Radius Report" in rep["markdown"]


def test_unknown_node_rejected() -> None:
    assert mod.handle_tool("trace_upstream", {"edges": _sample_edges(), "node": "ghost.col"})["ok"] is False


def test_cli_and_error_handling(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    payload = json.dumps({"edges": _sample_edges(), "node": "raw_orders.qty"})
    assert mod.main(["--tool", "trace_downstream", "--args", payload]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["plugin_id"] == mod.PLUGIN_ID

    assert mod.main(["--tool", "trace_downstream", "--args", "{bad"]) == 2
