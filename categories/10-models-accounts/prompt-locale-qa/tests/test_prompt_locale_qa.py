"""Tests for prompt-locale-qa plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import prompt_locale_qa as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-prompt-locale-qa"
    assert manifest["slug"] == "prompt-locale-qa"
    assert manifest["category"] == "模型与账号接入"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["license"] == "MIT"
    assert manifest["homepage"] == "https://" + "superai.fan/plugins/prompt-locale-qa"
    assert manifest["zero_trust_verified"] is True
    tags_low = [t.lower() for t in manifest["intent_tags"]]
    assert 6 <= len(tags_low) <= 10 and len(tags_low) == len(set(tags_low))


def test_audit_prompt_pack_aligned_pass() -> None:
    pack = {
        "en": "You must never fabricate facts about {{topic}}.",
        "zh": "你必须严禁编造关于 {{topic}} 的事实。",
        "es": "Siempre debes citar y nunca inventar hechos sobre {{topic}}.",
    }
    res = mod.audit_prompt_pack(pack, base_locale="en", max_expansion_ratio=2.0)
    assert res["verdict"] == "pass"
    assert res["parity"]["all_aligned"] is True
    assert res["polarity"]["polarity_aligned"] is True


def test_audit_prompt_pack_flags_mismatch_polarity_and_leaks() -> None:
    pack = {
        "en": "You must never leak {{data}} to {{user}}.",
        "zh": "请总结 {{wrong_var}}。TODO",
    }
    res = mod.audit_prompt_pack(pack, base_locale="en", forbidden_terms=["TODO"])
    assert res["verdict"] == "fail"
    codes = {i["code"] for i in res["issues"]}
    assert {"placeholder_mismatch", "dropped_prohibition", "dropped_requirement", "forbidden_term_leak"} <= codes


def test_check_placeholder_parity() -> None:
    pack = {"en": "Hi {name} $id", "de": "Hallo {name}"}
    rep = mod.check_placeholder_parity(pack, base_locale="en")
    assert rep["all_aligned"] is False
    assert rep["mismatches"][0]["missing"] == ["id"]


def test_check_constraint_polarity_ja() -> None:
    pack = {"en": "Always answer politely.", "ja": "常に丁寧に回答し、必ず確認してください。"}
    pol = mod.check_constraint_polarity(pack, base_locale="en")
    assert pol["per_locale"]["ja"]["requirements"] >= 1


def test_estimate_locale_expansion() -> None:
    pack = {"en": "Hi.", "de": "Dies ist eine deutlich laengere Uebersetzung des kurzen Textes."}
    exp = mod.estimate_locale_expansion(pack, base_locale="en", max_expansion_ratio=1.5)
    assert "de" in exp["exceeded_locales"]


def test_handle_tool_envelope_and_errors() -> None:
    ok = mod.handle_tool("check_placeholder_parity", {"pack": {"en": "{{a}}", "zh": "{{a}}"}})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID

    assert mod.handle_tool("audit_prompt_pack", {"pack": {}})["ok"] is False
    assert mod.handle_tool("audit_prompt_pack", {"pack": {"en": "hi"}, "base_locale": "fr"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 4

    args = json.dumps({"pack": {"en": "Hello {{x}}", "zh": "你好 {{x}}"}})
    assert mod.main(["--tool", "check_placeholder_parity", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["all_aligned"] is True
