"""Tests for bulk-import-plan plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import bulk_import_plan as mod


def _sample_tables() -> list[dict]:
    return [
        {"name": "users", "rows": 10000, "avg_row_bytes": 512},
        {"name": "products", "rows": 2000, "avg_row_bytes": 1024},
        {"name": "orders", "rows": 50000, "avg_row_bytes": 256, "depends_on": ["users"]},
        {"name": "order_items", "rows": 120000, "avg_row_bytes": 128, "depends_on": ["orders", "products"]},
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
    assert manifest["id"] == mod.PLUGIN_ID == "superai-bulk-import-plan"
    assert manifest["category"] == "工作流与自动化"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["zero_trust_verified"] is True


def test_order_import_waves() -> None:
    res = mod.order_import_waves(_sample_tables())
    assert res["wave_count"] == 3
    assert res["waves"][0]["tables"] == ["products", "users"]
    assert res["waves"][2]["tables"] == ["order_items"]


def test_plan_table_chunks_byte_limited() -> None:
    tb = {"name": "blobs", "rows": 1000, "avg_row_bytes": 65536}
    plan = mod.plan_table_chunks(tb, max_batch_rows=5000, max_batch_mb=1.0, write_rps=100)
    assert plan["limiting_factor"] == "byte_limit"
    assert plan["effective_batch_rows"] == 16
    assert plan["checkpoint_offsets"][-1] == 1000


def test_compute_error_budget() -> None:
    eb = mod.compute_error_budget(_sample_tables(), error_rate_budget_pct=1.0)
    assert eb["total_rows"] == 182000
    assert eb["total_max_failed_rows"] == 1820


def test_estimate_total_import() -> None:
    est = mod.estimate_total_import(_sample_tables(), write_rps=1000)
    assert est["wave_count"] == 3
    assert est["total_seconds"] == 180.0


def test_emit_import_runbook() -> None:
    rb = mod.emit_import_runbook(_sample_tables(), plan_name="q4-mig")
    assert "# Bulk Import Runbook: q4-mig" in rb["markdown"]
    assert "## Wave 0" in rb["markdown"]


def test_cycle_rejected() -> None:
    cyc = [{"name": "a", "rows": 1, "depends_on": ["b"]}, {"name": "b", "rows": 1, "depends_on": ["a"]}]
    assert mod.handle_tool("order_import_waves", {"tables": cyc})["ok"] is False


def test_cli_and_error_handling(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    payload = json.dumps({"tables": _sample_tables()})
    assert mod.main(["--tool", "order_import_waves", "--args", payload]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["plugin_id"] == mod.PLUGIN_ID

    assert mod.main(["--tool", "order_import_waves", "--args", "{bad"]) == 2
