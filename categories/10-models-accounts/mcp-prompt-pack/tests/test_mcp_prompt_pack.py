"""Tests for superai-mcp-prompt-pack."""

from __future__ import annotations

import json
from pathlib import Path

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main

ROOT = Path(__file__).resolve().parent.parent

VALID_PROMPTS = [
    {
        "name": "code-review",
        "description": "Review a patch summary",
        "arguments": [
            {"name": "language", "required": True},
            {"name": "diff", "required": True},
        ],
        "messages": [
            {"role": "user", "text": "Review this {{language}} patch."},
            {"role": "assistant", "text": "Sure, share the diff."},
            {"role": "user", "text": "Here is the diff:\n{{diff}}"},
        ],
    }
]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == PLUGIN_ID == "superai-mcp-prompt-pack"
    assert manifest["slug"] == "mcp-prompt-pack"
    assert manifest["category"] == "模型与账号接入"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["homepage"] == "https://" + "superai.fan/plugins/mcp-prompt-pack"
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10 and len({t.lower() for t in tags}) == len(tags)
    assert all(len(t) <= 40 for t in tags)
    assert 12 <= len(manifest["summary_en"]) <= 280
    assert 8 <= len(manifest["summary_zh"]) <= 200
    assert len(TOOL_SPEC) == 4


def test_validate_prompt_pack_valid() -> None:
    res = handle_tool("validate_prompt_pack", {"prompts": VALID_PROMPTS})
    assert res["ok"] is True
    assert res["result"]["valid"] is True
    assert res["result"]["valid_prompt_count"] == 1


def test_validate_prompt_pack_catches_issues() -> None:
    bad = [
        {
            "name": "BadName",
            "arguments": [{"name": "unused", "required": False}],
            "messages": [
                {"role": "user", "text": "Hi {{missing}} {% if x %}"},
                {"role": "user", "text": "Double user turn"},
            ],
        }
    ]
    res = handle_tool("validate_prompt_pack", {"prompts": bad})
    assert res["ok"] is True
    body = res["result"]
    assert body["valid"] is False
    assert len(body["issues"]) >= 4
    assert any("unused" in w for w in body["warnings"])


def test_render_prompt_template_no_recursive_expansion() -> None:
    res = handle_tool(
        "render_prompt_template",
        {
            "prompt": VALID_PROMPTS[0],
            "variables": {"language": "Python", "diff": "{{language}} literal"},
        },
    )
    assert res["ok"] is True
    last_text = res["result"]["messages"][-1]["content"]["text"]
    assert "{{language}} literal" in last_text


def test_audit_role_alternation() -> None:
    ok_res = handle_tool(
        "audit_role_alternation",
        {
            "messages": [{"role": "system", "text": "Rules"}, {"role": "user", "text": "Go"}],
            "allow_system_role": True,
        },
    )
    assert ok_res["ok"] is True and ok_res["result"]["valid"] is True

    bad_res = handle_tool(
        "audit_role_alternation",
        {"messages": [{"role": "assistant", "text": "Hi"}, {"role": "system", "text": "Late"}]},
    )
    assert bad_res["ok"] is True and bad_res["result"]["valid"] is False


def test_export_prompt_bundle_deterministic_sha256() -> None:
    r1 = handle_tool("export_prompt_bundle", {"pack_name": "core", "prompts": VALID_PROMPTS})
    r2 = handle_tool("export_prompt_bundle", {"pack_name": "core", "prompts": VALID_PROMPTS})
    assert r1["ok"] is True and r2["ok"] is True
    assert r1["result"]["sha256"] == r2["result"]["sha256"]
    assert len(r1["result"]["sha256"]) == 64


def test_error_handling() -> None:
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("validate_prompt_pack", {"prompts": []})["ok"] is False
    assert handle_tool("render_prompt_template", {"prompt": VALID_PROMPTS[0], "variables": {"language": "Py"}})["ok"] is False
    assert handle_tool("export_prompt_bundle", {"pack_name": "", "prompts": VALID_PROMPTS})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert len(listed["tools"]) == 4

    rc = main(["--tool", "validate_prompt_pack", "--args", json.dumps({"prompts": VALID_PROMPTS})])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["valid"] is True
    assert main(["--tool", "validate_prompt_pack", "--args", "{bad"]) == 1
