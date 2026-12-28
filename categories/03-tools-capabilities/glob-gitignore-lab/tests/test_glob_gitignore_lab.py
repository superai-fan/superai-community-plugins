"""Tests for glob-gitignore-lab plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import glob_gitignore_lab as mod


def test_manifest_strict_v2() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-glob-gitignore-lab"
    assert manifest["category"] == "工具与能力"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["zero_trust_verified"] is True


def test_compile_gitignore_flags_and_trailing_space() -> None:
    rules = "# comment\n*.log   \n!keep.log\nbuild/\n/root.cfg\n"
    compiled = mod.compile_gitignore(rules)
    assert compiled["rule_count"] == 4
    assert any(w["rule"] == "trailing-space" for w in compiled["warnings"])
    by_pat = {r["pattern"]: r for r in compiled["rules"]}
    assert by_pat["keep.log"]["negated"] is True
    assert by_pat["build"]["dir_only"] is True
    assert by_pat["root.cfg"]["anchored"] is True


def test_match_paths_negation_and_doublestar() -> None:
    rules = "*.log\n!important.log\n**/cache/**\n/config.local\n"
    res = mod.match_paths(
        rules,
        ["app.log", "sub/debug.log", "important.log", "src/cache/a.bin", "config.local", "sub/config.local"],
    )
    by_path = {r["path"]: r["ignored"] for r in res["results"]}
    assert by_path["app.log"] is True
    assert by_path["sub/debug.log"] is True
    assert by_path["important.log"] is False
    assert by_path["src/cache/a.bin"] is True
    assert by_path["config.local"] is True
    assert by_path["sub/config.local"] is False


def test_explain_path_parent_dir_and_trace() -> None:
    rules = "build/\n!build/keep.txt\n"
    ev = mod.explain_path(rules, "build/keep.txt")
    assert ev["ignored"] is True
    assert ev["reason"] == "parent_directory_ignored"
    assert ev["ignored_parent"] == "build/"

    rules2 = "*.tmp\n!docs/*.tmp\n"
    ev2 = mod.explain_path(rules2, "docs/note.tmp")
    assert ev2["ignored"] is False
    assert ev2["reason"] == "negated_by_rule"
    assert len(ev2["trace"]) == 2


def test_dir_only_rule_does_not_match_file() -> None:
    res = mod.match_paths("dist/\n", ["dist", "dist/"])
    assert res["results"][0]["ignored"] is False
    assert res["results"][1]["ignored"] is True


def test_audit_rules_duplicates_shadowed_and_unreachable() -> None:
    rules = "*.log\n*.log\nbuild/\n!build/keep.txt\n*.tmp\n!*.tmp\n"
    audit = mod.audit_rules(rules, sample_paths=["a.log", "main.py"])
    rule_names = {f["rule"] for f in audit["findings"]}
    assert "duplicate-rule" in rule_names
    assert "unreachable-negation" in rule_names
    assert "shadowed-rule" in rule_names
    assert isinstance(audit["unused_lines_on_sample"], list)


def test_simplify_rules_deduplicates() -> None:
    rules = "# header\n\n\n*.log\n*.tmp\n*.log\n!*.tmp\n"
    simp = mod.simplify_rules(rules, keep_comments=True)
    assert simp["removed_lines"] >= 3
    lines = simp["simplified"].splitlines()
    assert lines.count("*.log") == 1
    assert "*.tmp" not in lines
    assert "!*.tmp" in lines


def test_error_handling_and_envelope() -> None:
    assert mod.handle_tool("match_paths", {"rules": "*.log", "paths": [""]})["ok"] is False
    assert mod.handle_tool("match_paths", {"rules": "*.log", "paths": "not-a-list"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    ok = mod.handle_tool("compile_gitignore", {"rules": "*.pyc\n"})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["tool"] == "compile_gitignore"


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"rules": "*.log\n", "paths": ["x.log", "x.py"]})
    assert mod.main(["--tool", "match_paths", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["ignored_count"] == 1
