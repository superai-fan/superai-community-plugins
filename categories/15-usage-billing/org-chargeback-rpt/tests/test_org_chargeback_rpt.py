"""Unit tests for org-chargeback-rpt."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    compute_chargeback_statement,
    evaluate_budget_variances,
    export_csv_ledger,
    handle_tool_call,
    render_markdown_ledger,
)
from src.org_chargeback_rpt import main


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-org-chargeback-rpt"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "compute_chargeback_statement",
        "evaluate_budget_variances",
        "render_markdown_ledger",
        "export_csv_ledger",
    }


def test_chargeback_proportional_exact_cents():
    stmt = compute_chargeback_statement(
        department_spend={"eng": 600.0, "product": 300.0, "ops": 100.0},
        shared_overhead_usd=100.0,
        split_rule="proportional",
        budgets={"eng": 650.0, "product": 400.0, "ops": 200.0},
        period="2026-12",
    )
    assert stmt["grand_total_usd"] == pytest.approx(1100.0)
    assert sum(row["total_usd"] for row in stmt["lines"]) == pytest.approx(1100.0)
    assert stmt["over_budget_departments"] == 1


def test_chargeback_headcount_and_even_rules():
    hc = compute_chargeback_statement(
        department_spend={"a": 0.0, "b": 0.0},
        shared_overhead_usd=100.0,
        split_rule="headcount",
        headcounts={"a": 3, "b": 1},
    )
    by_d = {r["department"]: r for r in hc["lines"]}
    assert by_d["a"]["shared_overhead_usd"] == pytest.approx(75.0)
    assert by_d["b"]["shared_overhead_usd"] == pytest.approx(25.0)

    ev = compute_chargeback_statement(
        department_spend={"a": 10.0, "b": 20.0, "c": 30.0},
        shared_overhead_usd=10.0,
        split_rule="even",
    )
    assert sum(r["shared_overhead_usd"] for r in ev["lines"]) == pytest.approx(10.0)


def test_evaluate_budget_variances_statuses():
    res = evaluate_budget_variances(
        actuals={"eng": 1200, "data": 900, "hr": 200, "labs": 50},
        budgets={"eng": 1000, "data": 1000, "hr": 1000},
    )
    assert res["status_counts"] == {"healthy": 1, "watch": 1, "over_budget": 1, "unbudgeted": 1}


def test_render_markdown_ledger():
    stmt = compute_chargeback_statement(
        {"eng": 500, "sales": 500},
        shared_overhead_usd=100,
        budgets={"eng": 600, "sales": 500},
    )
    md = render_markdown_ledger(stmt, title="Dec Statement")
    assert "# Dec Statement" in md["markdown"]
    assert "| eng |" in md["markdown"]
    assert "over_budget" in md["markdown"]


def test_export_csv_ledger_and_dispatch():
    stmt = compute_chargeback_statement({"eng": 250, "qa": 150}, shared_overhead_usd=40)
    res = handle_tool_call("export_csv_ledger", {"statement": stmt})
    lines = res["csv"].strip().splitlines()
    assert len(lines) == 3
    assert lines[0].startswith("period,department,direct_usd")


def test_zero_shared_overhead():
    stmt = compute_chargeback_statement({"solo": 123.45}, shared_overhead_usd=0.0)
    assert stmt["lines"][0]["total_usd"] == pytest.approx(123.45)


def test_errors_and_cli(capsys):
    with pytest.raises(ValueError):
        compute_chargeback_statement({})
    with pytest.raises(ValueError):
        compute_chargeback_statement({"a": 1}, split_rule="invalid")
    with pytest.raises(ValueError):
        compute_chargeback_statement({"a": 1}, split_rule="headcount")
    with pytest.raises(ValueError):
        handle_tool_call("missing", {})

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
