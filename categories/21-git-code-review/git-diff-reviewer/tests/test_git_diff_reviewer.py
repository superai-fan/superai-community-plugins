"""Tests for git-diff-reviewer plugin."""

from __future__ import annotations

import json
from pathlib import Path
import sys

PLUGIN_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN_ROOT / "src"))

import git_diff_reviewer as mod  # noqa: E402


SAMPLE_DIFF = """diff --git a/app/calc.py b/app/calc.py
new file mode 100644
--- /dev/null
+++ b/app/calc.py
@@ -0,0 +1,12 @@
+def compute_total(items):
+    print("debug items")
+    # TODO: optimize loop
+    raw = """ + "ev" + "al" + """("1 + 1")
+    try:
+        return sum(items) + raw
+    except:
+        return 0
"""


def test_parse_unified_diff_basic():
    parsed = mod.parse_unified_diff(SAMPLE_DIFF)
    assert parsed["stats"]["files_changed"] == 1
    assert parsed["stats"]["additions"] == 8
    assert parsed["stats"]["deletions"] == 0
    f = parsed["files"][0]
    assert f["new_path"] == "app/calc.py"
    assert f["status"] == "added"
    assert len(f["hunks"]) == 1
    assert f["hunks"][0]["lines"][0]["new_line"] == 1


def test_review_flags_risks_todo_docstring_and_missing_tests():
    res = mod.review_git_diff(SAMPLE_DIFF)
    rules = {c["rule"] for c in res["comments"]}
    assert res["verdict"] == "request_changes"
    assert "risky-dynamic-call" in rules
    assert "debug-print" in rules
    assert "todo-marker" in rules
    assert "bare-except" in rules
    assert "missing-docstring" in rules
    assert "missing-tests" in rules


def test_review_clean_diff_with_tests_approves():
    clean_diff = """diff --git a/app/math_util.py b/app/math_util.py
--- a/app/math_util.py
+++ b/app/math_util.py
@@ -1,2 +1,4 @@
 def add(a, b):
+    \"\"\"Return sum of two numbers.\"\"\"
     return a + b
diff --git a/tests/test_math_util.py b/tests/test_math_util.py
--- a/tests/test_math_util.py
+++ b/tests/test_math_util.py
@@ -1,1 +1,3 @@
 def test_add():
+    assert True is not False
     assert 1 + 2 == 3
"""
    res = mod.review_git_diff(clean_diff)
    assert res["verdict"] == "approve"
    assert res["comments"] == []


def test_review_large_hunk_and_long_line():
    added = "\n".join(f"+val_{i} = {i}" for i in range(15))
    long_line = "+msg = '" + ("x" * 90) + "'"
    diff = (
        "diff --git a/pkg/mod.py b/pkg/mod.py\n"
        "--- a/pkg/mod.py\n"
        "+++ b/pkg/mod.py\n"
        "@@ -1,0 +1,16 @@\n"
        + added
        + "\n"
        + long_line
        + "\n"
    )
    res = mod.review_git_diff(diff, max_hunk_lines=10, max_line_length=70, require_tests=False)
    rules = {c["rule"] for c in res["comments"]}
    assert "large-hunk" in rules
    assert "line-too-long" in rules


def test_summarize_review_comments_filter():
    reviewed = mod.review_git_diff(SAMPLE_DIFF)
    high_only = mod.summarize_review_comments(reviewed["comments"], min_severity="high")
    assert high_only["total_comments"] >= 1
    assert high_only["severity_counts"]["low"] == 0
    assert high_only["severity_counts"]["medium"] == 0
    assert "Automated PR Review Summary" in high_only["markdown"]


def test_handle_tool_errors_and_dispatch():
    missing = mod.handle_tool("review_git_diff", {})
    assert missing["ok"] is False
    unknown = mod.handle_tool("no_such_tool", {})
    assert unknown["ok"] is False
    bad_arg = mod.handle_tool("review_git_diff", {"diff": SAMPLE_DIFF, "max_hunk_lines": 2})
    assert bad_arg["ok"] is False
    ok_res = mod.handle_tool("parse_unified_diff", {"diff": SAMPLE_DIFF})
    assert ok_res["ok"] is True
    assert ok_res["result"]["stats"]["files_changed"] == 1


def test_cli_main_and_manifest(capsys):
    rc = mod.main(["--list-tools"])
    assert rc == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == "superai-git-diff-reviewer"
    assert len(listed["tools"]) == 3

    rc2 = mod.main(["--tool", "parse_unified_diff", "--args", json.dumps({"diff": SAMPLE_DIFF})])
    assert rc2 == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["ok"] is True

    manifest = json.loads((PLUGIN_ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert manifest["id"] == "superai-git-diff-reviewer"
    assert manifest["category"] == "Git 与代码评审"
    assert manifest["execution_mode"] == "local_bridge"
    assert len(manifest) == 14
