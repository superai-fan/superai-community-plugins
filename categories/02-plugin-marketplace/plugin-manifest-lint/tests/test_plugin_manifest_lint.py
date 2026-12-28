"""Tests for superai-plugin-manifest-lint."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import plugin_manifest_lint as mod  # noqa: E402


def _valid_manifest() -> dict:
    return json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))


def test_self_manifest_passes_lint() -> None:
    manifest = _valid_manifest()
    res = mod.lint_manifest(manifest)
    assert res["valid"] is True
    assert res["error_count"] == 0
    assert res["bilingual"]["score"] == 100
    assert res["license_check"]["allowed"] is True


def test_detects_extra_and_missing_keys() -> None:
    bad = _valid_manifest()
    del bad["summary_zh"]
    bad["unexpected"] = True
    res = mod.lint_manifest(bad)
    assert res["valid"] is False
    assert any("Missing required keys" in e for e in res["errors"])
    assert any("Unexpected extra keys" in e for e in res["errors"])


def test_detects_invalid_category_homepage_and_compat() -> None:
    bad = _valid_manifest()
    bad["category"] = "UnknownCat"
    bad["homepage"] = "https://example.org/wrong"
    bad["compat"] = ["mcp"]
    bad["id"] = "superai-mismatch"
    res = mod.lint_manifest(bad)
    assert res["valid"] is False
    assert res["error_count"] >= 4


def test_spdx_license_gate() -> None:
    assert mod.check_license("MIT")["allowed"] is True
    assert mod.check_license("Apache-2.0")["allowed"] is True
    assert mod.check_license("GPL-3.0-only")["allowed"] is False
    assert mod.check_license("AGPL-3.0-only")["classification"] == "strong_copyleft"
    assert mod.check_license("MPL-2.0")["allowed"] is False
    assert mod.check_license("MPL-2.0", allow_weak_copyleft=True)["allowed"] is True
    assert mod.check_license("GPL-3.0-only OR MIT")["allowed"] is True
    assert mod.check_license("MIT AND GPL-3.0-only")["allowed"] is False


def test_bilingual_scorer_partial() -> None:
    partial = {
        "name_en": "Only English",
        "name_zh": "Only English",
        "summary_en": "Short desc",
        "summary_zh": "太短了",
        "intent_tags": ["english"],
    }
    score = mod.score_bilingual(partial)
    assert score["score"] < 50
    assert len(score["suggestions"]) >= 3


def test_handle_tool_and_errors() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("lint_manifest", {"manifest": "bad"})["ok"] is False
    ok = mod.handle_tool("check_license", {"spdx": "BSD-3-Clause"})
    assert ok["ok"] is True and ok["result"]["allowed"] is True


def test_cli_list_and_lint(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == "superai-plugin-manifest-lint"
    assert len(listed["tools"]) == 3

    rc = mod.main(["--tool", "lint_manifest", "--args", json.dumps({"manifest": _valid_manifest()})])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["result"]["valid"] is True
