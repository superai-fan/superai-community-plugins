"""Tests for toml-yaml-ini-kit plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import toml_yaml_ini_kit as mod


def test_manifest_strict_v2() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-toml-yaml-ini-kit"
    assert manifest["category"] == "工具与能力"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_convert_toml_to_yaml_and_back_to_json() -> None:
    toml_src = '[server]\nhost = "localhost"\nport = 8080\ndebug = false\ntags = ["api", "v2"]\n'
    to_yaml = mod.convert_config(toml_src, to_format="yaml", from_format="toml")
    assert "server:" in to_yaml["output"]
    assert "port: 8080" in to_yaml["output"]

    back_json = mod.convert_config(to_yaml["output"], to_format="json", from_format="yaml")
    parsed = json.loads(back_json["output"])
    assert parsed["server"]["port"] == 8080
    assert parsed["server"]["tags"] == ["api", "v2"]
    assert parsed["server"]["debug"] is False


def test_convert_json_to_toml_and_ini() -> None:
    src = json.dumps({"app": {"name": "demo", "workers": 4, "enabled": True}})
    toml_out = mod.convert_config(src, to_format="toml", from_format="json")
    assert "[app]" in toml_out["output"]
    assert "workers = 4" in toml_out["output"]

    ini_out = mod.convert_config(src, to_format="ini", from_format="json")
    assert "[app]" in ini_out["output"]
    roundtrip = mod.convert_config(ini_out["output"], to_format="json", from_format="ini")
    assert roundtrip["data"]["app"]["workers"] == 4
    assert roundtrip["data"]["app"]["enabled"] is True


def test_yaml_subset_nested_lists_and_inline_collections() -> None:
    yaml_text = (
        "# comment line\n"
        "service: gateway\n"
        "ports: [80, 443]\n"
        "routes:\n"
        "  - path: /health\n"
        "    timeout: 5\n"
        "  - path: /api\n"
        "    timeout: 30\n"
    )
    res = mod.convert_config(yaml_text, to_format="json", from_format="yaml")
    assert res["data"]["ports"] == [80, 443]
    assert len(res["data"]["routes"]) == 2
    assert res["data"]["routes"][1]["timeout"] == 30


def test_flatten_and_unflatten_roundtrip() -> None:
    src = json.dumps({"db": {"host": "db.local", "port": 5432}, "mode": "prod"})
    flat = mod.flatten_config(src, fmt="json", mode="flatten")
    assert flat["data"] == {"db.host": "db.local", "db.port": 5432, "mode": "prod"}

    nested = mod.flatten_config(json.dumps(flat["data"]), fmt="json", mode="unflatten")
    assert nested["data"]["db"]["port"] == 5432
    assert nested["data"]["mode"] == "prod"


def test_validate_config_schema() -> None:
    schema = {
        "type": "object",
        "required": ["name", "port"],
        "properties": {
            "name": {"type": "string", "pattern": "^[a-z]+$"},
            "port": {"type": "integer", "minimum": 1, "maximum": 65535},
            "env": {"type": "string", "enum": ["dev", "prod"]},
        },
    }
    ok = mod.validate_config_schema('name: demo\nport: 8080\nenv: prod\n', schema)
    assert ok["valid"] is True

    bad = mod.validate_config_schema('name: BAD_1\nport: 99999\nenv: staging\n', schema)
    assert bad["valid"] is False
    assert bad["error_count"] == 3


def test_diff_configs_cross_format() -> None:
    old_toml = '[app]\nname = "svc"\nport = 8000\nold_flag = true\n'
    new_yaml = 'app:\n  name: svc\n  port: "8080"\n  new_flag: true\n'
    diff = mod.diff_configs(old_toml, new_yaml, old_format="toml", new_format="yaml")
    assert diff["equal"] is False
    assert diff["added"] == {"app.new_flag": True}
    assert diff["removed"] == {"app.old_flag": True}
    assert diff["changed"][0]["type_changed"] is True


def test_normalize_config_and_stats() -> None:
    res = mod.normalize_config('{"z": 1, "a": {"c": 3, "b": 2}}', fmt="json", sort_keys=True)
    assert res["max_depth"] == 2
    assert res["leaf_key_count"] == 3
    assert res["normalized"].index('"a"') < res["normalized"].index('"z"')


def test_error_handling_and_envelope() -> None:
    assert mod.handle_tool("convert_config", {"content": "{bad", "from_format": "json", "to_format": "yaml"})["ok"] is False
    assert mod.handle_tool("convert_config", {"content": "a: 1", "to_format": "xml"})["ok"] is False
    assert mod.handle_tool("flatten_config", {"content": "a: 1", "mode": "explode"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    ok = mod.handle_tool("normalize_config", {"content": "b: 2\na: 1\n", "format": "yaml"})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["tool"] == "normalize_config"


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"content": "[s]\nk = 1\n", "from_format": "toml", "to_format": "json"})
    assert mod.main(["--tool", "convert_config", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert json.loads(out["result"]["output"])["s"]["k"] == 1
