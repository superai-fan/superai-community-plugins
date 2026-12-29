"""Unit tests for semver_release_mgr."""

from __future__ import annotations

import json
import pytest

from src.semver_release_mgr import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_release_checklist,
    extract_breaking_changes,
    handle_tool_call,
    main,
    parse_conventional_commits,
    plan_semver_release,
)


def test_parse_valid_and_invalid_commits() -> None:
    result = parse_conventional_commits(
        [
            "feat(api): add batch query endpoint (#101)",
            "fix(parser): handle empty footer\n\nCloses #102",
            "update readme quickly",
            "unknown(core): custom thing",
            "Merge branch 'main' into feature",
        ]
    )
    summary = result["summary"]
    assert summary["total"] == 5
    assert summary["valid"] == 2
    assert summary["invalid"] == 3
    assert summary["by_type"] == {"feat": 1, "fix": 1}
    assert summary["referenced_issues"] == ["#101", "#102"]


def test_parse_commit_objects_and_breaking_footer() -> None:
    result = parse_conventional_commits(
        [
            {
                "sha": "abc1234",
                "author": "alice",
                "subject": "feat(auth): switch to v2 tokens",
                "body": "Refactored token validator.\n\nBREAKING CHANGE: Legacy v1 tokens are removed. #205",
            }
        ]
    )
    commit = result["commits"][0]
    assert commit["valid"] is True
    assert commit["breaking"] is True
    assert commit["scope"] == "auth"
    assert "Legacy v1 tokens are removed" in commit["breaking_notes"][0]
    assert commit["issues"] == ["#205"]


def test_plan_semver_major_minor_patch_and_none() -> None:
    patch = plan_semver_release("1.2.3", ["fix: correct typo"])
    assert patch["next_version"] == "1.2.4"
    assert patch["bump"] == "patch"

    minor = plan_semver_release("1.2.3", ["feat(ui): add dark theme", "fix: small tweak"])
    assert minor["next_version"] == "1.3.0"
    assert minor["bump"] == "minor"

    major = plan_semver_release("1.2.3", ["feat(api)!: drop legacy endpoint"])
    assert major["next_version"] == "2.0.0"
    assert major["next_tag"] == "v2.0.0"
    assert major["bump"] == "major"

    noop = plan_semver_release("1.2.3", ["docs: refresh guide", "chore: tidy config"])
    assert noop["next_version"] == "1.2.3"
    assert noop["should_release"] is False


def test_plan_semver_zero_major_policy() -> None:
    res_minor = plan_semver_release(
        "0.4.2",
        ["feat(core)!: change config format"],
        treat_breaking_as_minor_in_zero=True,
    )
    assert res_minor["next_version"] == "0.5.0"
    assert res_minor["zero_major_mode"] is True

    res_major = plan_semver_release(
        "0.4.2",
        ["feat(core)!: change config format"],
        treat_breaking_as_minor_in_zero=False,
    )
    assert res_major["next_version"] == "1.0.0"

    res_feat = plan_semver_release("0.4.2", ["feat: small feature"])
    assert res_feat["next_version"] == "0.4.3"


def test_plan_semver_prerelease_and_graduation() -> None:
    first_alpha = plan_semver_release(
        "1.0.0",
        ["feat: new scheduler"],
        prerelease_channel="alpha",
    )
    assert first_alpha["next_version"] == "1.1.0-alpha.0"
    assert first_alpha["is_prerelease"] is True

    next_alpha = plan_semver_release(
        "1.1.0-alpha.0",
        ["fix: race condition"],
        prerelease_channel="alpha",
    )
    assert next_alpha["next_version"] == "1.1.0-alpha.1"

    beta = plan_semver_release(
        "1.1.0-alpha.1",
        ["fix: polish"],
        prerelease_channel="beta",
    )
    assert beta["next_version"] == "1.1.0-beta.0"

    grad = plan_semver_release(
        "1.1.0-beta.0",
        ["chore: prepare release"],
        graduate=True,
    )
    assert grad["next_version"] == "1.1.0"
    assert grad["is_prerelease"] is False
    assert grad["bump"] == "graduate"


def test_extract_breaking_changes_grouped_by_scope() -> None:
    res = extract_breaking_changes(
        [
            "feat(auth)!: remove legacy session header (#44)",
            "refactor(config): change default timeout\n\nBREAKING-CHANGE: Default timeout is now 15s.",
            "feat(ui): tweak button spacing",
        ]
    )
    assert res["has_breaking_changes"] is True
    assert res["total_breaking"] == 2
    assert res["impact_counts"]["high"] == 1
    assert res["impact_counts"]["medium"] == 1
    assert "auth" in res["by_scope"]
    assert "config" in res["by_scope"]


def test_build_release_checklist_markdown_and_risk() -> None:
    res = build_release_checklist(
        current_version="2.0.0",
        commits=[
            "feat(api)!: drop deprecated v1 endpoint (#300)",
            "fix(db): retry transient deadlock (#301)",
            "WIP commit",
        ],
        release_date="2026-12-26",
    )
    assert res["risk_level"] == "high"
    md = res["release_notes_markdown"]
    assert "## v3.0.0 (2026-12-26)" in md
    assert "### Breaking Changes" in md
    assert "### Bug Fixes" in md
    checklist_map = {item["id"]: item["status"] for item in res["checklist"]}
    assert checklist_map["version_bump"] == "ready"
    assert checklist_map["commit_hygiene"] == "attention"
    assert checklist_map["breaking_migration"] == "attention"


def test_invalid_inputs_and_error_handling() -> None:
    with pytest.raises(ValueError):
        plan_semver_release("not-a-semver", ["feat: x"])
    with pytest.raises(ValueError):
        plan_semver_release("1.0.0", ["feat: x"], prerelease_channel="bad channel!")
    with pytest.raises(ValueError):
        parse_conventional_commits("not-a-list")  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        handle_tool_call("nonexistent_tool", {})


def test_handle_tool_call_and_cli_list_tools(capsys: pytest.CaptureFixture[str]) -> None:
    assert PLUGIN_ID == "superai-semver-release-mgr"
    assert len(TOOL_SPEC) == 4
    dispatched = handle_tool_call(
        "plan_semver_release",
        {"current_version": "1.0.0", "commits": ["perf: speed up lookup"]},
    )
    assert dispatched["next_version"] == "1.0.1"

    code = main(["--list-tools"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
