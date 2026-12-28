"""Unit tests for pr-bot-summary."""

from __future__ import annotations

import json
import pytest

from src.pr_bot_summary import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_review_tour,
    estimate_review_effort,
    handle_tool_call,
    main,
    parse_unified_diff,
    render_pr_tour_comment,
)


SAMPLE_DIFF = """diff --git a/docs/guide.md b/docs/guide.md
--- a/docs/guide.md
+++ b/docs/guide.md
@@ -1,2 +1,4 @@
 # Guide
+line one
+line two
diff --git a/tests/test_auth.py b/tests/test_auth.py
--- a/tests/test_auth.py
+++ b/tests/test_auth.py
@@ -1,1 +1,3 @@
+def test_token():
+    assert 1 == 1
diff --git a/src/auth/token.py b/src/auth/token.py
--- a/src/auth/token.py
+++ b/src/auth/token.py
@@ -1,3 +1,5 @@
 def check():
-    return False
+    return True
diff --git a/migrations/001_init.sql b/migrations/001_init.sql
new file mode 100644
--- /dev/null
+++ b/migrations/001_init.sql
@@ -0,0 +1,2 @@
+CREATE TABLE users (id INT);
+CREATE INDEX idx_users ON users (id);
"""


def test_parse_unified_diff_counts_files_and_churn():
    parsed = parse_unified_diff(SAMPLE_DIFF)
    assert parsed["file_count"] == 4
    assert parsed["total_additions"] == 7
    assert parsed["total_deletions"] == 1
    mig = next(f for f in parsed["files"] if f["path"] == "migrations/001_init.sql")
    assert mig["status"] == "added"


def test_build_review_tour_orders_schema_before_core_tests_docs():
    tour = build_review_tour(diff_text=SAMPLE_DIFF)
    order = [item["layer"] for item in tour["tour"]]
    assert order == ["schema", "core", "tests", "docs"]
    core_item = next(item for item in tour["tour"] if item["layer"] == "core")
    assert "sensitive-domain" in core_item["risk_tags"]
    assert core_item["risk"] == "high"


def test_estimate_review_effort_warns_when_tests_missing():
    eff = estimate_review_effort(files=[{"path": "src/billing/calc.py", "additions": 100, "deletions": 20}])
    assert eff["missing_test_warning"] is True
    assert eff["estimated_minutes"] > 0


def test_estimate_review_effort_ok_when_tests_present():
    eff = estimate_review_effort(diff_text=SAMPLE_DIFF)
    assert eff["missing_test_warning"] is False
    assert eff["code_file_count"] == 2
    assert eff["test_file_count"] == 1


def test_render_pr_tour_comment_markdown():
    rep = render_pr_tour_comment(diff_text=SAMPLE_DIFF, pr_title="Auth Token Refresh")
    md = rep["markdown"]
    assert "# Auth Token Refresh" in md
    assert "Schema & Contracts" in md
    assert "migrations/001_init.sql" in md


def test_large_change_triggers_high_risk():
    tour = build_review_tour(files=[{"path": "src/engine.py", "additions": 300, "deletions": 50}])
    assert tour["tour"][0]["risk"] == "high"
    assert "large-change" in tour["tour"][0]["risk_tags"]


def test_validation_errors():
    with pytest.raises(ValueError, match="non-empty 'path'"):
        build_review_tour(files=[{"additions": 5}])
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("invalid_tool", {})


def test_handle_tool_call_and_cli_list_tools(capsys):
    res = handle_tool_call("parse_unified_diff", {"diff_text": SAMPLE_DIFF})
    assert res["file_count"] == 4
    assert PLUGIN_ID == "superai-pr-bot-summary"
    assert len(TOOL_SPEC) == 4
    code = main(["--list-tools"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert {t["name"] for t in payload["tools"]} == {
        "parse_unified_diff",
        "build_review_tour",
        "estimate_review_effort",
        "render_pr_tour_comment",
    }
