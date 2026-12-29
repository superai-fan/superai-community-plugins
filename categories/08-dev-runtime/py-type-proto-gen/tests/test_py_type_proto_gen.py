"""Tests for superai-py-type-proto-gen."""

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
    assert data["id"] == PLUGIN_ID == "superai-py-type-proto-gen"
    assert data["slug"] == "py-type-proto-gen"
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


def test_infer_parameter_contracts_traits_and_methods() -> None:
    source = (
        "def process(store, items, fn):\n"
        "    data = store.fetch('k', strict=True)\n"
        "    tag = store.region\n"
        "    count = len(items)\n"
        "    first = items[0]\n"
        "    for elem in items:\n"
        "        fn(elem, tag)\n"
        "    return data, count, first\n"
    )
    res = handle_tool("infer_parameter_contracts", {"source": source})
    assert res["ok"] is True
    assert res["plugin_id"] == PLUGIN_ID
    contracts = res["result"]["contracts"]
    assert contracts["store"]["attributes"] == ["region"]
    assert contracts["store"]["methods"]["fetch"] == {"pos_args": 1, "kw_args": ["strict"]}
    assert contracts["items"]["sized"] is True
    assert contracts["items"]["subscriptable"] is True
    assert contracts["items"]["iterable"] is True
    assert contracts["fn"]["callable"] is True


def test_generate_protocol_stub() -> None:
    source = (
        "def sync(repo, rec_id):\n"
        "    item = repo.get(rec_id)\n"
        "    repo.save(item)\n"
        "    return repo.name\n"
    )
    res = handle_tool("generate_protocol_stub", {"source": source, "param_name": "repo", "protocol_name": "UserRepo"})
    assert res["ok"] is True
    stub = res["result"]["stub"]
    assert "class UserRepo(Protocol):" in stub
    assert "name: Any" in stub
    assert "def get(self, arg_0: Any) -> Any: ..." in stub
    assert "def save(self, arg_0: Any) -> Any: ..." in stub


def test_extract_protocols_batch_merges_modules() -> None:
    files = [
        {"path": "m1.py", "source": "def f1(client):\n    return client.read(1)\n"},
        {"path": "m2.py", "source": "def f2(client):\n    client.write(1, 2)\n    return client.endpoint\n"},
    ]
    res = handle_tool("extract_protocols_batch", {"files": files})
    assert res["ok"] is True
    spec = res["result"]["contracts"]["client"]
    assert spec["attributes"] == ["endpoint"]
    assert set(spec["methods"].keys()) == {"read", "write"}
    assert set(spec["functions"]) == {"f1", "f2"}


def test_check_class_conformance() -> None:
    source = (
        "class MemoryStore:\n"
        "    def __init__(self):\n"
        "        self.region = 'us'\n"
        "    def fetch(self, key):\n"
        "        return key\n"
    )
    ok_res = handle_tool(
        "check_class_conformance",
        {"source": source, "class_name": "MemoryStore", "required_attrs": ["region"], "required_methods": ["fetch"]},
    )
    assert ok_res["ok"] is True
    assert ok_res["result"]["conforms"] is True

    bad_res = handle_tool(
        "check_class_conformance",
        {"source": source, "class_name": "MemoryStore", "required_attrs": ["zone"], "required_methods": ["delete"]},
    )
    assert bad_res["result"]["conforms"] is False
    assert bad_res["result"]["missing_attrs"] == ["zone"]
    assert bad_res["result"]["missing_methods"] == ["delete"]


def test_summarize_duck_surface_ranking() -> None:
    source = (
        "def run(small, rich):\n"
        "    small.ping()\n"
        "    rich.a()\n"
        "    rich.b()\n"
        "    return rich.name, len(rich)\n"
    )
    res = handle_tool("summarize_duck_surface", {"source": source})
    assert res["ok"] is True
    assert res["result"]["parameters"][0]["param_name"] == "rich"
    assert res["result"]["parameters"][0]["surface_size"] == 4


def test_error_handling() -> None:
    assert handle_tool("nope", {})["ok"] is False
    assert handle_tool("infer_parameter_contracts", {"source": "def bad(:"})["ok"] is False
    assert handle_tool("generate_protocol_stub", {"source": "def f(x): return 1", "param_name": "missing"})["ok"] is False
    assert handle_tool("extract_protocols_batch", {"files": []})["ok"] is False
    assert handle_tool("check_class_conformance", {"source": "class Real: pass", "class_name": "Ghost"})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert len(listed["tools"]) == 5
    payload = json.dumps({"source": "def f(repo):\n    return repo.load()\n", "param_name": "repo"})
    assert main(["--tool", "generate_protocol_stub", "--args", payload]) == 0
    invoked = json.loads(capsys.readouterr().out)
    assert invoked["ok"] is True
    assert "class RepoProtocol(Protocol):" in invoked["result"]["stub"]
    assert main(["--tool", "infer_parameter_contracts", "--args", "{bad"]) == 1
