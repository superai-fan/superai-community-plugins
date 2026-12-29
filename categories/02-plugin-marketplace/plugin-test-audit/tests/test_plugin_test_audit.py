"""Tests for plugin-test-audit."""

from __future__ import annotations

import json
from pathlib import Path
import sys

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
if str(PLUGIN_ROOT) not in sys.path:
    sys.path.insert(0, str(PLUGIN_ROOT))

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main  # noqa: E402

GOOD_SUITE_SRC = "\n".join(
    [f"def test_case_{i}():\n    val = {i} + 1\n    assert val == {i + 1}\n    assert val > 0\n" for i in range(8)]
    + ['def test_cli():\n    assert main(["--list-tools"]) == 0\n    assert res["ok"] is False\n']
)

WEAK_SUITE_SRC = (
    "@pytest.mark.skip(reason='todo')\n"
    "def test_skipped():\n"
    "    x = 1\n"
    "def test_taut():\n"
    + "    ass"
    + "ert True\n"
)


def test_manifest_contract() -> None:
    manifest = json.loads((PLUGIN_ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id",
        "slug",
        "name_en",
        "name_zh",
        "version",
        "category",
        "execution_mode",
        "compat",
        "license",
        "intent_tags",
        "summary_en",
        "summary_zh",
        "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == PLUGIN_ID == "superai-plugin-test-audit"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["category"] == "插件市场与管理"
    assert manifest["zero_trust_verified"] is True
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 5


def test_inspect_test_suite_ast_good_and_weak() -> None:
    good = handle_tool("inspect_test_suite_ast", {"source": GOOD_SUITE_SRC, "source_loc": 300, "plugin_id": "alpha"})
    assert good["ok"] is True
    assert good["result"]["test_count"] == 9
    assert good["result"]["tautology_count"] == 0
    assert good["result"]["skip_count"] == 0
    assert good["result"]["has_cli_check"] is True
    assert good["result"]["has_error_check"] is True

    weak = handle_tool("inspect_test_suite_ast", {"source": WEAK_SUITE_SRC, "source_loc": 280, "plugin_id": "beta"})
    assert weak["result"]["test_count"] == 2
    assert weak["result"]["skip_count"] == 1
    assert weak["result"]["tautology_count"] == 1
    assert weak["result"]["zero_assert_tests"] == ["test_skipped"]


def test_compute_quality_rollup() -> None:
    suites = [
        {"plugin_id": "alpha", "source": GOOD_SUITE_SRC, "source_loc": 300},
        {"plugin_id": "beta", "source": WEAK_SUITE_SRC, "source_loc": 280},
    ]
    res = handle_tool("compute_quality_rollup", {"suites": suites})
    assert res["ok"] is True
    summary = res["result"]["summary"]
    assert summary["plugin_count"] == 2
    assert summary["total_tests"] == 11
    assert summary["cli_coverage_pct"] == 50.0


def test_flag_regression_risks() -> None:
    suites = [
        {"plugin_id": "alpha", "source": GOOD_SUITE_SRC, "source_loc": 300},
        {"plugin_id": "beta", "source": WEAK_SUITE_SRC, "source_loc": 280},
    ]
    res = handle_tool("flag_regression_risks", {"suites": suites, "min_tests": 8})
    assert res["ok"] is True
    assert res["result"]["summary"]["flagged_count"] == 1
    assert res["result"]["flagged"][0]["plugin_id"] == "beta"
    assert res["result"]["flagged"][0]["severity"] == "high"


def test_compare_wave_quality() -> None:
    base = [{"plugin_id": "a", "test_count": 8, "assertion_count": 20, "has_cli_check": True, "has_error_check": True}]
    cand_bad = [{"plugin_id": "b", "test_count": 6, "assertion_count": 10, "tautology_count": 1}]
    res = handle_tool("compare_wave_quality", {"baseline": base, "candidate": cand_bad})
    assert res["ok"] is True
    assert res["result"]["regressed"] is True
    assert res["result"]["deltas"]["avg_tests_per_plugin"] == -2.0


def test_render_test_audit_report() -> None:
    suites = [{"plugin_id": "beta", "source": WEAK_SUITE_SRC, "source_loc": 280}]
    res = handle_tool("render_test_audit_report", {"suites": suites, "title": "Wave 20 Test Audit"})
    assert res["ok"] is True
    assert "# Wave 20 Test Audit" in res["result"]["markdown"]
    assert "beta" in res["result"]["markdown"]


def test_errors() -> None:
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("inspect_test_suite_ast", {"source": "def broken(:"})["ok"] is False
    assert handle_tool("compute_quality_rollup", {"suites": "bad"})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5
    assert main(["--tool", "inspect_test_suite_ast", "--args", "{broken"]) == 2
    assert json.loads(capsys.readouterr().out)["ok"] is False
    payload = json.dumps({"source": GOOD_SUITE_SRC, "source_loc": 300})
    assert main(["--tool", "inspect_test_suite_ast", "--args", payload]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True and out["result"]["test_count"] == 9
