"""Unit tests for ble-gatt-profile."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    calculate_mtu_chunks,
    encode_property_bitmask,
    handle_tool_call,
    render_gatt_markdown,
    validate_gatt_profile,
)
from src.ble_gatt_profile import main


def _sample_profile() -> dict:
    return {
        "name": "EnvSensor-v1",
        "services": [
            {
                "name": "Battery",
                "uuid": "0x180F",
                "characteristics": [
                    {
                        "name": "BatteryLevel",
                        "uuid": "2A19",
                        "properties": ["read", "notify"],
                        "permissions": ["read_encrypted"],
                        "descriptors": ["0x2902"],
                        "max_length": 1,
                    }
                ],
            },
            {
                "name": "Telemetry",
                "uuid": "12345678-1234-5678-1234-56789abcdef0",
                "characteristics": [
                    {
                        "name": "SampleStream",
                        "uuid": "12345678-1234-5678-1234-56789abcdef1",
                        "properties": ["notify", "write_no_resp"],
                        "permissions": ["read_encrypted", "write_encrypted"],
                        "descriptors": ["cccd"],
                        "max_length": 244,
                    }
                ],
            },
        ],
    }


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-ble-gatt-profile"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "validate_gatt_profile",
        "encode_property_bitmask",
        "calculate_mtu_chunks",
        "render_gatt_markdown",
    }


def test_validate_gatt_profile_happy_path() -> None:
    report = validate_gatt_profile(_sample_profile())
    assert report["valid"] is True
    assert report["service_count"] == 2
    assert report["characteristic_count"] == 2
    assert report["services"][0]["standard_name"] == "Battery Service"
    assert report["warnings"] == []


def test_validate_gatt_profile_duplicates_and_cccd_warning() -> None:
    bad = {
        "name": "BadProfile",
        "services": [
            {
                "name": "SvcA",
                "uuid": "180F",
                "characteristics": [
                    {"name": "C1", "uuid": "bad-uuid", "properties": ["notify"]},
                    {"name": "C2", "uuid": "2A19", "properties": ["notify"]},
                ],
            },
            {"name": "SvcB", "uuid": "0x180f", "characteristics": []},
        ],
    }
    report = validate_gatt_profile(bad)
    assert report["valid"] is False
    assert any("duplicate UUID" in e for e in report["errors"])
    assert any("invalid UUID" in e for e in report["errors"])
    assert any("CCCD" in w for w in report["warnings"])


def test_encode_and_decode_property_bitmask() -> None:
    enc = encode_property_bitmask(properties=["read", "notify"])
    assert enc["bitmask"] == 0x12
    assert enc["hex"] == "0x12"
    assert enc["requires_cccd"] is True

    dec = encode_property_bitmask(bitmask=0x12)
    assert dec["properties"] == ["read", "notify"]

    with pytest.raises(ValueError, match="Unsupported property"):
        encode_property_bitmask(properties=["bogus"])


def test_calculate_mtu_chunks_default_and_247() -> None:
    small = calculate_mtu_chunks(100, mtu=23)
    assert small["usable_bytes_per_chunk"] == 20
    assert small["chunk_count"] == 5

    large = calculate_mtu_chunks(1000, mtu=247, conn_interval_ms=15.0, packets_per_interval=4)
    assert large["usable_bytes_per_chunk"] == 244
    assert large["chunk_count"] == 5
    assert large["intervals_needed"] == 2
    assert large["estimated_transfer_ms"] == 30.0


def test_calculate_mtu_chunks_bounds_check() -> None:
    with pytest.raises(ValueError, match="23 and 517"):
        calculate_mtu_chunks(100, mtu=10)


def test_render_gatt_markdown() -> None:
    out = render_gatt_markdown(_sample_profile())
    md = out["markdown"]
    assert "# GATT Profile: EnvSensor-v1" in md
    assert "Battery Service" in md
    assert "`0x12`" in md


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("encode_property_bitmask", {"properties": ["read", "write"]})
    assert res["hex"] == "0x0a"
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})

    rc = main(["--list-tools"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
