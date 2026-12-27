"""Tests for gdpr-dsr-tracker plugin."""

from __future__ import annotations

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main


EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract():
    m = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(m.keys()) == EXPECTED_KEYS
    assert m["id"] == PLUGIN_ID == "superai-gdpr-dsr-tracker"
    assert m["execution_mode"] == "cloud_mcp"
    assert m["category"] == "安全与权限"
    assert m["compat"] == ["superai", "mcp", "dsh"]
    assert m["license"] == "MIT"
    assert m["homepage"] == "https://superai.fan/plugins/gdpr-dsr-tracker"
    assert m["zero_trust_verified"] is True
    tags = m["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert all(len(t) <= 40 for t in tags)
    assert len(TOOL_SPEC) == 5


def test_evaluate_dsr_slas_states():
    res = handle_tool(
        "evaluate_dsr_slas",
        {
            "as_of": "2026-02-05",
            "requests": [
                {"id": "D1", "regime": "gdpr", "type": "erasure", "received_at": "2026-01-01", "status": "open"},
                {"id": "D2", "regime": "ccpa", "type": "access", "received_at": "2025-12-25", "status": "open"},
                {"id": "D3", "regime": "gdpr", "type": "portability", "received_at": "2026-01-01", "status": "closed", "completed_at": "2026-01-20"},
            ],
        },
    )
    assert res["ok"] is True
    c = res["result"]["counts"]
    assert c["breached"] == 1
    assert c["due_soon"] == 1
    assert c["completed_on_time"] == 1


def test_validate_extension():
    ok = handle_tool("validate_extension", {"regime": "gdpr", "requested_days": 30, "subject_notified": True, "reason": "Complex multi-region archive export."})
    assert ok["result"]["valid"] is True

    bad = handle_tool("validate_extension", {"regime": "ccpa", "requested_days": 90, "subject_notified": False, "reason": "busy"})
    assert bad["result"]["valid"] is False
    assert len(bad["result"]["issues"]) == 3


def test_verify_deletion_receipts():
    res = handle_tool(
        "verify_deletion_receipts",
        {
            "expected_systems": ["core-db", "search-idx", "crm"],
            "deadline": "2026-01-31",
            "receipts": [
                {"system": "core-db", "status": "deleted", "completed_at": "2026-01-20"},
                {"system": "search-idx", "status": "pending"},
            ],
        },
    )
    assert res["ok"] is True
    d = res["result"]
    assert d["complete"] is False
    assert d["missing_systems"] == ["crm"]
    assert d["failed_systems"] == [{"system": "search-idx", "status": "pending"}]


def test_compute_compliance_scorecard():
    res = handle_tool(
        "compute_compliance_scorecard",
        {
            "as_of": "2026-02-15",
            "requests": [
                {"id": "D1", "regime": "gdpr", "type": "access", "received_at": "2026-01-01", "status": "closed", "completed_at": "2026-01-15"},
                {"id": "D2", "regime": "gdpr", "type": "erasure", "received_at": "2026-01-01", "status": "open"},
            ],
        },
    )
    assert res["ok"] is True
    d = res["result"]
    assert d["score"] == 50.0
    assert d["breached_open"] == 1
    assert d["avg_completed_cycle_days"] == 14.0


def test_generate_dsr_queue_plan():
    res = handle_tool(
        "generate_dsr_queue_plan",
        {
            "as_of": "2026-02-05",
            "requests": [
                {"id": "later", "regime": "ccpa", "type": "access", "received_at": "2026-02-01", "status": "open"},
                {"id": "urgent", "regime": "gdpr", "type": "erasure", "received_at": "2026-01-01", "status": "open"},
            ],
        },
    )
    assert res["ok"] is True
    assert res["result"]["queue"][0]["id"] == "urgent"


def test_valid_extension_moves_deadline():
    res = handle_tool(
        "evaluate_dsr_slas",
        {
            "as_of": "2026-02-10",
            "requests": [
                {
                    "id": "EXT1", "regime": "gdpr", "type": "access", "received_at": "2026-01-01",
                    "status": "open", "extension_days": 30, "extension_notified": True,
                    "extension_reason": "Requires manual redaction across archives.",
                }
            ],
        },
    )
    assert res["result"]["items"][0]["sla_state"] == "on_track"
    assert res["result"]["items"][0]["extension_applied_days"] == 30


def test_error_handling_and_cli(capsys):
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("validate_extension", {"regime": "invalid", "requested_days": 10})["ok"] is False
    assert handle_tool("evaluate_dsr_slas", {"requests": [], "as_of": "bad"})["ok"] is False

    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5

    assert main(["--tool", "validate_extension", "--args", "{bad"]) == 1
    assert json.loads(capsys.readouterr().out)["ok"] is False

    assert main(["--tool", "validate_extension", "--args", '{"regime":"gdpr","requested_days":15,"subject_notified":true,"reason":"Valid high-volume archive request."}']) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["valid"] is True
