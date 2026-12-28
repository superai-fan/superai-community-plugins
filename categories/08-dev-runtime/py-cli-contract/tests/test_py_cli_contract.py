"""Tests for superai-py-cli-contract."""

from __future__ import annotations

import json
from pathlib import Path

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main

PLUGIN_DIR = Path(__file__).resolve().parents[1]
EXPECTED_MANIFEST_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}


def test_manifest_contract() -> None:
    data = json.loads((PLUGIN_DIR / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(data.keys()) == EXPECTED_MANIFEST_KEYS
    assert data["id"] == PLUGIN_ID == "superai-py-cli-contract"
    assert data["slug"] == "py-cli-contract"
    assert data["category"] == "开发与运行时"
    assert data["execution_mode"] == "local_bridge"
    assert data["zero_trust_verified"] is True
    tags = data["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len(tags) == len({t.lower() for t in tags})
    assert all(len(t) <= 40 for t in tags)
    assert 12 <= len(data["summary_en"]) <= 280
    assert 8 <= len(data["summary_zh"]) <= 200
    assert len(TOOL_SPEC) == 5


def test_audit_cli_contract_detects_all_rules() -> None:
    source = (
        "import argparse\n"
        "p = argparse.ArgumentParser()\n"
        "p.add_argument('--bad_flag')\n"
        "p.add_argument('--bad_flag', required=True, default='x', help='dup')\n"
    )
    res = handle_tool("audit_cli_contract", {"source": source})
    assert res["ok"] is True
    assert res["plugin_id"] == PLUGIN_ID
    rules = set(res["result"]["by_rule"].keys())
    assert {"AC001", "AC002", "AC003", "AC004", "AC005", "AC006"}.issubset(rules)


def test_audit_cli_contract_clean_scores_100() -> None:
    source = (
        "import argparse\n"
        "p = argparse.ArgumentParser(description='Clean CLI')\n"
        "p.add_argument('--max-items', type=int, default=10, help='Maximum items')\n"
        "p.add_argument('--verbose', action='store_true', help='Verbose output')\n"
    )
    res = handle_tool("audit_cli_contract", {"source": source})
    assert res["ok"] is True
    assert res["result"]["finding_count"] == 0
    assert res["result"]["score"] == 100


def test_extract_cli_options() -> None:
    source = (
        "import argparse\n"
        "p = argparse.ArgumentParser(description='Demo')\n"
        "p.add_argument('--mode', choices=['a', 'b'], default='a', help='Run mode')\n"
    )
    res = handle_tool("extract_cli_options", {"source": source})
    assert res["ok"] is True
    assert res["result"]["parser_count"] == 1
    assert res["result"]["option_count"] == 1
    assert res["result"]["options"][0]["has_choices"] is True


def test_generate_usage_table() -> None:
    source = (
        "import argparse\n"
        "p = argparse.ArgumentParser(description='Tool')\n"
        "p.add_argument('--limit', type=int, default=5, help='Row limit')\n"
    )
    res = handle_tool("generate_usage_table", {"source": source})
    assert res["ok"] is True
    md = res["result"]["markdown"]
    assert "| Flag | Type / Action | Default | Required | Help |" in md
    assert "`--limit`" in md
    assert "Row limit" in md


def test_check_flag_consistency() -> None:
    source = (
        "import argparse\n"
        "p = argparse.ArgumentParser(description='X')\n"
        "p.add_argument('--dryRun', action='store_true', help='Dry run')\n"
    )
    res = handle_tool("check_flag_consistency", {"source": source})
    assert res["ok"] is True
    assert res["result"]["issue_count"] == 1
    assert res["result"]["findings"][0]["rule"] == "AC002"


def test_audit_cli_batch() -> None:
    files = [
        {"path": "good.py", "source": "import argparse\np=argparse.ArgumentParser(description='Ok')\np.add_argument('--go', action='store_true', help='Go')\n"},
        {"path": "bad.py", "source": "import argparse\np=argparse.ArgumentParser()\np.add_argument('--bad_one')\n"},
    ]
    res = handle_tool("audit_cli_batch", {"files": files})
    assert res["ok"] is True
    assert res["result"]["ranked_files"][0]["path"] == "bad.py"


def test_error_handling() -> None:
    assert handle_tool("nope", {})["ok"] is False
    assert handle_tool("audit_cli_contract", {"source": "def bad(:"})["ok"] is False
    assert handle_tool("audit_cli_batch", {"files": []})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert len(listed["tools"]) == 5
    payload = json.dumps({"source": "import argparse\np=argparse.ArgumentParser(description='T')\np.add_argument('--count', type=int, help='Count')\n"})
    assert main(["--tool", "audit_cli_contract", "--args", payload]) == 0
    invoked = json.loads(capsys.readouterr().out)
    assert invoked["ok"] is True
    assert invoked["result"]["score"] == 100
    assert main(["--tool", "audit_cli_contract", "--args", "{bad"]) == 1
