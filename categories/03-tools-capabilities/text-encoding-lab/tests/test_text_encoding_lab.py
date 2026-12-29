"""Tests for text-encoding-lab plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import text_encoding_lab as mod


def test_manifest_strict_v2() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-text-encoding-lab"
    assert manifest["category"] == "工具与能力"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_inspect_unicode_cjk_and_widths() -> None:
    res = mod.inspect_unicode("A你")
    assert res["codepoint_count"] == 2
    assert res["utf8_bytes"] == 4
    assert res["display_width"] == 3
    assert res["characters"][0]["codepoint"] == "U+0041"
    assert res["characters"][1]["script"] == "Han"


def test_normalize_unicode_nfc_nfd_nfkc() -> None:
    decomposed = "e" + chr(0x0301)
    nfc = mod.normalize_unicode(decomposed, form="NFC")
    assert nfc["changed"] is True
    assert nfc["before_codepoints"] == 2
    assert nfc["after_codepoints"] == 1

    nfkc = mod.normalize_unicode("\uff21\uff22", form="NFKC")
    assert nfkc["normalized"] == "AB"


def test_audit_text_anomalies_invisible_bidi_and_control() -> None:
    sample = "ok" + chr(0x200B) + chr(0x202E) + chr(0x0007) + "end"
    audit = mod.audit_text_anomalies(sample)
    assert audit["clean"] is False
    assert len(audit["invisible_chars"]) == 1
    assert len(audit["bidi_chars"]) == 1
    assert len(audit["control_chars"]) == 1


def test_audit_detects_mixed_script_confusable() -> None:
    spoof = "p" + chr(0x0430) + "ypal"  # Cyrillic 'a'
    audit = mod.audit_text_anomalies(spoof)
    assert len(audit["confusable_words"]) == 1
    assert audit["confusable_words"][0]["ascii_skeleton"] == "paypal"


def test_repair_mojibake_utf8_as_latin1() -> None:
    original = "café 日本"
    garbled = original.encode("utf-8").decode("latin-1")
    res = mod.repair_mojibake(garbled)
    assert res["likely_mojibake"] is True
    assert res["best_candidate"] is not None
    assert res["best_candidate"]["repaired"] == original


def test_convert_escape_schemes_roundtrip() -> None:
    pairs = [
        ("url", "a/b?c=1&d=你好"),
        ("url_plus", "hello world + 1"),
        ("html", '<div class="x">a & b</div>'),
        ("json", 'line1\n"quote"'),
        ("csv", 'val, "with quotes"'),
        ("unicode_escape", "Hi 你好"),
        ("hex_bytes", "SuperAI 中文"),
    ]
    for scheme, sample in pairs:
        enc = mod.convert_escape(sample, scheme=scheme, mode="encode")["output"]
        dec = mod.convert_escape(enc, scheme=scheme, mode="decode")["output"]
        assert dec == sample, f"Roundtrip failed for {scheme}"

    puny = mod.convert_escape("例子.test", scheme="punycode", mode="encode")["output"]
    assert puny.startswith("xn--")
    assert mod.convert_escape(puny, scheme="punycode", mode="decode")["output"] == "例子.test"


def test_error_handling_and_envelope() -> None:
    assert mod.handle_tool("normalize_unicode", {"text": "a", "form": "BAD"})["ok"] is False
    assert mod.handle_tool("convert_escape", {"text": "a", "scheme": "rot13", "mode": "encode"})["ok"] is False
    assert mod.handle_tool("convert_escape", {"text": "abc", "scheme": "hex_bytes", "mode": "decode"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    ok = mod.handle_tool("audit_text_anomalies", {"text": "plain ascii"})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["tool"] == "audit_text_anomalies"
    assert ok["result"]["clean"] is True


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"text": "a&b", "scheme": "html", "mode": "encode"})
    assert mod.main(["--tool", "convert_escape", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["output"] == "a&amp;b"
