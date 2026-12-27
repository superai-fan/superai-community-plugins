"""Unit tests for digest-card-builder."""

from __future__ import annotations

import json

import pytest

from src.digest_card_builder import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_card_limits,
    build_card_ast,
    compile_card,
    compile_card_bundle,
    handle_tool_call,
    main,
)


def _sample_card() -> dict[str, object]:
    return build_card_ast(
        title="Weekly Reliability Digest",
        subtitle="Platform Engineering",
        theme="warning",
        summary="Two latency regressions were mitigated within SLA targets.",
        facts=[
            {"label": "Window", "value": "2026-W24"},
            {"label": "Availability", "value": "99.94%"},
        ],
        sections=[
            {
                "heading": "Key Highlights",
                "body": "Cache warm-up reduced p95 latency.",
                "bullets": ["Rolled out circuit breaker", "Added canary check"],
            }
        ],
        actions=[
            {"label": "Open Report", "url": "https://status.example.test/weekly/24", "style": "primary"},
            {"label": "Runbook", "url": "https://api.example.com/runbooks/latency"},
        ],
        footer="Digest Bot",
        timestamp="2026-06-15T09:00:00Z",
    )


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-digest-card-builder"
    assert [t["name"] for t in TOOL_SPEC] == [
        "build_card_ast",
        "compile_card",
        "compile_card_bundle",
        "audit_card_limits",
    ]


def test_build_card_ast_rejects_unsafe_url_and_bad_theme() -> None:
    with pytest.raises(ValueError, match="scheme"):
        build_card_ast(
            title="Bad Link",
            actions=[{"label": "Click", "url": "javascript:alert(1)"}],
        )
    with pytest.raises(ValueError, match="Unsupported theme"):
        build_card_ast(title="Bad Theme", theme="neon")


def test_compile_adaptive_card_structure() -> None:
    res = compile_card(_sample_card(), "adaptive_card")
    payload = res["payload"]
    assert res["truncated"] is False
    assert payload["type"] == "AdaptiveCard"
    assert payload["version"] == "1.5"
    assert len(payload["actions"]) == 2
    assert payload["actions"][0]["url"] == "https://status.example.test/weekly/24"


def test_compile_block_kit_and_feishu_and_dingtalk() -> None:
    card = _sample_card()
    block = compile_card(card, "block_kit")["payload"]
    assert block["blocks"][0]["type"] == "header"
    assert block["theme_color"] == "#D97706"

    feishu = compile_card(card, "feishu_card")["payload"]
    assert feishu["msg_type"] == "interactive"
    assert feishu["card"]["header"]["template"] == "orange"

    dingtalk = compile_card(card, "dingtalk_card")["payload"]
    assert dingtalk["msgtype"] == "actionCard"
    assert dingtalk["actionCard"]["btnOrientation"] == "1"


def test_compile_markdown_and_plain_text() -> None:
    card = _sample_card()
    md = compile_card(card, "markdown")["payload"]
    txt = compile_card(card, "plain_text")["payload"]
    assert "## [WARN] Weekly Reliability Digest" in md
    assert "[Open Report](https://status.example.test/weekly/24)" in md
    assert "[WARN] Weekly Reliability Digest" in txt
    assert "Availability: 99.94%" in txt


def test_truncation_enforced_for_strict_platform_and_override() -> None:
    long_card = build_card_ast(
        title="A" * 130,
        theme="critical",
        summary="B" * 900,
        facts=[{"label": f"K{i}", "value": f"V{i}"} for i in range(9)],
        actions=[{"label": f"Act{i}", "url": f"https://api.example.com/a/{i}"} for i in range(5)],
    )
    res = compile_card(long_card, "plain_text")
    assert res["truncated"] is True
    assert any(t.startswith("title:") for t in res["truncations"])
    assert any(t.startswith("facts_count:") for t in res["truncations"])
    assert any(t.startswith("actions_count:") for t in res["truncations"])

    tight = compile_card(_sample_card(), "markdown", max_chars=80)
    assert tight["truncated"] is True


def test_compile_card_bundle_and_audit_limits() -> None:
    card = _sample_card()
    bundle = compile_card_bundle(card)
    assert bundle["target_count"] == 6
    assert bundle["any_truncated"] is False

    audit = audit_card_limits(card)
    assert "feishu_card" in audit["compatible_targets"]
    assert audit["incompatible_targets"] == []

    oversized = build_card_ast(title="X" * 110, summary="Y" * 1200)
    audit2 = audit_card_limits(oversized)
    assert "plain_text" in audit2["incompatible_targets"]
    assert "dingtalk_card" in audit2["incompatible_targets"]


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    out = handle_tool_call("compile_card", {"card": _sample_card(), "target": "markdown"})
    assert out["ok"] is True
    assert out["result"]["target"] == "markdown"

    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("invalid_tool", {})
    with pytest.raises(ValueError, match="Unsupported target"):
        compile_card(_sample_card(), "unknown_fmt")

    rc = main(["--list-tools"])
    assert rc == 0
    spec = json.loads(capsys.readouterr().out)
    assert spec["plugin_id"] == PLUGIN_ID
    assert len(spec["tools"]) == 4
