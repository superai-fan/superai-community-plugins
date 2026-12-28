"""Unit tests for git_mailmap_lint."""

from __future__ import annotations

import json
import pytest

from src.git_mailmap_lint import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_existing_mailmap,
    detect_duplicate_identities,
    generate_mailmap_rules,
    handle_tool_call,
    main,
    render_authors_md,
)

COMMITS = [
    {"name": "Alice Smith", "email": "alice@example.test"},
    {"name": "Alice Smith", "email": "alice@example.test"},
    {"name": "alice smith", "email": "a.smith@example.test"},
    {"name": "Bob Lee", "email": "bob@example.test"},
    {"name": "dependabot[bot]", "email": "bot@example.test"},
]


def test_detect_duplicate_identities_clusters_aliases() -> None:
    res = detect_duplicate_identities(COMMITS)
    assert res["raw_identity_count"] == 4
    assert res["canonical_count"] == 3
    assert res["duplicate_cluster_count"] == 1
    dup = res["duplicates"][0]
    assert dup["canonical_name"] == "Alice Smith"
    assert dup["total_commits"] == 3


def test_generate_mailmap_rules() -> None:
    res = generate_mailmap_rules(COMMITS)
    assert res["rule_count"] == 1
    assert "Alice Smith <alice@example.test>" in res["mailmap"]
    assert "a.smith@example.test" in res["mailmap"]


def test_audit_existing_mailmap_valid_and_invalid() -> None:
    ok = audit_existing_mailmap("# Header\nAlice Smith <alice@example.test> <old@example.test>\n")
    assert ok["passed"] is True
    assert ok["valid_rule_count"] == 1

    bad = audit_existing_mailmap(
        "not a valid line\n"
        "Alice <alice@example.test> <old@example.test>\n"
        "Alice <alice@example.test> <old@example.test>\n"
    )
    assert bad["passed"] is False
    assert bad["error_count"] == 1
    assert bad["warning_count"] == 1


def test_render_authors_md_excludes_bots() -> None:
    res = render_authors_md(COMMITS, exclude_bots=True, title="Project Authors")
    assert res["contributor_count"] == 2
    assert res["excluded_bots"] == 1
    assert "# Project Authors" in res["markdown"]
    assert "dependabot" not in res["markdown"]


def test_render_authors_md_includes_bots() -> None:
    res = render_authors_md(COMMITS, exclude_bots=False)
    assert res["contributor_count"] == 3
    assert "dependabot" in res["markdown"]


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        detect_duplicate_identities([])
    with pytest.raises(ValueError):
        detect_duplicate_identities([{"name": "Only Name"}])
    with pytest.raises(ValueError):
        handle_tool_call("unknown_tool", {})


def test_no_duplicates_yields_empty_mailmap() -> None:
    res = generate_mailmap_rules([{"name": "Solo", "email": "solo@example.test"}])
    assert res["rule_count"] == 0
    assert res["mailmap"] == ""


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert PLUGIN_ID == "superai-git-mailmap-lint"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("detect_duplicate_identities", {"commits": COMMITS})
    assert out["duplicate_cluster_count"] == 1

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
