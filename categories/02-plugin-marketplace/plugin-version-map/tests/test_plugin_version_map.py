"""Tests for plugin-version-map."""

from __future__ import annotations

import json
from pathlib import Path
import sys

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
if str(PLUGIN_ROOT) not in sys.path:
    sys.path.insert(0, str(PLUGIN_ROOT))

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main  # noqa: E402

SAMPLE_RELEASES = [
    {"host": "superai", "version": "1.9.0", "status": "eol", "eol_date": "2026-06-01"},
    {"host": "superai", "version": "2.2.0", "status": "maintenance", "eol_date": "2027-02-01"},
    {"host": "superai", "version": "2.4.0", "status": "lts", "eol_date": "2028-06-30"},
    {"host": "mcp", "version": "1.0.0", "status": "eol", "eol_date": "2026-08-01"},
    {"host": "mcp", "version": "1.3.0", "status": "lts", "eol_date": "2028-01-15"},
    {"host": "dsh", "version": "0.9.0", "status": "active", "eol_date": "2027-11-30"},
    {"host": "dsh", "version": "1.1.0", "status": "lts", "eol_date": "2028-12-31"},
]

SAMPLE_PLUGINS = [
    {
        "id": "alpha-bridge",
        "host_constraints": {
            "superai": "^2.2.0",
            "mcp": ">=1.2.0",
            "dsh": ">=1.0.0",
        },
    },
    {
        "id": "legacy-adapter",
        "host_constraints": {
            "superai": "~1.9.0",
            "mcp": "1.0.0",
        },
    },
    {
        "id": "expiring-helper",
        "host_constraints": {
            "superai": ">=2.0.0 <2.3.0",
            "dsh": "0.9.x || 1.1.x",
        },
    },
]


def test_manifest_contract() -> None:
    manifest = json.loads((PLUGIN_ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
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
    assert set(manifest.keys()) == expected_keys
    assert manifest["id"] == PLUGIN_ID == "superai-plugin-version-map"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["category"] == "插件市场与管理"
    assert manifest["license"] == "MIT"
    assert manifest["zero_trust_verified"] is True
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert all(len(t) <= 40 for t in tags)
    assert len(TOOL_SPEC) == 5


def test_evaluate_host_support_happy_path() -> None:
    res = handle_tool(
        "evaluate_host_support",
        {
            "plugin": SAMPLE_PLUGINS[0],
            "releases": SAMPLE_RELEASES,
            "as_of_date": "2026-12-26",
            "warning_days": 90,
        },
    )
    assert res["ok"] is True
    body = res["result"]
    assert body["plugin_id"] == "alpha-bridge"
    assert body["summary"]["supported"] == 3
    assert body["hosts"]["superai"]["lts_supported"] is True
    assert body["hosts"]["superai"]["matched_versions"] == ["2.2.0", "2.4.0"]
    assert body["hosts"]["mcp"]["highest_matched"] == "1.3.0"


def test_detect_eol_host_deps_flags_eol_and_expiring() -> None:
    res = handle_tool(
        "detect_eol_host_deps",
        {
            "plugins": SAMPLE_PLUGINS,
            "releases": SAMPLE_RELEASES,
            "as_of_date": "2026-12-26",
            "warning_days": 90,
        },
    )
    assert res["ok"] is True
    data = res["result"]
    assert data["summary"]["eol_only_count"] == 2
    assert {item["plugin_id"] for item in data["eol_only"]} == {"legacy-adapter"}
    assert data["summary"]["expiring_only_count"] == 1
    assert data["expiring_only"][0]["plugin_id"] == "expiring-helper"
    assert data["expiring_only"][0]["host"] == "superai"


def test_compute_upgrade_gaps_distances() -> None:
    res = handle_tool(
        "compute_upgrade_gaps",
        {"plugins": SAMPLE_PLUGINS, "releases": SAMPLE_RELEASES},
    )
    assert res["ok"] is True
    gaps = {(g["plugin_id"], g["host"]): g for g in res["result"]["gaps"]}
    assert gaps[("alpha-bridge", "superai")]["status"] == "current"
    assert gaps[("legacy-adapter", "superai")]["status"] == "major_behind"
    assert gaps[("legacy-adapter", "superai")]["major_gap"] == 1
    assert gaps[("legacy-adapter", "dsh")]["status"] == "missing_host"
    assert gaps[("expiring-helper", "superai")]["status"] == "minor_behind"
    assert gaps[("expiring-helper", "superai")]["minor_gap"] == 2


def test_build_support_matrix_coverage() -> None:
    res = handle_tool(
        "build_support_matrix",
        {
            "plugins": SAMPLE_PLUGINS,
            "releases": SAMPLE_RELEASES,
            "as_of_date": "2026-12-26",
            "warning_days": 90,
        },
    )
    assert res["ok"] is True
    summary = res["result"]["summary"]
    assert summary["plugin_count"] == 3
    assert summary["host_count"] == 3
    assert summary["supported_cells"] == 4
    assert summary["legacy_cells"] == 3
    assert summary["unsupported_cells"] == 2
    assert summary["supported_coverage_pct"] == 44.4


def test_render_lts_roadmap_markdown() -> None:
    res = handle_tool(
        "render_lts_roadmap",
        {
            "plugins": SAMPLE_PLUGINS,
            "releases": SAMPLE_RELEASES,
            "as_of_date": "2026-12-26",
            "title": "Wave 15 LTS Roadmap",
        },
    )
    assert res["ok"] is True
    md = res["result"]["markdown"]
    assert "# Wave 15 LTS Roadmap" in md
    assert "| `alpha-bridge` | supported | supported | supported |" in md
    assert "legacy-adapter" in md
    assert "major_behind" in md


def test_error_handling_and_edge_cases() -> None:
    assert handle_tool("unknown_tool", {})["ok"] is False
    assert handle_tool("evaluate_host_support", "not-a-dict")["ok"] is False  # type: ignore[arg-type]
    assert handle_tool("evaluate_host_support", {"plugin": {}})["ok"] is False
    bad_date = handle_tool(
        "build_support_matrix",
        {"plugins": [], "releases": SAMPLE_RELEASES, "as_of_date": "not-a-date"},
    )
    assert bad_date["ok"] is False
    empty_res = handle_tool("render_lts_roadmap", {"plugins": [], "releases": []})
    assert empty_res["ok"] is True
    assert "_No host releases provided._" in empty_res["result"]["markdown"]


def test_cli_list_and_invoke_and_bad_json(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert len(listed["tools"]) == 5

    payload = json.dumps({"plugins": SAMPLE_PLUGINS[:1], "releases": SAMPLE_RELEASES})
    assert main(["--tool", "build_support_matrix", "--args", payload]) == 0
    output = json.loads(capsys.readouterr().out)
    assert output["ok"] is True
    assert output["result"]["summary"]["supported_cells"] == 3

    assert main(["--tool", "build_support_matrix", "--args", "{broken"]) == 2
    err_out = json.loads(capsys.readouterr().out)
    assert err_out["ok"] is False
