"""Unit tests for webhook-schema-map."""

from __future__ import annotations

import json

import pytest

from src.webhook_schema_map import (
    PLUGIN_ID,
    TOOL_SPEC,
    apply_payload_mapping,
    batch_transform_events,
    handle_tool_call,
    infer_mapping_draft,
    lint_mapping_spec,
    main,
)


def _sample_rules() -> list[dict[str, object]]:
    return [
        {"source": "event.id", "target": "meta.id", "required": True},
        {"source": "event.type", "target": "kind", "transforms": ["strip", "upper"]},
        {"source": "event.tags", "target": "tags_csv", "transforms": ["join:,"]},
        {"source": "event.link", "target": "url", "transforms": ["safe_url"]},
        {"source": "event.missing", "target": "env", "default": "prod"},
    ]


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-webhook-schema-map"
    assert [t["name"] for t in TOOL_SPEC] == [
        "lint_mapping_spec",
        "apply_payload_mapping",
        "infer_mapping_draft",
        "batch_transform_events",
    ]


def test_lint_mapping_spec_valid_and_errors() -> None:
    ok = lint_mapping_spec(_sample_rules())
    assert ok["valid"] is True
    assert ok["unique_targets"] == 5

    bad = lint_mapping_spec(
        [
            {"source": "a", "target": "x", "transforms": ["magic_eval"]},
            {"source": "b", "target": "x"},
            {"source": "", "target": "y"},
        ]
    )
    assert bad["valid"] is False
    assert any("duplicate target" in e for e in bad["errors"])
    assert any("unknown transform" in e for e in bad["errors"])


def test_apply_payload_mapping_nested_and_transforms() -> None:
    payload = {
        "event": {
            "id": "evt-42",
            "type": "  deploy_ok ",
            "tags": ["api", "v2"],
            "link": "https://status.example.test/events/42",
        }
    }
    res = apply_payload_mapping(payload, _sample_rules())
    assert res["ok"] is True
    assert res["output"]["meta"]["id"] == "evt-42"
    assert res["output"]["kind"] == "DEPLOY_OK"
    assert res["output"]["tags_csv"] == "api,v2"
    assert res["output"]["env"] == "prod"
    assert res["defaults_used"] == ["env"]


def test_apply_payload_mapping_strict_and_unsafe_url() -> None:
    payload = {"event": {"link": "javascript:nope()"}}
    res = apply_payload_mapping(payload, _sample_rules(), strict=False)
    assert res["ok"] is False
    assert "meta.id" in res["missing_required"]
    assert any("Unsafe URL" in e for e in res["transform_errors"])

    with pytest.raises(ValueError, match="Strict mapping failed"):
        apply_payload_mapping(payload, _sample_rules(), strict=True)


def test_infer_mapping_draft_matches_normalized_keys() -> None:
    src = {"data": {"event_id": "e1", "status_url": "https://api.example.com/1"}}
    tgt = {"eventId": "", "statusUrl": "https://status.example.test/x", "extraField": ""}
    draft = infer_mapping_draft(src, tgt)
    assert draft["matched_count"] == 2
    assert draft["unmatched_targets"] == ["extraField"]
    url_rule = next(r for r in draft["draft_rules"] if r["target"] == "statusUrl")
    assert "safe_url" in url_rule["transforms"]


def test_batch_transform_events_counts_ok_and_failed() -> None:
    events = [
        {"event": {"id": "e1", "type": "ok"}},
        {"event": {"type": "missing_id"}},
    ]
    batch = batch_transform_events(events, [{"source": "event.id", "target": "id", "required": True}])
    assert batch["total_events"] == 2
    assert batch["succeeded_count"] == 1
    assert batch["failed_count"] == 1


def test_invalid_payload_type_rejected() -> None:
    with pytest.raises(ValueError, match="JSON object"):
        apply_payload_mapping("not-a-dict", [])  # type: ignore[arg-type]


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    out = handle_tool_call("lint_mapping_spec", {"rules": _sample_rules()})
    assert out["ok"] is True
    assert out["result"]["valid"] is True

    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("unknown", {})

    rc = main(["--list-tools"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
