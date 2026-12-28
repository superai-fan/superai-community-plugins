"""Tests for superai-py-dataclass-diff."""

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

_OLD_SCHEMA = """
from dataclasses import dataclass
from enum import Enum
from typing import TypedDict

@dataclass
class Order:
    order_id: int
    note: str = "none"
    legacy: bool = False

class Payload(TypedDict):
    user_id: int

class State(Enum):
    OPEN = "open"
    CLOSED = "closed"
"""

_NEW_SCHEMA = """
from dataclasses import dataclass
from enum import Enum
from typing import TypedDict

@dataclass(frozen=True)
class Order:
    order_id: str
    note: str
    region: str = "us"
    created_by: str

class Payload(TypedDict):
    user_id: int
    trace_id: str

class State(Enum):
    OPEN = "active"
    PENDING = "pending"
"""


def test_manifest_contract() -> None:
    data = json.loads((PLUGIN_DIR / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(data.keys()) == EXPECTED_MANIFEST_KEYS
    assert data["id"] == PLUGIN_ID == "superai-py-dataclass-diff"
    assert data["slug"] == "py-dataclass-diff"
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


def test_extract_schemas_all_kinds() -> None:
    res = handle_tool("extract_schemas", {"source": _OLD_SCHEMA})
    assert res["ok"] is True
    assert res["plugin_id"] == PLUGIN_ID
    assert res["result"]["model_count"] == 3
    models = res["result"]["models"]
    assert models["Order"]["kind"] == "dataclass"
    assert models["Payload"]["kind"] == "typeddict"
    assert models["State"]["kind"] == "enum"


def test_diff_schemas_breaking_and_compatible() -> None:
    res = handle_tool("diff_schemas", {"old_source": _OLD_SCHEMA, "new_source": _NEW_SCHEMA})
    assert res["ok"] is True
    assert res["result"]["compatible"] is False
    kinds = {item["kind"] for item in res["result"]["breaking"]}
    assert {
        "field_removed",
        "field_type_changed",
        "field_default_removed",
        "required_field_added",
        "made_frozen",
        "enum_variant_removed",
        "enum_value_changed",
    }.issubset(kinds)
    compat_kinds = {item["kind"] for item in res["result"]["compatible_changes"]}
    assert {"optional_field_added", "enum_variant_added"}.issubset(compat_kinds)


def test_check_schema_compat_clean_addition() -> None:
    v1 = "from dataclasses import dataclass\n@dataclass\nclass Item:\n    id: int\n"
    v2 = "from dataclasses import dataclass\n@dataclass\nclass Item:\n    id: int\n    tag: str = 'v1'\n"
    res = handle_tool("check_schema_compat", {"old_source": v1, "new_source": v2})
    assert res["ok"] is True
    assert res["result"]["compatible"] is True
    assert res["result"]["breaking_count"] == 0


def test_diff_enum_variants() -> None:
    res = handle_tool("diff_enum_variants", {"old_source": _OLD_SCHEMA, "new_source": _NEW_SCHEMA})
    assert res["ok"] is True
    assert res["result"]["breaking_count"] == 2
    assert res["result"]["added_count"] == 1


def test_format_schema_report() -> None:
    res = handle_tool("format_schema_report", {"old_source": _OLD_SCHEMA, "new_source": _NEW_SCHEMA})
    assert res["ok"] is True
    assert "## Schema Diff Report (BREAKING)" in res["result"]["markdown"]
    assert "### Breaking Changes" in res["result"]["markdown"]


def test_error_handling() -> None:
    assert handle_tool("nope", {})["ok"] is False
    assert handle_tool("extract_schemas", {"source": "class bad(:"})["ok"] is False
    assert handle_tool("diff_schemas", {"old_source": "x=1"})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert len(listed["tools"]) == 5
    payload = json.dumps({"old_source": "from enum import Enum\nclass Mode(Enum):\n    FAST = 1\n", "new_source": "from enum import Enum\nclass Mode(Enum):\n    FAST = 1\n    SAFE = 2\n"})
    assert main(["--tool", "check_schema_compat", "--args", payload]) == 0
    invoked = json.loads(capsys.readouterr().out)
    assert invoked["ok"] is True
    assert invoked["result"]["compatible"] is True
    assert main(["--tool", "extract_schemas", "--args", "{bad"]) == 1
