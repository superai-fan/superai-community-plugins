"""Tests for plugin-owners-lint."""

from __future__ import annotations

import json
from pathlib import Path
import sys

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
if str(PLUGIN_ROOT) not in sys.path:
    sys.path.insert(0, str(PLUGIN_ROOT))

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main  # noqa: E402

SAMPLE_RULES = """# Marketplace ownership rules
plugins/sec/* @alice @bob
plugins/mkt/* @bob @team-mkt
plugins/mkt/legacy @carol
plugins/empty
"""

SAMPLE_PATHS = [
    "plugins/sec/audit-a",
    "plugins/mkt/hub-b",
    "plugins/mkt/legacy",
    "plugins/unmatched/new-c",
]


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
    assert manifest["id"] == PLUGIN_ID == "superai-plugin-owners-lint"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["category"] == "插件市场与管理"
    assert manifest["zero_trust_verified"] is True
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 5


def test_parse_codeowners_rules() -> None:
    res = handle_tool("parse_codeowners_rules", {"content": SAMPLE_RULES})
    assert res["ok"] is True
    assert res["result"]["summary"]["rule_count"] == 4
    assert res["result"]["summary"]["warning_count"] == 1
    assert res["result"]["warnings"][0]["warning"] == "unowned_explicit_rule"


def test_audit_plugin_ownership_last_match_wins() -> None:
    res = handle_tool("audit_plugin_ownership", {"rules_text": SAMPLE_RULES, "plugin_paths": SAMPLE_PATHS})
    assert res["ok"] is True
    summary = res["result"]["summary"]
    assert summary["healthy_count"] == 2
    assert summary["low_bus_factor_count"] == 1
    assert summary["unowned_count"] == 1
    assert res["result"]["low_bus_factor_paths"] == ["plugins/mkt/legacy"]
    assert res["result"]["unowned_paths"] == ["plugins/unmatched/new-c"]


def test_audit_with_inactive_owner() -> None:
    res = handle_tool(
        "audit_plugin_ownership",
        {"rules_text": SAMPLE_RULES, "plugin_paths": ["plugins/sec/audit-a"], "inactive_owners": ["@alice"]},
    )
    assert res["ok"] is True
    assert res["result"]["records"][0]["status"] == "low_bus_factor"
    assert res["result"]["records"][0]["inactive_owners"] == ["@alice"]


def test_route_review_request() -> None:
    res = handle_tool(
        "route_review_request",
        {
            "rules_text": SAMPLE_RULES,
            "changed_files": ["plugins/sec/audit-a/src/mod.py", "plugins/mkt/hub-b/README.md", "docs/misc.md"],
        },
    )
    assert res["ok"] is True
    assert res["result"]["required_reviewers"] == ["@alice", "@bob", "@team-mkt"]
    assert res["result"]["unmatched_files"] == ["docs/misc.md"]


def test_compute_bus_factor_stats() -> None:
    res = handle_tool("compute_bus_factor_stats", {"rules_text": SAMPLE_RULES, "plugin_paths": SAMPLE_PATHS})
    assert res["ok"] is True
    assert res["result"]["summary"]["top_owner"] == "@bob"
    assert res["result"]["summary"]["spof_path_count"] == 1


def test_render_ownership_report() -> None:
    res = handle_tool(
        "render_ownership_report",
        {"rules_text": SAMPLE_RULES, "plugin_paths": SAMPLE_PATHS, "title": "Wave 19 Owners"},
    )
    assert res["ok"] is True
    md = res["result"]["markdown"]
    assert "# Wave 19 Owners" in md
    assert "[UNOWNED] `plugins/unmatched/new-c`" in md
    assert "[SINGLE] `plugins/mkt/legacy`" in md


def test_errors_and_cli(capsys) -> None:
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("audit_plugin_ownership", {"rules_text": SAMPLE_RULES, "plugin_paths": "bad"})["ok"] is False
    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5
    assert main(["--tool", "parse_codeowners_rules", "--args", "{broken"]) == 2
    assert json.loads(capsys.readouterr().out)["ok"] is False
    assert main(["--tool", "parse_codeowners_rules", "--args", json.dumps({"content": SAMPLE_RULES})]) == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True
