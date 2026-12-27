"""Tests for adr-arch-skill plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import adr_arch_skill as mod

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
    assert manifest["id"] == mod.PLUGIN_ID == "superai-adr-arch-skill"
    assert manifest["category"] == "技能包"
    assert manifest["execution_mode"] == "skill_md"
    assert manifest["compat"] == ["superai", "mcp", "dsh", "skill_md"]
    assert 6 <= len(manifest["intent_tags"]) <= 10
    assert manifest["zero_trust_verified"] is True

    skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    assert skill.startswith("---\n")
    assert "name: adr-arch-skill" in skill
    assert "MADR" in skill and "Nygard" in skill


def test_create_adr_madr_auto_numbering() -> None:
    created = mod.create_adr(
        title="Adopt SQLite WAL mode",
        existing_ids=["ADR-0001", "ADR-0004"],
        adr_date="2026-12-10",
        drivers=["Read latency", "Durability"],
        options=[
            {"name": "WAL mode", "scores": {"Read latency": "High", "Durability": "High"}},
            {"name": "Rollback", "scores": {"Read latency": "Low", "Durability": "High"}},
        ],
    )
    assert created["adr_id"] == "ADR-0005"
    assert created["filename"] == "adr-0005-adopt-sqlite-wal-mode.md"
    assert "### Trade-off Matrix" in created["markdown"]


def test_create_and_validate_nygard_adr() -> None:
    created = mod.create_adr(title="Use UTC everywhere", template="nygard", number=2, adr_date="2026-12-01")
    check = mod.validate_adr(created["markdown"], template="auto")
    assert check["template_detected"] == "nygard"
    assert check["valid"] is True
    assert check["score"] == 100


def test_validate_adr_detects_missing_sections_and_tbd_matrix() -> None:
    doc = (
        "---\nid: ADR-0003\nstatus: bogus\ndate: bad-date\n---\n\n"
        "# ADR-0009: Incomplete\n\n## Decision Drivers\n- Speed\n\n"
        "### Trade-off Matrix\n| Option | Speed | Cost |\n| --- | --- | --- |\n"
        "| A | High | TBD |\n| B | Low | Low |\n"
    )
    res = mod.validate_adr(doc, template="madr")
    assert res["valid"] is False
    assert "invalid_status:bogus" in res["issues"]
    assert "invalid_or_missing_date" in res["issues"]
    assert "id_mismatch:ADR-0003_vs_ADR-0009" in res["issues"]
    assert "tradeoff_matrix_has_1_tbd_cells" in res["issues"]


def test_transition_status_lifecycle_and_superseded() -> None:
    base = mod.create_adr(title="Store blobs locally", number=1, status="proposed", adr_date="2026-12-01")["markdown"]
    accepted = mod.transition_status(base, "accepted", transition_date="2026-12-02", note="Team approved")
    assert accepted["new_status"] == "accepted"
    assert "status: accepted" in accepted["markdown"]

    sup = mod.transition_status(
        accepted["markdown"],
        "superseded",
        transition_date="2026-12-10",
        superseded_by="ADR-0002",
        note="Moved to object store",
    )
    assert sup["superseded_by"] == "ADR-0002"
    assert "**Superseded By:** ADR-0002" in sup["markdown"]

    invalid = mod.handle_tool("transition_status", {"content": sup["markdown"], "new_status": "accepted"})
    assert invalid["ok"] is False


def test_analyze_graph_healthy_and_faulty() -> None:
    a1 = mod.create_adr(title="First", number=1, status="proposed", adr_date="2026-12-01")["markdown"]
    a1 = mod.transition_status(a1, "accepted", transition_date="2026-12-02")["markdown"]
    a1 = mod.transition_status(a1, "superseded", transition_date="2026-12-05", superseded_by="ADR-0002")["markdown"]
    a2 = mod.create_adr(title="Second", number=2, status="accepted", adr_date="2026-12-05", supersedes=["ADR-0001"])["markdown"]

    healthy = mod.analyze_graph([a1, a2])
    assert healthy["healthy"] is True
    assert healthy["active_resolution"]["ADR-0001"] == "ADR-0002"

    faulty = mod.analyze_graph([
        {"id": "ADR-0001", "status": "superseded", "superseded_by": "ADR-0002", "supersedes": ["ADR-0002"]},
        {"id": "ADR-0002", "status": "accepted", "supersedes": ["ADR-0001"], "related": ["ADR-0099"]},
    ])
    assert faulty["healthy"] is False
    assert len(faulty["cycles"]) == 1
    assert any(b["target"] == "ADR-0099" for b in faulty["broken_links"])


def test_render_index_table_and_changelog() -> None:
    a1 = mod.create_adr(title="Adopt JSON schema", number=1, status="accepted", adr_date="2026-12-01")["markdown"]
    a2 = mod.create_adr(title="Use YAML config", number=2, status="proposed", adr_date="2026-12-04")["markdown"]
    out = mod.handle_tool("render_index", {"adrs": [a2, a1], "title": "Core Platform ADRs"})
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["tool"] == "render_index"
    res = out["result"]
    assert res["total"] == 2
    assert res["status_counts"]["accepted"] == 1
    assert res["status_counts"]["proposed"] == 1
    assert "# Core Platform ADRs" in res["markdown"]
    assert "| `ADR-0001` | Adopt JSON schema |" in res["markdown"]


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("create_adr", {"title": ""})["ok"] is False
    assert mod.handle_tool("validate_adr", {"content": ""})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "create_adr", "--args", json.dumps({"title": "Enable tracing", "number": 7})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["adr_id"] == "ADR-0007"
