"""Unit tests for git_monorepo_own."""

from __future__ import annotations

import json
import pytest

from src.git_monorepo_own import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_ownership_matrix,
    compute_team_load_summary,
    handle_tool_call,
    main,
    render_ownership_matrix_md,
    resolve_directory_owners,
)

RULES = [
    {"prefix": "services", "owner": "@platform", "backup": "@sre", "sla_hours": 12},
    {"prefix": "services/auth", "owner": "@security", "backup": "@platform", "sla_hours": 4},
    {"prefix": "apps/web", "owner": "@frontend", "sla_hours": 8},
]

PATHS = [
    "services/api",
    "services/auth/tokens",
    "apps/web/ui",
    "scripts/misc",
]


def test_resolve_directory_owners_longest_prefix() -> None:
    res = resolve_directory_owners(PATHS, RULES)
    by_p = {e["path"]: e for e in res["entries"]}
    assert by_p["services/api"]["owner"] == "@platform"
    assert by_p["services/auth/tokens"]["owner"] == "@security"
    assert by_p["services/auth/tokens"]["sla_hours"] == 4.0
    assert by_p["scripts/misc"]["owned"] is False
    assert res["orphans"] == ["scripts/misc"]
    assert res["coverage_pct"] == 75.0


def test_compute_team_load_summary_overload() -> None:
    many = ["services/a", "services/b", "services/c", "services/auth/x"]
    res = compute_team_load_summary(many, RULES, max_paths_per_team=2)
    assert res["overloaded_teams"] == ["@platform"]


def test_audit_ownership_matrix_flags_orphan_and_backup() -> None:
    res = audit_ownership_matrix(PATHS, RULES, max_paths_per_team=5, require_backup=True)
    assert res["passed"] is False
    rules_hit = {f["rule"] for f in res["findings"]}
    assert "orphan_path" in rules_hit
    assert "missing_backup_owner" in rules_hit


def test_audit_ownership_matrix_clean() -> None:
    clean_rules = [{"prefix": "services", "owner": "@platform", "backup": "@sre", "sla_hours": 8}]
    res = audit_ownership_matrix(["services/a", "services/b"], clean_rules)
    assert res["passed"] is True
    assert res["error_count"] == 0
    assert res["warning_count"] == 0


def test_render_ownership_matrix_md() -> None:
    rep = render_ownership_matrix_md(PATHS, RULES)
    assert "## Monorepo Ownership Matrix" in rep["markdown"]
    assert "| `services/auth/tokens` | @security | @platform | 4.0 |" in rep["markdown"]


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        resolve_directory_owners("not-a-list", RULES)  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        resolve_directory_owners(PATHS, [{"prefix": "", "owner": "@a"}])
    with pytest.raises(ValueError):
        resolve_directory_owners(PATHS, [{"prefix": "a", "owner": "@a", "sla_hours": 0}])
    with pytest.raises(ValueError):
        handle_tool_call("unknown_tool", {})


def test_empty_paths_100_coverage() -> None:
    res = resolve_directory_owners([], RULES)
    assert res["coverage_pct"] == 100.0


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert PLUGIN_ID == "superai-git-monorepo-own"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("resolve_directory_owners", {"paths": ["services/a"], "rules": RULES})
    assert out["owned_count"] == 1

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
