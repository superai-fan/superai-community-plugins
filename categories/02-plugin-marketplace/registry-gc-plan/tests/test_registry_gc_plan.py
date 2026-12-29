"""Tests for registry-gc-plan plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import registry_gc_plan as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}

ARTIFACTS = [
    {"id": "p@1.0.0", "plugin": "p", "version": "1.0.0", "channel": "dev", "published_at": "2026-08-01", "size_bytes": 1000},
    {"id": "p@1.1.0", "plugin": "p", "version": "1.1.0", "channel": "stable", "published_at": "2026-09-01", "size_bytes": 1200},
    {"id": "p@1.2.0", "plugin": "p", "version": "1.2.0", "channel": "dev", "published_at": "2026-10-01", "size_bytes": 1500},
    {"id": "p@1.3.0", "plugin": "p", "version": "1.3.0", "channel": "dev", "published_at": "2026-12-20", "size_bytes": 1600},
]


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-registry-gc-plan"
    assert manifest["category"] == "插件市场与管理"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["zero_trust_verified"] is True


def test_plan_artifact_gc_rules() -> None:
    plan = mod.plan_artifact_gc(ARTIFACTS, as_of_date="2026-12-26", keep_last_n=1, min_age_days=30, protected_channels=["stable"])
    assert plan["keep_count"] == 2
    assert {k["id"] for k in plan["keep"]} == {"p@1.3.0", "p@1.1.0"}
    assert {d["id"] for d in plan["delete_candidates"]} == {"p@1.0.0", "p@1.2.0"}


def test_detect_orphan_blobs() -> None:
    res = mod.detect_orphan_blobs(
        [{"digest": "aaa", "size_bytes": 500}, {"digest": "bbb", "size_bytes": 1200}],
        referenced_digests=["aaa"],
    )
    assert res["orphan_count"] == 1
    assert res["orphan_bytes"] == 1200
    assert res["orphans"][0]["digest"] == "bbb"


def test_estimate_reclaimed_bytes() -> None:
    plan = mod.plan_artifact_gc(ARTIFACTS, as_of_date="2026-12-26", keep_last_n=1, min_age_days=30, protected_channels=["stable"])
    est = mod.estimate_reclaimed_bytes(plan["keep"], plan["delete_candidates"])
    assert est["reclaimed_bytes"] == 2500
    assert est["retained_bytes"] == 2800
    assert est["per_plugin_savings"][0]["plugin"] == "p"


def test_verify_gc_safety_guards() -> None:
    ok = mod.verify_gc_safety_guards(ARTIFACTS, ["p@1.0.0"], protected_channels=["stable"])
    assert ok["safe"] is True

    bad = mod.verify_gc_safety_guards(ARTIFACTS, ["p@1.3.0", "p@1.1.0", "p@1.0.0", "p@1.2.0"], protected_channels=["stable"], max_delete_ratio=0.5)
    assert bad["safe"] is False
    reasons = {v["reason"] for v in bad["violations"]}
    assert "cannot_delete_latest_release" in reasons
    assert "cannot_delete_protected_channel:stable" in reasons


def test_render_gc_plan_report() -> None:
    rep = mod.render_gc_plan_report(ARTIFACTS, as_of_date="2026-12-26", keep_last_n=1, min_age_days=30, title="GC Report")
    assert "# GC Report" in rep["markdown"]
    assert "Safety Guards: `PASS`" in rep["markdown"]


def test_error_handling_and_envelope() -> None:
    ok = mod.handle_tool("detect_orphan_blobs", {"stored_blobs": [], "referenced_digests": []})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["tool"] == "detect_orphan_blobs"

    assert mod.handle_tool("plan_artifact_gc", {"artifacts": ARTIFACTS, "as_of_date": "bad"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "detect_orphan_blobs", "--args", json.dumps({"stored_blobs": [{"digest": "x", "size_bytes": 10}], "referenced_digests": []})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["orphan_count"] == 1

    assert mod.main(["--tool", "detect_orphan_blobs", "--args", "{bad"]) == 2
