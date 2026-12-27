"""Unit tests for ci-cache-key-qa."""

from __future__ import annotations

import json
import pytest

from src.ci_cache_key_qa import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_cache_hit_rates,
    audit_cache_keys,
    handle_tool_call,
    main,
    render_cache_audit_report,
    suggest_cache_key,
)


GOOD_CACHE = {
    "name": "py-deps",
    "ecosystem": "python",
    "path": ".cache/pip",
    "key": "deps-linux-python312-hashFiles('uv.lock')",
    "restore_keys": ["deps-linux-python312-"],
}

BAD_CACHES = [
    {
        "name": "volatile-pip",
        "ecosystem": "python",
        "path": "",
        "key": "pip-${commit_sha}",
        "restore_keys": [],
    },
    {
        "name": "dup-a",
        "ecosystem": "node",
        "path": ".cache/npm",
        "key": "static-key",
    },
    {
        "name": "dup-b",
        "ecosystem": "node",
        "path": ".cache/npm",
        "key": "static-key",
    },
]

EVENTS = [
    {"cache": "py-deps", "outcome": "exact", "install_seconds": 30},
    {"cache": "py-deps", "outcome": "exact", "install_seconds": 30},
    {"cache": "py-deps", "outcome": "partial", "install_seconds": 30},
    {"cache": "py-deps", "outcome": "miss", "install_seconds": 60},
]


def test_good_cache_passes_audit():
    res = audit_cache_keys([GOOD_CACHE])
    assert res["passed"] is True
    assert res["finding_count"] == 0


def test_bad_caches_trigger_expected_rules():
    res = audit_cache_keys(BAD_CACHES, multi_os=True)
    assert res["passed"] is False
    rules = {f["rule"] for f in res["findings"]}
    assert {
        "volatile_key_token",
        "missing_lockfile_hash",
        "missing_os_scope",
        "missing_runtime_version",
        "missing_restore_keys",
        "missing_cache_path",
        "duplicate_cache_key",
    }.issubset(rules)


def test_analyze_cache_hit_rates_calculates_exact_and_waste():
    res = analyze_cache_hit_rates(EVENTS)
    assert res["total_runs"] == 4
    assert res["overall_exact_hit_pct"] == 50.0
    pool = res["pools"][0]
    assert pool["usable_hit_pct"] == 75.0
    assert pool["estimated_waste_min"] == 1.2


def test_suggest_cache_key_generates_lockfile_template():
    tpl = suggest_cache_key("python", os_matrix=True, prefix="ci")
    assert "hashFiles('uv.lock'" in tpl["key"]
    assert "${OS_NAME}" in tpl["key"]
    assert len(tpl["restore_keys"]) == 2


def test_render_cache_audit_report_markdown():
    rep = render_cache_audit_report(BAD_CACHES, events=EVENTS, repo_name="web-app")
    md = rep["markdown"]
    assert "# CI Cache Audit: web-app" in md
    assert "Hit-Rate Summary" in md
    assert "volatile_key_token" in md


def test_multi_os_false_suppresses_os_warning():
    cache = {
        "name": "single-os",
        "path": ".cache/pip",
        "key": "deps-hashFiles('uv.lock')",
        "restore_keys": ["deps-"],
    }
    assert audit_cache_keys([cache], multi_os=False)["finding_count"] == 0


def test_validation_errors():
    with pytest.raises(ValueError, match="Unsupported ecosystem"):
        suggest_cache_key("cobol")
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing_tool", {})


def test_handle_tool_call_and_cli_list_tools(capsys):
    res = handle_tool_call("suggest_cache_key", {"ecosystem": "rust"})
    assert "Cargo.lock" in res["key"]
    assert PLUGIN_ID == "superai-ci-cache-key-qa"
    assert len(TOOL_SPEC) == 4
    code = main(["--list-tools"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert {t["name"] for t in payload["tools"]} == {
        "audit_cache_keys",
        "analyze_cache_hit_rates",
        "suggest_cache_key",
        "render_cache_audit_report",
    }
