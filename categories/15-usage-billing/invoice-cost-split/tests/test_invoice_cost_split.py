"""Tests for invoice-cost-split plugin."""

from __future__ import annotations

import csv
import io
import json
from pathlib import Path
import sys

PLUGIN_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN_ROOT / "src"))

import invoice_cost_split as mod  # noqa: E402


def test_proportional_split_cent_exact_reconciliation() -> None:
    res = mod.handle_tool(
        "allocate_invoice_costs",
        {
            "invoice_id": "INV-100",
            "subtotal": 100.0,
            "method": "proportional",
            "teams": [
                {"name": "alpha", "weight": 1},
                {"name": "beta", "weight": 1},
                {"name": "gamma", "weight": 1},
            ],
        },
    )
    assert res["ok"] is True
    data = res["result"]
    assert data["reconciliation"]["balanced"] is True
    assert data["reconciliation"]["difference"] == 0.0
    assert round(sum(r["total"] for r in data["allocations"]), 2) == 100.0


def test_seat_tax_discount_and_credit() -> None:
    res = mod.handle_tool(
        "allocate_invoice_costs",
        {
            "subtotal": 1000.0,
            "discount_pct": 10,
            "credit_amount": 100.0,
            "tax_rate": 0.08,
            "method": "seat",
            "teams": [{"name": "eng", "seats": 6}, {"name": "design", "seats": 4}],
        },
    )
    assert res["ok"] is True
    s = res["result"]["summary"]
    assert s["taxable_base"] == 800.0
    assert s["tax_amount"] == 64.0
    assert s["grand_total"] == 864.0
    assert res["result"]["reconciliation"]["balanced"] is True


def test_tiered_allocation_applies_progressive_rates() -> None:
    res = mod.handle_tool(
        "allocate_invoice_costs",
        {
            "subtotal": 500.0,
            "method": "tiered",
            "teams": [{"name": "small", "usage": 1000}, {"name": "heavy", "usage": 6000}],
            "tiers": [{"up_to": 1000, "rate": 1.0}, {"up_to": None, "rate": 0.5}],
        },
    )
    assert res["ok"] is True
    allocs = {r["team"]: r for r in res["result"]["allocations"]}
    assert allocs["small"]["weight"] == 1000.0
    assert allocs["heavy"]["weight"] == 3500.0
    assert res["result"]["reconciliation"]["balanced"] is True


def test_render_chargeback_statement_csv_and_markdown() -> None:
    res = mod.handle_tool(
        "render_chargeback_statement",
        {
            "invoice_id": "INV-2026-03",
            "currency": "CNY",
            "subtotal": 2000.0,
            "tax_rate": 0.06,
            "method": "usage",
            "teams": [{"name": "ai-lab", "usage": 750}, {"name": "ops", "usage": 250}],
        },
    )
    assert res["ok"] is True
    rows = list(csv.DictReader(io.StringIO(res["result"]["csv"])))
    assert len(rows) == 2
    assert rows[0]["currency"] == "CNY"
    assert "**Reconciliation**" in res["result"]["markdown"]


def test_validate_allocation_rules() -> None:
    bad = mod.handle_tool(
        "validate_allocation_rules",
        {"subtotal": 100, "tax_rate": 1.5, "method": "invalid", "teams": [{"name": "a", "usage": 0}]},
    )
    assert bad["ok"] is True
    assert bad["result"]["valid"] is False
    assert len(bad["result"]["errors"]) >= 3

    warn = mod.handle_tool(
        "validate_allocation_rules",
        {"subtotal": 100, "method": "usage", "teams": [{"name": "a", "usage": 100}, {"name": "b", "usage": 0}]},
    )
    assert warn["result"]["valid"] is True
    assert warn["result"]["warnings"]


def test_errors_and_cli_main(capsys) -> None:
    assert mod.handle_tool("allocate_invoice_costs", {"subtotal": 100, "teams": []})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 3
    rc = mod.main(["--tool", "allocate_invoice_costs", "--args", json.dumps({"subtotal": 50, "teams": [{"name": "t1", "usage": 10}]})])
    assert rc == 0
    assert json.loads(capsys.readouterr().out)["result"]["reconciliation"]["balanced"] is True


def test_manifest_contract() -> None:
    manifest = json.loads((PLUGIN_ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert manifest["id"] == mod.PLUGIN_ID == "superai-invoice-cost-split"
    assert manifest["category"] == "用量与计费"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["homepage"] == "https://superai.fan/plugins/invoice-cost-split"
    assert len(manifest) == 14
