"""Unit tests for qr-vcard-wifi-gen."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_calendar_qr_payload,
    build_vcard_payload,
    build_wifi_qr_payload,
    handle_tool_call,
    render_svg_matrix_preview,
)
from src.qr_vcard_wifi_gen import main


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-qr-vcard-wifi-gen"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "build_vcard_payload",
        "build_wifi_qr_payload",
        "build_calendar_qr_payload",
        "render_svg_matrix_preview",
    }


def test_build_vcard_payload_escaping_and_svg() -> None:
    out = build_vcard_payload(
        full_name="Ada Lovelace",
        org="Labs; Analytical, Engine",
        title="Lead Engineer",
        phone="+1-555-0100",
        email="ada@example.test",
        url="https://app.example.com",
        note="Line1\nLine2",
    )
    assert out["format"] == "vcard-4.0"
    assert "BEGIN:VCARD" in out["payload"]
    assert "VERSION:4.0" in out["payload"]
    assert r"ORG:Labs\; Analytical\, Engine" in out["payload"]
    assert r"NOTE:Line1\nLine2" in out["payload"]
    assert "TEL;VALUE=uri:tel:+1-555-0100" in out["payload"]
    assert "<svg" in out["preview"]["svg"]


def test_build_wifi_qr_payload_escaping_and_warnings() -> None:
    wpa = build_wifi_qr_payload(ssid="Lab:Guest;Net", auth_type="WPA2", passphrase="demo-pass;value", hidden=True)
    assert wpa["payload"].startswith("WIFI:T:WPA2;")
    assert r"S:Lab\:Guest\;Net" in wpa["payload"]
    assert r"P:demo-pass\;value" in wpa["payload"]
    assert "H:true;;" in wpa["payload"]

    wep = build_wifi_qr_payload(ssid="Legacy", auth_type="WEP", passphrase="abcde")
    assert any("WEP" in w for w in wep["warnings"])

    open_net = build_wifi_qr_payload(ssid="Cafe", auth_type="nopass")
    assert "P:" not in open_net["payload"]
    assert any("Open Wi-Fi" in w for w in open_net["warnings"])


def test_build_wifi_qr_validation_errors() -> None:
    with pytest.raises(ValueError, match="32 UTF-8 bytes"):
        build_wifi_qr_payload(ssid="X" * 33, auth_type="nopass")
    with pytest.raises(ValueError, match="must not include a passphrase"):
        build_wifi_qr_payload(ssid="OpenNet", auth_type="nopass", passphrase="oops")


def test_build_calendar_qr_payload_and_duration() -> None:
    cal = build_calendar_qr_payload(
        summary="Ops Sync, Q2",
        start_iso="2026-06-15T09:00:00Z",
        end_iso="2026-06-15T10:30:00Z",
        location="Room 42",
    )
    assert cal["format"] == "ical-vevent"
    assert cal["duration_minutes"] == 90
    assert "DTSTART:20260615T090000Z" in cal["payload"]
    assert "DTEND:20260615T103000Z" in cal["payload"]
    assert r"SUMMARY:Ops Sync\, Q2" in cal["payload"]


def test_build_calendar_qr_rejects_bad_window() -> None:
    with pytest.raises(ValueError, match="strictly after"):
        build_calendar_qr_payload("Bad", "2026-06-15T10:00:00Z", "2026-06-15T09:00:00Z")


def test_render_svg_matrix_preview_deterministic() -> None:
    a = render_svg_matrix_preview("hello-offline-qr", module_size=6, quiet_zone=2)
    b = render_svg_matrix_preview("hello-offline-qr", module_size=6, quiet_zone=2)
    assert a["svg"] == b["svg"]
    assert a["sha256"] == b["sha256"]
    assert a["matrix_size"] == 21
    assert "<script" not in a["svg"]
    assert "href=" not in a["svg"]
    assert 'xmlns="http://www.w3.org/2000/svg"' in a["svg"]


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("render_svg_matrix_preview", {"payload": "test"})
    assert res["payload_bytes"] == 4
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})

    rc = main(["--list-tools"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
