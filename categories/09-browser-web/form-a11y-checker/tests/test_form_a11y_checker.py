"""Tests for form-a11y-checker plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import form_a11y_checker as mod

GOOD_FORM = """
<form method="POST" action="https://api.example.com/signup">
  <fieldset>
    <legend>Account</legend>
    <label for="email">Email address</label>
    <input id="email" name="email" type="email" autocomplete="email" inputmode="email" aria-describedby="email-hint" required />
    <p id="email-hint">We send a verification link.</p>
    <button type="submit">Create Account</button>
  </fieldset>
</form>
"""

BAD_FORM = """
<form method="GET" action="https://api.example.com/login">
  <label for="ghost">Missing Target</label>
  <input id="dup" name="email" type="email" placeholder="Email" />
  <input id="dup" name="password" type="password" aria-describedby="no-such-id" />
  <button></button>
</form>
"""


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-form-a11y-checker"
    assert manifest["category"] == "浏览器与网页"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_extract_forms_and_controls() -> None:
    ext = mod.extract_forms(GOOD_FORM)
    assert ext["form_count"] == 1
    assert ext["control_count"] == 1
    assert ext["button_count"] == 1
    assert ext["duplicate_ids"] == []


def test_audit_form_a11y_good_form() -> None:
    res = mod.audit_form_a11y(GOOD_FORM)
    assert res["score"] == 100
    assert res["grade"] == "A"
    assert res["findings"] == []


def test_audit_form_a11y_flags_bad_form() -> None:
    res = mod.audit_form_a11y(BAD_FORM)
    codes = {f["code"] for f in res["findings"]}
    assert {
        "duplicate_id",
        "orphan_label_for",
        "placeholder_only_label",
        "missing_label",
        "broken_aria_describedby",
        "missing_button_type",
        "empty_button_label",
    }.issubset(codes)
    assert res["score"] < 25


def test_check_label_linkage_wrapping_label() -> None:
    html = '<label>Search <input name="q" type="search" /></label>'
    res = mod.check_label_linkage(html)
    assert res["unlabeled_count"] == 0
    assert res["mappings"][0]["label_source"] == "wrapping_label"


def test_audit_form_ux_password_get_and_grouping() -> None:
    ux = mod.audit_form_ux(BAD_FORM)
    codes = {i["code"] for i in ux["issues"]}
    assert {"password_form_get", "missing_inputmode"}.issubset(codes)

    long_inputs = "".join(f'<label for="f{i}">F{i}</label><input id="f{i}" />' for i in range(8))
    ux_long = mod.audit_form_ux(f"<form>{long_inputs}</form>")
    assert any(i["code"] == "long_ungrouped_form" for i in ux_long["issues"])


def test_generate_accessible_field_roundtrip() -> None:
    gen = mod.generate_accessible_field(
        field_id="phone",
        label="Phone number",
        input_type="tel",
        autocomplete="tel",
        inputmode="tel",
        required=True,
        help_text="Include country code.",
    )
    assert gen["audit"]["score"] == 100
    assert 'aria-describedby="phone-help"' in gen["html"]


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("generate_accessible_field", {"field_id": "", "label": "X"})["ok"] is False
    assert mod.handle_tool("audit_form_a11y", {})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"html": GOOD_FORM})
    assert mod.main(["--tool", "audit_form_a11y", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["grade"] == "A"
