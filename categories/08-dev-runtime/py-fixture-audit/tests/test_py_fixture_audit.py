"""Tests for py-fixture-audit plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import py_fixture_audit as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}


def test_manifest_strict_schema() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-py-fixture-audit"
    assert manifest["category"] == "开发与运行时"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["license"] == "MIT"
    assert manifest["zero_trust_verified"] is True
    assert 6 <= len(manifest["intent_tags"]) <= 10


def test_audit_fixtures_detects_all_rules() -> None:
    files = {
        "conftest.py": (
            "import pytest\n"
            "@pytest.fixture\n"
            "def db_conn():\n    return object()\n"
            "@pytest.fixture(scope='session')\n"
            "def shared_cache(db_conn):\n    return {}\n"
            "@pytest.fixture(autouse=True)\n"
            "def auto_setup():\n    yield\n"
            "@pytest.fixture\n"
            "def dead_fixture():\n    return 1\n"
        ),
        "test_api.py": (
            "import pytest\n"
            "@pytest.fixture\n"
            "def db_conn():\n    yield object()\n"
            "def test_ok(shared_cache):\n    assert shared_cache is not None\n"
        ),
    }
    out = mod.handle_tool("audit_fixtures", {"files": files})
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    codes = {f["code"] for f in out["result"]["findings"]}
    assert {"FX001", "FX002", "FX003", "FX004", "FX005", "FX006"}.issubset(codes)


def test_clean_fixture_suite_gets_grade_a() -> None:
    files = {
        "test_clean.py": (
            "import pytest\n"
            "@pytest.fixture\n"
            "def sample_value():\n    return 42\n"
            "def test_val(sample_value):\n    assert sample_value == 42\n"
        )
    }
    out = mod.handle_tool("audit_fixtures", {"files": files})
    assert out["ok"] is True
    assert out["result"]["score"] == 100
    assert out["result"]["grade"] == "A"


def test_build_fixture_graph_and_consumers() -> None:
    files = {
        "test_g.py": (
            "import pytest\n"
            "@pytest.fixture\n"
            "def base():\n    return 1\n"
            "@pytest.fixture\n"
            "def derived(base):\n    return base + 1\n"
            "def test_use(derived):\n    assert derived == 2\n"
        )
    }
    out = mod.handle_tool("build_fixture_graph", {"files": files})
    assert out["ok"] is True
    by_name = {f["name"]: f for f in out["result"]["fixtures"]}
    assert "fixture:derived" in by_name["base"]["consumers"]
    assert "test_g.py::test_use" in by_name["derived"]["consumers"]


def test_find_unused_and_scope_mismatch_filters() -> None:
    files = {
        "test_f.py": (
            "import pytest\n"
            "@pytest.fixture(scope='function')\n"
            "def fn_fix():\n    return 1\n"
            "@pytest.fixture(scope='module')\n"
            "def mod_fix(fn_fix):\n    return fn_fix\n"
            "@pytest.fixture\n"
            "def unused_one():\n    return 9\n"
            "def test_x(mod_fix):\n    assert mod_fix == 1\n"
        )
    }
    assert mod.handle_tool("find_unused_fixtures", {"files": files})["result"]["count"] == 1
    assert mod.handle_tool("check_scope_mismatches", {"files": files})["result"]["count"] == 1


def test_explain_rule_and_errors() -> None:
    assert mod.handle_tool("explain_rule", {})["result"]["count"] == 6
    assert mod.handle_tool("explain_rule", {"code": "fx003"})["ok"] is True
    assert mod.handle_tool("explain_rule", {"code": "FX999"})["ok"] is False
    assert mod.handle_tool("audit_fixtures", {"files": {}})["ok"] is False
    assert mod.handle_tool("audit_fixtures", {"files": {"bad.py": "def (:"}})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == mod.PLUGIN_ID
    assert len(listed["tools"]) == 5

    files = {"t.py": "import pytest\n@pytest.fixture\ndef v():\n    return 1\ndef test_v(v):\n    assert v == 1\n"}
    assert mod.main(["--tool", "audit_fixtures", "--args", json.dumps({"files": files})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["grade"] == "A"


def test_class_based_tests_count_as_consumers() -> None:
    files = {
        "test_cls.py": (
            "import pytest\n"
            "@pytest.fixture\n"
            "def item():\n    return 'x'\n"
            "class TestItems:\n"
            "    def test_one(self, item):\n        assert item == 'x'\n"
        )
    }
    assert mod.handle_tool("find_unused_fixtures", {"files": files})["result"]["count"] == 0
