"""Tests for superai-sql-view-lineage."""

from __future__ import annotations

import json
from pathlib import Path

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main

PLUGIN_DIR = Path(__file__).resolve().parents[1]
EXPECTED_MANIFEST_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}

_LINEAGE_SQL = """
-- View chain across raw tables
CREATE VIEW v_clean_orders AS
    SELECT id, user_id, amount FROM raw_orders WHERE status = 'ok';
CREATE VIEW v_user_totals AS
    SELECT o.user_id, SUM(o.amount) AS total
    FROM v_clean_orders o JOIN users u ON o.user_id = u.id
    GROUP BY o.user_id;
CREATE MATERIALIZED VIEW mv_vip_daily AS
    SELECT * FROM v_user_totals WHERE total > 1000;
"""


def test_manifest_contract() -> None:
    data = json.loads((PLUGIN_DIR / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(data.keys()) == EXPECTED_MANIFEST_KEYS
    assert data["id"] == PLUGIN_ID == "superai-sql-view-lineage"
    assert data["slug"] == "sql-view-lineage"
    assert data["category"] == "开发与运行时"
    assert data["execution_mode"] == "cloud_mcp"
    assert data["zero_trust_verified"] is True
    tags = data["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len(tags) == len({t.lower() for t in tags})
    assert all(len(t) <= 40 for t in tags)
    assert 12 <= len(data["summary_en"]) <= 280
    assert 8 <= len(data["summary_zh"]) <= 200
    assert len(TOOL_SPEC) == 5


def test_build_view_lineage_depths_and_hotspots() -> None:
    res = handle_tool("build_view_lineage", {"sql": _LINEAGE_SQL, "max_depth_warn": 3})
    assert res["ok"] is True
    assert res["plugin_id"] == PLUGIN_ID
    assert res["result"]["view_count"] == 3
    assert res["result"]["materialized_count"] == 1
    assert res["result"]["base_tables"] == ["raw_orders", "users"]
    assert res["result"]["max_depth"] == 3
    assert any(h["kind"] == "deep_view_chain" and h["object"] == "mv_vip_daily" for h in res["result"]["hotspots"])


def test_compute_refresh_order_and_sql() -> None:
    res = handle_tool("compute_refresh_order", {"sql": _LINEAGE_SQL})
    assert res["ok"] is True
    assert res["result"]["has_cycle"] is False
    assert res["result"]["refresh_order"] == ["v_clean_orders", "v_user_totals", "mv_vip_daily"]
    assert "REFRESH MATERIALIZED VIEW mv_vip_daily;" in res["result"]["refresh_sql"]


def test_detect_view_cycles() -> None:
    cyclic = (
        "CREATE VIEW v_alpha AS SELECT * FROM v_beta; "
        "CREATE VIEW v_beta AS SELECT * FROM v_gamma; "
        "CREATE VIEW v_gamma AS SELECT * FROM v_alpha;"
    )
    res = handle_tool("detect_view_cycles", {"sql": cyclic})
    assert res["ok"] is True
    assert res["result"]["cycle_count"] == 1
    ord_res = handle_tool("compute_refresh_order", {"sql": cyclic})
    assert ord_res["result"]["has_cycle"] is True


def test_trace_downstream_impact() -> None:
    res = handle_tool("trace_downstream_impact", {"sql": _LINEAGE_SQL, "target": "raw_orders"})
    assert res["ok"] is True
    assert res["result"]["impacted_count"] == 3
    assert res["result"]["impacted_materialized"] == ["mv_vip_daily"]


def test_cte_names_not_treated_as_base_tables() -> None:
    sql = (
        "CREATE VIEW v_cte AS "
        "WITH filtered AS (SELECT * FROM events) "
        "SELECT * FROM filtered;"
    )
    res = handle_tool("build_view_lineage", {"sql": sql})
    assert res["ok"] is True
    assert res["result"]["base_tables"] == ["events"]


def test_render_lineage_mermaid() -> None:
    res = handle_tool("render_lineage_mermaid", {"sql": _LINEAGE_SQL})
    assert res["ok"] is True
    md = res["result"]["mermaid"]
    assert md.startswith("flowchart LR")
    assert "mv_vip_daily (MV)" in md
    assert "raw_orders --> v_clean_orders" in md


def test_error_handling() -> None:
    assert handle_tool("bad_tool", {})["ok"] is False
    assert handle_tool("build_view_lineage", {"sql": 123})["ok"] is False
    assert handle_tool("trace_downstream_impact", {"sql": _LINEAGE_SQL, "target": "   "})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert len(listed["tools"]) == 5
    payload = json.dumps({"sql": _LINEAGE_SQL})
    assert main(["--tool", "compute_refresh_order", "--args", payload]) == 0
    invoked = json.loads(capsys.readouterr().out)
    assert invoked["ok"] is True
    assert invoked["result"]["refresh_order"][-1] == "mv_vip_daily"
    assert main(["--tool", "build_view_lineage", "--args", "{bad"]) == 1
