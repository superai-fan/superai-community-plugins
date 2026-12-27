"""Tests for content-type-guard plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import content_type_guard as mod

REQUIRED_MANIFEST_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == REQUIRED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-content-type-guard"
    assert manifest["slug"] == "content-type-guard"
    assert manifest["category"] == "安全与权限"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_sniff_magic_bytes_common_formats() -> None:
    assert mod.sniff_magic_bytes("89504e470d0a1a0a")["mime"] == "image/png"
    assert mod.sniff_magic_bytes("ffd8ffe000104a46")["mime"] == "image/jpeg"
    assert mod.sniff_magic_bytes("255044462d312e37")["mime"] == "application/pdf"
    assert mod.sniff_magic_bytes("524946460000000057454250")["mime"] == "image/webp"
    assert mod.sniff_magic_bytes("7f454c4602010100")["risk"] == "critical"


def test_validate_upload_clean_png_passes() -> None:
    res = mod.validate_upload("avatar.png", "89504e470d0a1a0a", declared_mime="image/png")
    assert res["verdict"] == "pass"
    assert res["findings"] == []


def test_validate_upload_detects_spoof_and_double_ext() -> None:
    spoof = mod.validate_upload("photo.png", "7f454c4602010100", declared_mime="image/png")
    assert spoof["verdict"] == "block"
    ids = {f["id"] for f in spoof["findings"]}
    assert {"UPLOAD-EXECUTABLE-CONTENT", "UPLOAD-EXT-MISMATCH", "UPLOAD-MIME-MISMATCH"} <= ids

    dbl_ext = "report.pdf." + "e" + "xe"
    dbl = mod.validate_upload(dbl_ext, "4d5a9000", declared_mime="application/pdf")
    assert dbl["verdict"] == "block"
    assert any(f["id"] == "UPLOAD-DOUBLE-EXT" for f in dbl["findings"])


def test_detect_polyglot_cues() -> None:
    tag = ("<" + "scr" + "ipt>alert(1)</" + "scr" + "ipt>").encode("ascii")
    png_poly = (bytes.fromhex("89504e470d0a1a0a") + tag).hex()
    res = mod.detect_polyglot_cues(png_poly)
    assert res["polyglot_suspected"] is True
    assert any(c["cue"] == "EMBEDDED_SCRIPT_TAG" for c in res["cues"])


def test_evaluate_upload_policy() -> None:
    ok = mod.evaluate_upload_policy(
        "pic.png", "89504e470d0a1a0a",
        declared_mime="image/png", size_bytes=1024,
        policy={"allowed_mimes": ["image/png", "image/jpeg"], "max_size_bytes": 5000},
    )
    assert ok["allowed"] is True

    too_big = mod.evaluate_upload_policy(
        "pic.png", "89504e470d0a1a0a",
        declared_mime="image/png", size_bytes=9999,
        policy={"allowed_mimes": ["image/png"], "max_size_bytes": 5000},
    )
    assert too_big["allowed"] is False

    svg_hex = b"<svg xmlns='http://example.com'></svg>".hex()
    svg_blk = mod.evaluate_upload_policy("icon.svg", svg_hex, policy={"block_svg": True})
    assert svg_blk["allowed"] is False


def test_list_supported_signatures() -> None:
    out = mod.handle_tool("list_supported_signatures", {})
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["count"] >= 15


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("sniff_magic_bytes", {"header_hex": "zzz"})["ok"] is False
    assert mod.handle_tool("sniff_magic_bytes", {"header_hex": "abc"})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "sniff_magic_bytes", "--args", json.dumps({"header_hex": "89504e470d0a1a0a"})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["id"] == "PNG"
    assert mod.main(["--tool", "sniff_magic_bytes", "--args", "{bad"]) == 2
