"""Tests for monorepo-arch-kit plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import monorepo_arch_kit as mod

EXPECTED_MANIFEST_KEYS = {
    "id",
    "slug",
    "name_en",
    "name_zh",
    "version",
    "category",
    "execution_mode",
    "compat",
    "license",
    "intent_tags",
    "summary_en",
    "summary_zh",
    "homepage",
    "zero_trust_verified",
}


def test_manifest_and_skill_md() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-monorepo-arch-kit"
    assert manifest["category"] == "技能包"
    assert manifest["execution_mode"] == "skill_md"
    assert manifest["compat"] == ["superai", "mcp", "dsh", "skill_md"]
    assert 6 <= len(manifest["intent_tags"]) <= 10
    assert manifest["zero_trust_verified"] is True

    skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    assert skill.startswith("---\n")
    assert "name: monorepo-arch-kit" in skill
    assert "CODEOWNERS" in skill and "blast radius" in skill.lower()


def test_audit_codeowners() -> None:
    res = mod.audit_codeowners(
        rules=["* @fallback", "packages/billing/ @billing", "packages/billing/ @dup"],
        packages=["packages/billing/", "packages/auth/"],
    )
    assert res["coverage_pct"] == 100.0
    assert res["wildcard_only"] == ["packages/auth/"]
    assert res["duplicate_patterns"] == ["packages/billing/"]

    gap = mod.audit_codeowners(["packages/billing/ @billing"], ["packages/billing/", "packages/core/"])
    assert gap["unowned"] == ["packages/core/"]


def test_check_layer_boundaries() -> None:
    layers = {"app-web": "app", "feat-auth": "feature", "shared-ui": "shared"}
    ok = mod.check_layer_boundaries(layers, {"app-web": ["feat-auth"], "feat-auth": ["shared-ui"], "shared-ui": []})
    assert ok["valid"] is True

    bad = mod.check_layer_boundaries(layers, {"shared-ui": ["app-web"]})
    assert bad["valid"] is False
    assert bad["violation_count"] == 1


def test_compute_blast_radius() -> None:
    graph = {"app-web": ["feat-auth"], "app-mobile": ["feat-auth"], "feat-auth": ["shared-core"], "shared-core": []}
    res = mod.compute_blast_radius(["shared-core"], graph)
    assert res["affected_count"] == 4
    assert res["risk_level"] == "critical"


def test_audit_affected_ci() -> None:
    good = mod.audit_affected_ci({
        "uses_affected_filter": True,
        "remote_or_local_cache": True,
        "full_run_on_root_change": True,
        "concurrency_cancel_in_progress": True,
        "max_parallel": 6,
    })
    assert good["healthy"] is True
    assert good["score"] == 100

    bad = mod.audit_affected_ci({})
    assert bad["healthy"] is False
    assert len(bad["issues"]) == 5


def test_render_boundary_report_envelope() -> None:
    out = mod.handle_tool(
        "render_boundary_report",
        {
            "repo": "acme-mono",
            "packages": ["app-web", "shared-core"],
            "rules": ["app-web @web"],
            "pkg_layers": {"app-web": "app", "shared-core": "shared"},
            "graph": {"app-web": ["shared-core"], "shared-core": []},
            "changed": ["shared-core"],
            "ci_config": {"uses_affected_filter": True, "max_parallel": 4},
        },
    )
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["tool"] == "render_boundary_report"
    assert "# Monorepo Architecture Report: `acme-mono`" in out["result"]["markdown"]


def test_error_handling() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("audit_codeowners", {"rules": "bad", "packages": []})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "compute_blast_radius", "--args", json.dumps({"changed": ["lib"], "graph": {"app": ["lib"], "lib": []}})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["affected_count"] == 2
