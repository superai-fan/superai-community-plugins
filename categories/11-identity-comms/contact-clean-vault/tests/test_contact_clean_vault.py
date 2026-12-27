"""Tests for Contact Clean Vault plugin."""

from __future__ import annotations

import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import contact_clean_vault as mod


def test_normalize_json_and_validation() -> None:
    res = mod.normalize_contacts(
        source_format="json",
        records=[
            {"name": "  Alice  Smith ", "email": "ALICE@EXAMPLE.COM", "phone": "(415) 555-0199"},
            {"name": "Bob", "email": "not-an-email", "phone": "abc"},
        ],
        default_country_code="+1",
    )
    assert res["count"] == 2
    assert res["valid_email_count"] == 1
    assert res["contacts"][0]["email"] == "alice@example.com"
    assert res["contacts"][0]["phone"] == "+14155550199"
    assert res["warning_count"] == 1


def test_normalize_vcard_and_csv() -> None:
    vcf = (
        "BEGIN:VCARD\r\nVERSION:3.0\r\nFN:Lin Wei\r\n"
        "EMAIL:lin@example.org\r\nTEL:+86 138 0013 8000\r\nORG:Acme Lab\r\nEND:VCARD\r\n"
    )
    v_res = mod.normalize_contacts(source_format="vcard", raw_text=vcf)
    assert v_res["count"] == 1
    assert v_res["contacts"][0]["name"] == "Lin Wei"
    assert v_res["contacts"][0]["phone"] == "+8613800138000"

    csv_text = "name,email,phone,org\nCarol,carol@example.com,00442079460958,Core\n"
    c_res = mod.normalize_contacts(source_format="csv", raw_text=csv_text)
    assert c_res["count"] == 1
    assert c_res["contacts"][0]["phone"] == "+442079460958"


def test_merge_duplicate_contacts_exact_and_fuzzy() -> None:
    res = mod.merge_duplicate_contacts(
        records=[
            {"name": "Alice Smith", "email": "alice@example.com", "phone": "+14155550100", "org": "Acme"},
            {"name": "Alice M. Smith", "email": "alice@example.com", "phone": "+14155550199", "org": "Acme"},
            {"name": "Alicia Smith", "email": "alicia@example.com", "org": "Acme"},
            {"name": "David Lee", "email": "david@example.org", "phone": "+14155550200"},
        ],
        similarity_threshold=0.82,
    )
    assert res["input_count"] == 4
    assert res["merged_count"] == 2
    assert res["duplicates_removed"] == 2
    alice = res["contacts"][0]
    assert alice["merged_count"] == 3
    assert "+14155550199" in alice["alt_phones"]


def test_export_masked_directory_formats_and_csv_safety() -> None:
    recs = [
        {
            "name": "=HYPERLINK(1)",
            "email": "alice@example.com",
            "phone": "+14155550199",
            "address": "100 Main Street",
        }
    ]
    csv_out = mod.export_masked_directory(recs, output_format="csv", mask_level="partial")
    assert "a***@e***.com" in csv_out["content"]
    assert "+14****0199" in csv_out["content"]
    assert "'=HYPERLINK(1)" in csv_out["content"]

    full_json = json.loads(mod.export_masked_directory(recs, output_format="json", mask_level="full")["content"])
    assert full_json[0]["email"] == "***@***"
    assert full_json[0]["phone"] == "***"
    assert full_json[0]["address"] == "[REDACTED]"

    vcf_out = mod.export_masked_directory(recs, output_format="vcard", mask_level="partial")
    assert "BEGIN:VCARD" in vcf_out["content"]
    assert "END:VCARD" in vcf_out["content"]


def test_handle_tool_errors() -> None:
    assert mod.handle_tool("normalize_contacts", {"source_format": "xml"})["ok"] is False
    assert mod.handle_tool("normalize_contacts", {"source_format": "csv"})["ok"] is False
    assert mod.handle_tool("merge_duplicate_contacts", {"records": [], "similarity_threshold": 0.1})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == "superai-contact-clean-vault"
    assert len(listed["tools"]) == 3

    rc = mod.main([
        "--tool",
        "normalize_contacts",
        "--args",
        json.dumps({"records": [{"name": "Sam", "email": "sam@example.com"}]}),
    ])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["count"] == 1


def test_manifest_fields() -> None:
    data = json.loads((Path(__file__).resolve().parents[1] / "superai-plugin.json").read_text(encoding="utf-8"))
    assert data["id"] == mod.PLUGIN_ID
    assert data["slug"] == "contact-clean-vault"
    assert data["category"] == "身份与通信"
    assert data["execution_mode"] == "local_bridge"
    assert data["license"] == "MIT"
    assert data["zero_trust_verified"] is True
