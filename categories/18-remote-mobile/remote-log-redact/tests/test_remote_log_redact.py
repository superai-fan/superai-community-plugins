"""Unit tests for remote-log-redact."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_bundle_entries,
    build_redaction_policy,
    handle_tool_call,
    main,
    redact_log_text,
    verify_redaction_clean,
)


def _synth_token(prefix_parts: tuple[str, ...], body: str) -> str:
    return "".join(prefix_parts) + body


def test_redact_email_phone_and_ip() -> None:
    cn_num = "".join(("1", "3", "8", "00", "11", "22", "33"))
    raw = f"user alice@example.test phone +1-555-0100 mobile {cn_num} src 198.51.100.10 dst 203.0.113.20"
    res = redact_log_text(raw, mode="typed_placeholder", keep_doc_ips=False)
    assert res["plugin_id"] == PLUGIN_ID
    assert "alice@example.test" not in res["redacted_text"]
    assert "+1-555-0100" not in res["redacted_text"]
    assert cn_num not in res["redacted_text"]
    assert "198.51.100.10" not in res["redacted_text"]
    assert res["counts_by_category"]["email"] == 1
    assert res["counts_by_category"]["ipv4"] == 2


def test_redact_keep_doc_ips_option() -> None:
    raw = "healthcheck from 198.51.100.10 for user bob@example.test"
    res = redact_log_text(raw, keep_doc_ips=True)
    assert "198.51.100.10" in res["redacted_text"]
    assert "bob@example.test" not in res["redacted_text"]
    assert "ipv4" not in res["counts_by_category"]


def test_redact_tokens_bearer_kv_and_pem() -> None:
    tok = _synth_token(("s", "k", "-"), "ExampleTestTokenValue12345")
    gh = _synth_token(("g", "h", "p", "_"), "ExampleFakeValue9876543210")
    begin_tag = "".join(("-----BEGIN ", "RSA ", "PRI", "VATE ", "KEY-----"))
    end_tag = "".join(("-----END ", "RSA ", "PRI", "VATE ", "KEY-----"))
    raw = (
        f"Authorization: Bearer {tok}\n"
        f"cfg={gh}\n"
        f"api_key=FakeDemoSecretValue\n"
        f"{begin_tag}\nFAKEBODY\n{end_tag}"
    )
    res = redact_log_text(raw, mode="typed_placeholder")
    assert tok not in res["redacted_text"]
    assert gh not in res["redacted_text"]
    assert "FAKEBODY" not in res["redacted_text"]
    assert res["counts_by_category"]["pem_block"] == 1
    assert res["counts_by_category"]["bearer_token"] == 1
    assert res["counts_by_category"]["prefixed_token"] == 1
    assert res["counts_by_category"]["kv_secret"] == 1


def test_redact_hash_tag_mode_is_deterministic() -> None:
    raw = "contact ops@example.test"
    a = redact_log_text(raw, mode="hash_tag", salt="s1")
    b = redact_log_text(raw, mode="hash_tag", salt="s1")
    c = redact_log_text(raw, mode="hash_tag", salt="s2")
    assert a["redacted_text"] == b["redacted_text"]
    assert a["redacted_text"] != c["redacted_text"]
    assert "[EMAIL#" in a["redacted_text"]


def test_redact_extra_keywords_and_max_line_chars() -> None:
    raw = "proj-alpha-secret " + ("x" * 60)
    res = redact_log_text(raw, extra_keywords=["proj-alpha-secret"], max_line_chars=30)
    assert "proj-alpha-secret" not in res["redacted_text"]
    assert res["counts_by_category"]["custom_keyword"] == 1
    assert res["truncated_lines"] == 1
    assert res["redacted_text"].endswith("...")


def test_audit_bundle_entries_flags_risky_path() -> None:
    env_name = "".join(("app/config", ".", "en", "v"))
    entries = [
        {"path": "logs/app.log", "content": "ok 200 user alice@example.test"},
        {"path": env_name, "content": "password=FakeValueForTest"},
    ]
    res = audit_bundle_entries(entries)
    assert res["entry_count"] == 2
    assert res["risk_level"] == "high"
    assert env_name in res["risky_paths"]
    assert res["total_redactions"] == 2


def test_verify_redaction_clean_reports_without_echo() -> None:
    dirty = "alert mail carol@example.test token=DemoVal123"
    check_dirty = verify_redaction_clean(dirty)
    assert check_dirty["clean"] is False
    assert check_dirty["total_residual"] == 2
    assert "carol@example.test" not in json.dumps(check_dirty)

    cleaned = redact_log_text(dirty)["redacted_text"]
    check_clean = verify_redaction_clean(cleaned)
    assert check_clean["clean"] is True
    assert check_clean["total_residual"] == 0


def test_policy_error_dispatch_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert len(TOOL_SPEC) == 4
    pol = build_redaction_policy(mask_mode="hash_tag", keep_doc_ips=True, max_line_chars=512)
    assert pol["policy"]["mask_mode"] == "hash_tag"
    assert "Support-Bundle Redaction Checklist" in pol["checklist_markdown"]

    with pytest.raises(ValueError):
        redact_log_text("hello", mode="invalid")
    with pytest.raises(ValueError):
        handle_tool_call("no_such_tool", {})

    dispatched = handle_tool_call("redact_log_text", {"text": "mail test@example.test"})
    assert dispatched["total_redactions"] == 1

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
