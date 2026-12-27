"""Unit tests for code-owner-drift."""

from __future__ import annotations

import json
import pytest

from src.code_owner_drift import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_codeowners_drift,
    handle_tool_call,
    main,
    parse_codeowners,
    render_drift_report,
    resolve_file_owners,
)


SAMPLE_OWNERS = """
# Default owner
* @platform
/src/ @core
/src/ @core-v2
/deleted_dir/ @retired-team
/src/legacy/
"""

REPO_FILES = [
    "README.md",
    "src/app.py",
    "src/legacy/old.py",
]


def test_parse_codeowners_skips_comments_and_blanks():
    parsed = parse_codeowners(SAMPLE_OWNERS)
    assert parsed["rule_count"] == 5
    assert parsed["rules"][0]["pattern"] == "*"
    assert parsed["rules"][0]["owners"] == ["@platform"]


def test_resolve_file_owners_last_match_wins():
    res = resolve_file_owners(SAMPLE_OWNERS, ["README.md", "src/app.py", "src/legacy/old.py"])
    by_path = {r["path"]: r for r in res["results"]}
    assert by_path["README.md"]["owners"] == ["@platform"]
    assert by_path["src/app.py"]["owners"] == ["@core-v2"]
    assert by_path["src/legacy/old.py"]["owned"] is False


def test_audit_detects_dead_path_stale_team_shadowed_and_unowned():
    res = audit_codeowners_drift(
        SAMPLE_OWNERS,
        REPO_FILES,
        active_owners=["@platform", "@core-v2"],
    )
    assert res["passed"] is False
    rules = {f["rule"] for f in res["findings"]}
    assert "dead_path_pattern" in rules
    assert "stale_or_unknown_owner" in rules
    assert "shadowed_rule" in rules
    assert res["unowned_files"] == ["src/legacy/old.py"]


def test_audit_flags_negation_syntax_issue():
    res = audit_codeowners_drift("!/src/secret.py @sec", ["src/secret.py"])
    assert any(f["rule"] == "negation_unsupported" for f in res["findings"])


def test_audit_clean_codeowners_passes():
    text = "* @platform\n/src/ @core\n"
    res = audit_codeowners_drift(text, ["README.md", "src/app.py"], active_owners=["@platform", "@core"])
    assert res["passed"] is True
    assert res["ownership_coverage_pct"] == 100.0


def test_render_drift_report_markdown():
    rep = render_drift_report(SAMPLE_OWNERS, REPO_FILES, active_owners=["@platform", "@core-v2"], repo_name="demo")
    md = rep["markdown"]
    assert "# CODEOWNERS Drift Report: demo" in md
    assert "dead_path_pattern" in md
    assert "`src/legacy/old.py`" in md


def test_validation_errors():
    with pytest.raises(ValueError, match="must be a string"):
        parse_codeowners(123)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing_tool", {})


def test_handle_tool_call_and_cli_list_tools(capsys):
    res = handle_tool_call("resolve_file_owners", {"codeowners_text": "* @ops", "paths": ["a.py"]})
    assert res["owned_count"] == 1
    assert PLUGIN_ID == "superai-code-owner-drift"
    assert len(TOOL_SPEC) == 4
    code = main(["--list-tools"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert {t["name"] for t in payload["tools"]} == {
        "parse_codeowners",
        "audit_codeowners_drift",
        "resolve_file_owners",
        "render_drift_report",
    }
