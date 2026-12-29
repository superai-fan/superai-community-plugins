"""Unit tests for webhook-payload-gen."""

from __future__ import annotations

import json

import pytest

from src.webhook_payload_gen import (
    PLUGIN_ID,
    TOOL_SPEC,
    generate_edge_case_variants,
    generate_fixture_batch,
    generate_webhook_fixture,
    handle_tool_call,
    list_event_catalog,
    main,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-webhook-payload-gen"
    assert [t["name"] for t in TOOL_SPEC] == [
        "list_event_catalog",
        "generate_webhook_fixture",
        "generate_fixture_batch",
        "generate_edge_case_variants",
    ]


def test_list_event_catalog() -> None:
    cat = list_event_catalog()
    assert cat["event_count"] == 6
    names = {e["event_type"] for e in cat["events"]}
    assert "order.paid" in names
    assert "alert.firing" in names


def test_generate_webhook_fixture_deterministic() -> None:
    f1 = generate_webhook_fixture("order.paid", seed=99, timestamp="2026-06-30T10:00:00Z")
    f2 = generate_webhook_fixture("order.paid", seed=99, timestamp="2026-06-30T10:00:00Z")
    assert f1 == f2
    assert f1["callback_url"] == "https://hooks.example.org/webhooks/inbox"
    assert f1["payload"]["data"]["customer_email"].endswith("@example.test")


def test_generate_fixture_overrides_and_all_domains() -> None:
    for ev in ("order.paid", "payment.refunded", "pr.merged", "deploy.completed", "alert.firing", "user.registered"):
        res = generate_webhook_fixture(ev, seed=7)
        for req in res["required_fields"]:
            assert req in res["payload"]["data"]
    ov = generate_webhook_fixture("deploy.completed", overrides={"environment": "canary"})
    assert ov["payload"]["data"]["environment"] == "canary"


def test_generate_fixture_batch_spaced() -> None:
    batch = generate_fixture_batch(event_types=["order.paid", "pr.merged"], count=4, step_seconds=60)
    assert batch["count"] == 4
    assert batch["fixtures"][0]["payload"]["timestamp"] == "2026-06-30T10:00:00Z"
    assert batch["fixtures"][1]["payload"]["timestamp"] == "2026-06-30T10:01:00Z"


def test_generate_edge_case_variants() -> None:
    res = generate_edge_case_variants("order.paid", seed=5)
    assert res["variant_count"] == 4
    kinds = {v["kind"] for v in res["variants"]}
    assert kinds == {"duplicate_delivery", "stale_timestamp", "out_of_order", "missing_required_field"}
    missing = next(v for v in res["variants"] if v["kind"] == "missing_required_field")
    assert missing["dropped_field"] not in missing["payload"]["data"]


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="Unsupported event_type"):
        generate_webhook_fixture("alien.invasion")
    with pytest.raises(ValueError, match="scheme"):
        generate_webhook_fixture("order.paid", callback_url="ftp://hooks.example.org/x")


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    out = handle_tool_call("list_event_catalog", {})
    assert out["ok"] is True
    assert out["result"]["event_count"] == 6

    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})

    rc = main(["--list-tools"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
