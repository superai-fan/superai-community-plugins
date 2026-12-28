"""Unit tests for mobile-offline-ux."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_offline_screen_specs,
    generate_ux_copy_pack,
    handle_tool_call,
    main,
    render_offline_spec_html,
    score_offline_readiness,
)


def _polished_screen() -> dict:
    return {
        "id": "inbox",
        "name": "Inbox",
        "tier": "core",
        "writable": True,
        "has_offline_banner": True,
        "has_cached_read": True,
        "has_pending_queue": True,
        "shows_last_synced": True,
        "has_manual_retry": True,
        "conflict_strategy": "prompt_user",
        "allows_destructive_offline": False,
    }


def test_audit_offline_screen_specs_pass() -> None:
    res = audit_offline_screen_specs([_polished_screen()])
    assert res["plugin_id"] == PLUGIN_ID
    assert res["status"] == "pass"
    assert res["findings"] == []


def test_audit_offline_screen_specs_flags_gaps_and_destructive() -> None:
    bad = {
        "id": "billing",
        "name": "Billing",
        "tier": "core",
        "writable": True,
        "has_offline_banner": False,
        "has_cached_read": False,
        "has_pending_queue": False,
        "shows_last_synced": False,
        "has_manual_retry": False,
        "conflict_strategy": "none",
        "allows_destructive_offline": True,
    }
    res = audit_offline_screen_specs([bad])
    assert res["status"] == "fail"
    codes = {f["code"] for f in res["findings"]}
    assert {"OUX-001", "OUX-002", "OUX-004", "OUX-005", "OUX-006", "OUX-007"}.issubset(codes)


def test_score_offline_readiness_l4_and_l0() -> None:
    high = score_offline_readiness([_polished_screen()])
    assert high["maturity_tier"] == "L4"
    assert high["readiness_score"] == 100

    empty = score_offline_readiness([])
    assert empty["maturity_tier"] == "L0"
    assert empty["readiness_score"] == 0


def test_generate_ux_copy_pack_bilingual() -> None:
    pack = generate_ux_copy_pack(app_name="SuperAI", pending_count_placeholder="{n}")
    assert "SuperAI" in pack["states"]["offline_banner"]["en"]
    assert "{n}" in pack["states"]["pending_queue"]["zh"]
    assert "conflict_prompt" in pack["states"]


def test_render_offline_spec_html_zero_cdn_and_escaped() -> None:
    sc = _polished_screen()
    sc["name"] = "Orders <Beta>"
    out = render_offline_spec_html([sc], title="Board <QA>")
    doc = out["html"]
    assert "<script" not in doc.lower()
    assert "Orders &lt;Beta&gt;" in doc
    assert "Board &lt;QA&gt;" in doc
    assert out["maturity_tier"] == "L4"


def test_validation_errors() -> None:
    with pytest.raises(ValueError):
        audit_offline_screen_specs([{"id": "x", "conflict_strategy": "chaos"}])
    with pytest.raises(ValueError):
        audit_offline_screen_specs([{"name": "no-id"}])


def test_audit_cached_read_without_synced_timestamp() -> None:
    sc = _polished_screen()
    sc["shows_last_synced"] = False
    res = audit_offline_screen_specs([sc])
    assert any(f["code"] == "OUX-003" for f in res["findings"])


def test_dispatch_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert len(TOOL_SPEC) == 4
    with pytest.raises(ValueError):
        handle_tool_call("missing", {})
    out = handle_tool_call("score_offline_readiness", {"screens": [_polished_screen()]})
    assert out["maturity_tier"] == "L4"

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
