"""Unit tests for codeowners_router."""

from __future__ import annotations

import json
import pytest

from src.codeowners_router import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_review_load,
    audit_orphan_paths,
    handle_tool_call,
    main,
    match_codeowners,
    route_reviewers,
)

SAMPLE_OWNERS = """
# Default owners
* @core-team
/src/api/ @backend-team
/src/api/auth/ @security-team
*.md @docs
/src/api/generated/
"""


def test_match_codeowners_last_match_wins() -> None:
    res = match_codeowners(
        SAMPLE_OWNERS,
        [
            "app.py",
            "src/api/users.py",
            "src/api/auth/tokens.py",
            "docs/guide.md",
            "src/api/generated/schema.py",
        ],
    )
    by_path = {item["path"]: item for item in res["matches"]}
    assert by_path["app.py"]["owners"] == ["@core-team"]
    assert by_path["src/api/users.py"]["owners"] == ["@backend-team"]
    assert by_path["src/api/auth/tokens.py"]["owners"] == ["@security-team"]
    assert by_path["docs/guide.md"]["owners"] == ["@docs"]
    assert by_path["src/api/generated/schema.py"]["owned"] is False
    assert res["unowned_paths"] == ["src/api/generated/schema.py"]


def test_match_codeowners_doublestar_and_sections() -> None:
    owners = """
[Platform]
**/migrations/*.sql @dba
/infra/** @sre
"""
    res = match_codeowners(
        owners,
        ["services/orders/migrations/001.sql", "infra/k8s/deploy.yaml", "README.md"],
    )
    by_path = {item["path"]: item for item in res["matches"]}
    assert by_path["services/orders/migrations/001.sql"]["owners"] == ["@dba"]
    assert by_path["services/orders/migrations/001.sql"]["section"] == "Platform"
    assert by_path["infra/k8s/deploy.yaml"]["owners"] == ["@sre"]
    assert by_path["README.md"]["owned"] is False


def test_route_reviewers_expands_teams_skips_ooo_and_author() -> None:
    res = route_reviewers(
        codeowners="/src/api/ @backend",
        changed_files=["src/api/orders.py", "src/api/payments.py"],
        teams={"@backend": ["@alice", "@bob", "@carol"]},
        ooo=["@bob"],
        authors=["@alice"],
        current_load={"@carol": 2},
    )
    assert res["recommended_reviewers"] == ["@carol"]
    assert res["unassigned_files"] == []
    assert res["skipped_ooo"] == ["@bob"]
    assert res["excluded_authors"] == ["@alice"]


def test_route_reviewers_balances_load_and_expertise() -> None:
    res = route_reviewers(
        codeowners="/src/ @team",
        changed_files=[
            {"path": "src/billing/invoice.py", "lines_changed": 120},
            {"path": "src/search/index.py", "lines_changed": 60},
        ],
        teams={"@team": ["@alice", "@bob"]},
        current_load={"@alice": 1, "@bob": 1},
        expertise={"@bob": ["src/billing/"], "@alice": ["src/search/"]},
    )
    assigned_by_path = {item["path"]: item["assigned"] for item in res["assignments"]}
    assert assigned_by_path["src/billing/invoice.py"] == ["@bob"]
    assert assigned_by_path["src/search/index.py"] == ["@alice"]


def test_route_reviewers_uses_fallback_pool_when_orphan() -> None:
    res = route_reviewers(
        codeowners="/src/ @core",
        changed_files=["scripts/release.py"],
        teams={"@core": ["@alice"]},
        fallback_pool=["@triage-lead"],
    )
    assert res["recommended_reviewers"] == ["@triage-lead"]


def test_audit_orphan_paths_and_directory_coverage() -> None:
    res = audit_orphan_paths(
        codeowners="/src/ @core\n/src/ @core\n/src/legacy/",
        repo_paths=["src/app.py", "src/legacy/old.py", "scripts/build.py", "README.md"],
        churn_counts={"scripts/build.py": 18, "src/legacy/old.py": 4},
    )
    assert res["total_paths"] == 4
    assert res["owned_count"] == 1
    assert res["orphan_count"] == 3
    assert res["coverage_pct"] == 25.0
    assert res["orphan_paths"][0]["path"] == "scripts/build.py"
    assert res["coverage_by_directory"]["src"]["coverage_pct"] == 50.0
    warning_types = {w["type"] for w in res["rule_warnings"]}
    assert "empty_owners" in warning_types
    assert "duplicate_pattern" in warning_types


def test_analyze_review_load_and_rebalance() -> None:
    res = analyze_review_load(
        open_reviews={"@alice": 8, "@bob": 2, "@carol": 3},
        overload_threshold=5,
    )
    assert res["overloaded_reviewers"] == ["@alice"]
    assert res["imbalance_ratio"] == 4.0
    assert len(res["rebalance_suggestions"]) >= 1
    assert res["rebalance_suggestions"][0]["from"] == "@alice"
    assert res["rebalance_suggestions"][0]["to"] == "@bob"


def test_error_handling_and_dispatch() -> None:
    with pytest.raises(ValueError):
        route_reviewers("* @a", ["file.py"], min_reviewers=0)
    with pytest.raises(ValueError):
        analyze_review_load({})
    with pytest.raises(ValueError):
        handle_tool_call("unknown_tool", {})

    assert PLUGIN_ID == "superai-codeowners-router"
    assert len(TOOL_SPEC) == 4
    res = handle_tool_call(
        "match_codeowners",
        {"codeowners": "* @owner", "paths": ["x.py"]},
    )
    assert res["owned_count"] == 1


def test_cli_list_tools_and_tool_exec(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--list-tools"]) == 0
    spec_out = json.loads(capsys.readouterr().out)
    assert spec_out["plugin_id"] == PLUGIN_ID

    assert main(
        [
            "--tool",
            "audit_orphan_paths",
            "--args",
            json.dumps({"codeowners": "/src/ @eng", "repo_paths": ["src/a.py", "ops/b.py"]}),
        ]
    ) == 0
    audit_out = json.loads(capsys.readouterr().out)
    assert audit_out["orphan_count"] == 1
