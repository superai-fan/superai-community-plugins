"""Tests for fin-ledger-skill."""

from __future__ import annotations

import json
import pathlib

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main
from src.fin_ledger_skill import compute_event_hash

ROOT = pathlib.Path(__file__).resolve().parents[1]


def test_manifest_and_skill_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == PLUGIN_ID == "superai-fin-ledger-skill"
    assert manifest["execution_mode"] == "skill_md"
    assert manifest["compat"] == ["superai", "mcp", "dsh", "skill_md"]
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len(tags) == len({t.strip().lower() for t in tags})
    skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    assert skill.startswith("---") and "name: fin-ledger-skill" in skill
    assert len(TOOL_SPEC) == 5


def test_verify_trial_balance() -> None:
    good = handle_tool("verify_trial_balance", {
        "postings": [
            {"journal_id": "j1", "currency": "USD", "account": "cash", "amount_minor": 5000},
            {"journal_id": "j1", "currency": "USD", "account": "payable", "amount_minor": -5000},
        ]
    })
    assert good["ok"] is True and good["result"]["status"] == "READY"
    assert good["result"]["all_currencies_zero"] is True

    bad = handle_tool("verify_trial_balance", {
        "postings": [
            {"journal_id": "j1", "currency": "USD", "account": "cash", "amount_minor": 5000},
            {"journal_id": "j1", "currency": "USD", "account": "payable", "amount_minor": -4900},
        ]
    })
    assert bad["ok"] is True and bad["result"]["status"] == "BLOCKED"
    assert len(bad["result"]["unbalanced_journals"]) == 1


def test_audit_holds_and_captures() -> None:
    good = handle_tool("audit_holds_and_captures", {
        "holds": [{"hold_id": "h1", "authorized_minor": 1000, "captured_minor": 700, "released_minor": 300, "has_expiry_ttl": True}]
    })
    assert good["ok"] is True and good["result"]["status"] == "READY"
    assert good["result"]["remaining_held_minor"] == 0

    bad = handle_tool("audit_holds_and_captures", {
        "holds": [{"hold_id": "h2", "authorized_minor": 1000, "captured_minor": 900, "released_minor": 200}]
    })
    assert bad["ok"] is True and bad["result"]["status"] == "BLOCKED"


def test_audit_rounding_policy() -> None:
    res = handle_tool("audit_rounding_policy", {"total_minor": 100, "weights": [1, 1, 1], "mode": "ROUND_HALF_EVEN"})
    assert res["ok"] is True
    assert res["result"]["allocations_minor"] == [33, 33, 33]
    assert res["result"]["residual_minor"] == 1
    assert res["result"]["balanced_with_residual"] is True


def test_verify_audit_chain_valid_and_tampered() -> None:
    p0 = {"journal": "j1", "net": 0}
    h0 = compute_event_hash("0" * 64, p0)
    p1 = {"journal": "j2", "net": 0}
    h1 = compute_event_hash(h0, p1)
    good = handle_tool("verify_audit_chain", {
        "events": [{"prev_hash": "0" * 64, "hash": h0, "payload": p0}, {"prev_hash": h0, "hash": h1, "payload": p1}]
    })
    assert good["ok"] is True and good["result"]["chain_valid"] is True

    bad = handle_tool("verify_audit_chain", {
        "events": [{"prev_hash": "0" * 64, "hash": h0, "payload": p0}, {"prev_hash": h0, "hash": h1, "payload": {"journal": "j2", "net": 99}}]
    })
    assert bad["ok"] is True and bad["result"]["chain_valid"] is False


def test_render_fin_ledger_review() -> None:
    p0 = {"j": "1"}
    h0 = compute_event_hash("0" * 64, p0)
    rep = handle_tool("render_fin_ledger_review", {
        "ledger_name": "escrow-core",
        "postings": [{"journal_id": "j1", "currency": "USD", "account": "a", "amount_minor": 100}, {"journal_id": "j1", "currency": "USD", "account": "b", "amount_minor": -100}],
        "holds": [{"hold_id": "h1", "authorized_minor": 500, "captured_minor": 500, "released_minor": 0}],
        "events": [{"prev_hash": "0" * 64, "hash": h0, "payload": p0}],
    })
    assert rep["ok"] is True and rep["result"]["gate_status"] == "READY"
    assert "Overall Gate: READY" in rep["result"]["markdown"]


def test_error_handling() -> None:
    assert handle_tool("missing", {})["ok"] is False
    assert handle_tool("audit_rounding_policy", {"total_minor": 10, "weights": [1], "mode": "BAD"})["ok"] is False


def test_cli_entrypoints(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    args = json.dumps({"total_minor": 100, "weights": [1, 1, 1]})
    assert main(["--tool", "audit_rounding_policy", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True and out["result"]["residual_minor"] == 1
    assert main(["--tool", "audit_rounding_policy", "--args", "{bad"]) == 2
