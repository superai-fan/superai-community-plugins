"""Unit tests for csv-pivot-cleaner plugin."""

from __future__ import annotations

import json
from pathlib import Path
import sys

PLUGIN_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN_ROOT / "src"))

import csv_pivot_cleaner as mod  # noqa: E402

SAMPLE_CSV = """region,quarter,sales,date
 North ,Q1,100,2026/01/15
North,Q1,100,2026/01/15
North,Q2,200,2026.04.10
South,Q1,,20260120
South,Q2,300,2026-04-20
"""


def test_profile_table_csv_and_tsv() -> None:
    res = mod.handle_tool("profile_table", {"data": SAMPLE_CSV})
    assert res["ok"] is True
    data = res["result"]
    assert data["delimiter"] == ","
    assert data["row_count"] == 5
    by_name = {c["name"]: c for c in data["columns"]}
    assert by_name["sales"]["inferred_type"] == "int"
    assert by_name["sales"]["missing_count"] == 1
    assert by_name["sales"]["numeric_stats"]["max"] == 300.0
    assert by_name["date"]["inferred_type"] == "date"

    tsv = "item\tqty\npen\t2\nbook\t5"
    res_tsv = mod.handle_tool("profile_table", {"data": tsv})
    assert res_tsv["ok"] is True
    assert res_tsv["result"]["delimiter"] == "tab"


def test_clean_table_trim_dedup_fill_dates_coerce() -> None:
    res = mod.handle_tool(
        "clean_table",
        {
            "data": SAMPLE_CSV,
            "trim": True,
            "dedup": True,
            "fill_missing": {"sales": "mean"},
            "normalize_dates": ["date"],
            "type_coerce": {"sales": "float"},
            "output_format": "json",
        },
    )
    assert res["ok"] is True
    data = res["result"]
    assert data["removed_duplicates"] == 1
    assert data["filled_cells"] == 1
    assert data["normalized_dates"] == 4
    rows = data["output"]
    assert len(rows) == 4
    assert rows[0]["region"] == "North"
    assert rows[0]["date"] == "2026-01-15"
    assert rows[2]["sales"] == 200.0


def test_pivot_table_2d_markdown_and_csv() -> None:
    data = "region,quarter,sales\nNorth,Q1,100\nNorth,Q1,50\nNorth,Q2,200\nSouth,Q1,80\n"
    res = mod.handle_tool(
        "pivot_table",
        {"data": data, "index": "region", "columns": "quarter", "values": "sales", "agg": "sum", "output_format": "json"},
    )
    assert res["ok"] is True
    rows = {r["region"]: r for r in res["result"]["output"]}
    assert rows["North"]["Q1"] == 150.0
    assert rows["North"]["Q2"] == 200.0
    assert rows["South"]["Q2"] == 0

    res_md = mod.handle_tool(
        "pivot_table",
        {"data": data, "index": "region", "values": "sales", "agg": "avg", "output_format": "markdown"},
    )
    assert res_md["ok"] is True
    assert "| region | avg_sales |" in res_md["result"]["output"]


def test_pivot_table_count_min_max() -> None:
    data = "dept,score\neng,10\neng,30\nsales,20\n"
    for agg, expected in (("count", 2), ("min", 10.0), ("max", 30.0)):
        res = mod.handle_tool(
            "pivot_table",
            {"data": data, "index": "dept", "values": "score", "agg": agg, "output_format": "json"},
        )
        assert res["ok"] is True
        eng = [r for r in res["result"]["output"] if r["dept"] == "eng"][0]
        assert eng[f"{agg}_score"] == expected


def test_error_handling() -> None:
    assert mod.handle_tool("missing", {})["ok"] is False
    assert mod.handle_tool("profile_table", {"data": "   "})["ok"] is False
    assert mod.handle_tool("pivot_table", {"data": "a,b\n1,2", "index": "z", "values": "b"})["ok"] is False
    assert mod.handle_tool("clean_table", {"data": "a\nmaybe", "type_coerce": {"a": "bool"}})["ok"] is False


def test_cli_main(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 3

    code = mod.main(["--tool", "profile_table", "--args", json.dumps({"data": "x,y\n1,2"})])
    assert code == 0
    out = json.loads(capsys.readouterr().out)
    assert out["result"]["row_count"] == 1


def test_manifest_contract() -> None:
    manifest = json.loads((PLUGIN_ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert manifest["id"] == mod.PLUGIN_ID
    assert manifest["slug"] == "csv-pivot-cleaner"
    assert manifest["category"] == "文档与渲染"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["license"] == "MIT"
    assert manifest["zero_trust_verified"] is True
    assert len(manifest) == 14
