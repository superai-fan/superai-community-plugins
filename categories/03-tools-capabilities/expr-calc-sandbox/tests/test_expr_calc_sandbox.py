"""Tests for expr-calc-sandbox plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import expr_calc_sandbox as mod


def test_manifest_strict_v2() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-expr-calc-sandbox"
    assert manifest["category"] == "工具与能力"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_arithmetic_and_math_functions() -> None:
    res = mod.compute_expression("sqrt(a**2 + b**2) + round(pi, 2)", {"a": 3, "b": 4}, precision=4)
    assert res["value"] == 8.14
    assert mod.compute_expression("clamp(x, 0, 10)", {"x": 25})["value"] == 10


def test_comparisons_booleans_and_ternary() -> None:
    res = mod.compute_expression("'pass' if 50 <= score <= 100 and not banned else 'fail'", {"score": 88, "banned": False})
    assert res["value"] == "pass"


def test_batch_compute_chained() -> None:
    res = mod.batch_compute(
        [
            {"name": "subtotal", "expression": "price * qty"},
            {"name": "total", "expression": "subtotal * (1 + tax)"},
        ],
        variables={"price": 20, "qty": 3, "tax": 0.1},
        precision=2,
    )
    assert res["results"] == {"subtotal": 60, "total": 66.0}


def test_inspect_expression_and_sandbox_blocks() -> None:
    ok = mod.inspect_expression("sqrt(x) + y")
    assert ok["valid"] is True
    assert ok["variables"] == ["x", "y"]
    assert ok["functions"] == ["sqrt"]

    bad_call = mod.handle_tool("compute_expression", {"expression": "open('x')"})
    assert bad_call["ok"] is False
    bad_attr = mod.handle_tool("compute_expression", {"expression": "(1).bit_length()"})
    assert bad_attr["ok"] is False
    bad_exp = mod.handle_tool("compute_expression", {"expression": "2 ** 99999"})
    assert bad_exp["ok"] is False


def test_check_condition_records() -> None:
    recs = [{"name": "a", "ms": 50, "ok": True}, {"name": "b", "ms": 200, "ok": True}, {"name": "c", "ms": 40, "ok": False}]
    res = mod.check_condition("ms < 100 and ok", recs)
    assert res["matched_indices"] == [0]
    assert res["matched_count"] == 1


def test_syntax_error_pointer_and_div_zero() -> None:
    out = mod.handle_tool("compute_expression", {"expression": "1 + * 2"})
    assert out["ok"] is False and "^" in out["error"]
    assert mod.handle_tool("compute_expression", {"expression": "10 / 0"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"expression": "sum([1, 2, 3, 4])"})
    assert mod.main(["--tool", "compute_expression", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["value"] == 10.0
