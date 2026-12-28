"""Tests for ldap-dn-parser plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import ldap_dn_parser as mod


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert manifest["id"] == mod.PLUGIN_ID == "superai-ldap-dn-parser"
    assert manifest["category"] == "身份与通信"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["zero_trust_verified"] is True


def test_parse_dn_escaping_and_multivalue_rdn() -> None:
    dn = r"CN=Smith\, Alice,OU=Eng+L=HQ,DC=example,DC=com"
    res = mod.parse_dn(dn)
    assert res["depth"] == 4
    assert res["leaf_attribute"] == "cn"
    assert res["leaf_value"] == "Smith, Alice"
    assert res["parent_dn"] == "l=HQ+ou=Eng,dc=example,dc=com"


def test_escape_dn_value() -> None:
    esc = mod.escape_dn_value(" #Team, A+B ")
    assert esc["changed"] is True
    assert esc["escaped"] == r"\ #Team\, A+B\ ".replace("+", r"\+")


def test_parse_and_validate_filter_valid_and_invalid() -> None:
    good = "(&(objectClass=person)(|(mail=*@example.com)(uid=alice))(!(disabled=true)))"
    res = mod.parse_and_validate_filter(good)
    assert res["valid"] is True
    assert res["ast"]["op"] == "and"

    bad = "(&(cn=alice)"
    bad_res = mod.parse_and_validate_filter(bad)
    assert bad_res["valid"] is False
    assert bad_res["error"] is not None


def test_match_entry_filter_operations() -> None:
    entry = {
        "cn": "Alice Demo",
        "mail": "alice@example.com",
        "level": 4,
        "objectClass": ["top", "person"],
    }
    assert mod.match_entry_filter(entry, "(&(objectClass=person)(mail=*@example.com)(level>=3))")["matched"] is True
    assert mod.match_entry_filter(entry, "(|(cn=Bob)(!(level>=2)))")["matched"] is False
    assert mod.match_entry_filter(entry, "(mail=*)")["matched"] is True


def test_evaluate_group_membership_nested_and_cycle() -> None:
    user = {
        "dn": "CN=Alice,OU=Eng,DC=example,DC=com",
        "memberOf": ["CN=Backend,OU=Groups,DC=example,DC=com"],
    }
    nested = {
        "CN=Backend,OU=Groups,DC=example,DC=com": ["CN=Engineering,OU=Groups,DC=example,DC=com"],
        "CN=Engineering,OU=Groups,DC=example,DC=com": ["CN=Backend,OU=Groups,DC=example,DC=com"],
    }
    res = mod.evaluate_group_membership(
        user,
        "cn=engineering,ou=groups,dc=example,dc=com",
        nested_groups=nested,
        base_dn="OU=Eng,DC=example,DC=com",
    )
    assert res["is_member"] is True
    assert res["is_nested_member"] is True
    assert res["in_base_dn"] is True


def test_parse_dn_rejects_malformed() -> None:
    assert mod.handle_tool("parse_dn", {"dn": 'CN="unterminated'})["ok"] is False
    assert mod.handle_tool("parse_dn", {"dn": "NOEQUALS,DC=example"})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "parse_dn", "--args", json.dumps({"dn": "CN=Bob,DC=example,DC=com"})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["canonical"] == "cn=Bob,dc=example,dc=com"
