"""Tests for device-handoff-qr."""

from __future__ import annotations

import json
from pathlib import Path
import sys

PLUGIN_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN_ROOT / "src"))

import device_handoff_qr as mod  # noqa: E402


def test_manifest_fields() -> None:
    manifest = json.loads((PLUGIN_ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert manifest["id"] == "superai-device-handoff-qr"
    assert manifest["category"] == "远程与移动端"
    assert manifest["execution_mode"] == "cloud_mcp"


def test_pack_and_unpack_out_of_order_with_hmac() -> None:
    payload = {
        "session": "handoff-42",
        "notes": "Switch review to mobile device. " * 12,
        "url": "https://superai.fan/plugins/device-handoff-qr",
    }
    packed = mod.handle_tool(
        "pack_handoff_packet",
        {"kind": "context", "payload": payload, "chunk_size": 40, "signing_key": "shared-k9", "title": "Session"},
    )
    assert packed["ok"] is True
    frames = packed["result"]["frames"]
    assert len(frames) >= 2
    assert packed["result"]["compression_ratio"] < 0.8

    reversed_frames = list(reversed(frames))
    unpacked = mod.handle_tool("unpack_handoff_packet", {"frames": reversed_frames, "signing_key": "shared-k9"})
    assert unpacked["ok"] is True
    assert unpacked["result"]["verified"] is True
    assert unpacked["result"]["verified_with_hmac"] is True
    assert unpacked["result"]["payload"] == payload
    assert unpacked["result"]["sha256"] == packed["result"]["sha256"]


def test_inspect_handoff_progress_partial_and_duplicates() -> None:
    packed = mod.pack_handoff_packet("hello world " * 20, kind="text", chunk_size=32)
    frames = packed["frames"]
    assert len(frames) >= 3
    subset = [frames[0], frames[0], frames[2]]
    prog = mod.handle_tool("inspect_handoff_progress", {"frames": subset})
    assert prog["ok"] is True
    data = prog["result"]
    assert data["ready"] is False
    assert 2 in data["missing_indices"]
    assert 1 in data["duplicate_indices"]


def test_rejects_bad_hmac_and_tampered_frame() -> None:
    packed = mod.pack_handoff_packet("secret context", kind="snippet", signing_key="right-key")
    wrong_key = mod.handle_tool("unpack_handoff_packet", {"frames": packed["frames"], "signing_key": "wrong-key"})
    assert wrong_key["ok"] is False
    assert "integrity" in wrong_key["error"].lower()

    tampered = packed["frames"][0][:-1] + ("A" if packed["frames"][0][-1] != "A" else "B")
    bad = mod.handle_tool("unpack_handoff_packet", {"frames": [tampered], "signing_key": "right-key"})
    assert bad["ok"] is False


def test_rejects_unsafe_url_scheme_and_missing_frames() -> None:
    bad_url = mod.handle_tool("pack_handoff_packet", {"kind": "url", "payload": "javascript:alert(1)"})
    assert bad_url["ok"] is False

    packed = mod.pack_handoff_packet("https://host.example.test/item?id=7", kind="url", chunk_size=24)
    if len(packed["frames"]) > 1:
        miss = mod.handle_tool("unpack_handoff_packet", {"frames": packed["frames"][:1]})
        assert miss["ok"] is False
        assert "missing" in miss["error"].lower()


def test_decompression_cap_enforced() -> None:
    packed = mod.pack_handoff_packet("A" * 4000, kind="text", chunk_size=120)
    capped = mod.handle_tool("unpack_handoff_packet", {"frames": packed["frames"], "max_output_bytes": 1024})
    assert capped["ok"] is False
    assert "exceeds cap" in capped["error"].lower()


def test_cli_main(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    assert json.loads(capsys.readouterr().out)["plugin_id"] == mod.PLUGIN_ID
    assert mod.main(["--tool", "nope", "--args", "{}"]) == 1
