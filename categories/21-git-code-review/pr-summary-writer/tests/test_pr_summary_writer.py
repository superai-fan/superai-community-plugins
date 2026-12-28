"""Tests for pr-summary-writer plugin."""

from __future__ import annotations

import json
from pathlib import Path
import sys

PLUGIN_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN_ROOT / "src"))

import pr_summary_writer as mod  # noqa: E402


MULTI_LAYER_DIFF = """diff --git a/src/auth/guard.py b/src/auth/guard.py
--- a/src/auth/guard.py
+++ b/src/auth/guard.py
@@ -1,3 +1,5 @@
-def old_check(user):
+def verify_role(user, role):
+    \"\"\"Verify role access.\"\"\"
     return True
diff --git a/src/api/routes.py b/src/api/routes.py
--- a/src/api/routes.py
+++ b/src/api/routes.py
@@ -1,1 +1,4 @@
+class RoleHandler:
+    pass
diff --git a/migrations/001_roles.sql b/migrations/001_roles.sql
new file mode 100644
--- /dev/null
+++ b/migrations/001_roles.sql
@@ -0,0 +1,2 @@
+CREATE TABLE roles (id INT);
"""


def test_extract_diff_symbols():
    res = mod.extract_diff_symbols(MULTI_LAYER_DIFF)
    assert res["stats"]["files_changed"] == 3
    assert res["stats"]["modules_changed"] == 3
    auth_file = res["files"][0]
    assert "function:verify_role" in auth_file["symbols_added"]
    assert "function:old_check" in auth_file["symbols_removed"]
    api_file = res["files"][1]
    assert "class:RoleHandler" in api_file["symbols_added"]


def test_estimate_change_risk_high_for_auth_db_api():
    risk = mod.estimate_change_risk(MULTI_LAYER_DIFF)
    assert risk["risk_level"] in ("high", "critical")
    assert risk["risk_score"] >= 45
    layers = set(risk["blast_radius"]["layers"])
    assert {"auth-security", "api-interface", "database-schema"}.issubset(layers)


def test_estimate_change_risk_low_for_docs_only():
    docs_diff = (
        "diff --git a/docs/guide.md b/docs/guide.md\n"
        "--- a/docs/guide.md\n"
        "+++ b/docs/guide.md\n"
        "@@ -1,0 +1,2 @@\n"
        "+# Setup Guide\n"
        "+Follow the steps below.\n"
    )
    risk = mod.estimate_change_risk(docs_diff)
    assert risk["risk_level"] == "low"
    assert risk["risk_score"] <= 10


def test_generate_pr_description_markdown():
    out = mod.generate_pr_description(
        diff=MULTI_LAYER_DIFF,
        title="feat(auth): introduce RBAC roles",
        context="Adds role verification and migration.",
        issue_refs=["#101", "#102"],
    )
    md = out["markdown"]
    assert "# feat(auth): introduce RBAC roles" in md
    assert "## Summary" in md
    assert "## Changes by Module" in md
    assert "## Changed Symbols" in md
    assert "## Risk & Blast Radius" in md
    assert "## Reviewer Checklist" in md
    assert "## Test Plan" in md
    assert "#101, #102" in md
    assert any("Security" in item for item in out["checklist"])
    assert any("Migration" in item for item in out["checklist"])


def test_handle_tool_errors_and_dispatch():
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("extract_diff_symbols", {})["ok"] is False
    assert mod.handle_tool("estimate_change_risk", {"diff": 123})["ok"] is False
    ok = mod.handle_tool("generate_pr_description", {"diff": MULTI_LAYER_DIFF})
    assert ok["ok"] is True
    assert "risk" in ok["result"]


def test_cli_main_and_manifest(capsys):
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == "superai-pr-summary-writer"
    assert len(listed["tools"]) == 3

    rc = mod.main([
        "--tool",
        "estimate_change_risk",
        "--args",
        json.dumps({"diff": MULTI_LAYER_DIFF}),
    ])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["ok"] is True

    manifest = json.loads((PLUGIN_ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert manifest["id"] == "superai-pr-summary-writer"
    assert manifest["category"] == "Git 与代码评审"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert len(manifest) == 14
