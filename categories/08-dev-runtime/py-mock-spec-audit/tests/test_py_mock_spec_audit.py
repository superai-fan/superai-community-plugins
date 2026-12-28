"""Tests for superai-py-mock-spec-audit."""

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
    assert data["id"] == PLUGIN_ID == "superai-py-mock-spec-audit"
    assert data["slug"] == "py-mock-spec-audit"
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


def test_audit_mock_hygiene_detects_all_rules() -> None:
    source = (
        "from unittest.mock import MagicMock, Mock, patch\n"
        "@patch('pkg.mod.sub.deep._internal', create=True)\n"
        "def test_heavy(mock_internal):\n"
        "    a = MagicMock()\n"
        "    b = Mock(return_value=MagicMock())\n"
        "    c = Mock(side_effect=lambda: Mock())\n"
        "    d = MagicMock()\n"
        "    a.run()\n"
        "    with patch('os.path.join'):\n"
        "        pass\n"
    )
    res = handle_tool("audit_mock_hygiene", {"source": source, "max_mocks_per_test": 4, "max_patch_depth": 4})
    assert res["ok"] is True
    assert res["plugin_id"] == PLUGIN_ID
    assert res["tool"] == "audit_mock_hygiene"
    rules = set(res["result"]["by_rule"].keys())
    assert {"MS001", "MS002", "MS003", "MS004", "MS005", "MS006", "MS007"}.issubset(rules)
    assert res["result"]["score"] < 40


def test_audit_mock_hygiene_clean_spec_passes() -> None:
    source = (
        "from unittest.mock import Mock, patch\n"
        "class Worker:\n"
        "    def run(self):\n"
        "        return 1\n"
        "@patch('app.svc.Worker', autospec=True)\n"
        "def test_clean(mock_worker):\n"
        "    helper = Mock(spec_set=Worker)\n"
        "    helper.run()\n"
        "    helper.run.assert_called_once()\n"
        "    assert mock_worker is not None\n"
    )
    res = handle_tool("audit_mock_hygiene", {"source": source})
    assert res["ok"] is True
    assert res["result"]["finding_count"] == 0
    assert res["result"]["score"] == 100


def test_audit_mock_batch_ranking() -> None:
    files = [
        {
            "path": "tests/test_good.py",
            "source": "from unittest.mock import Mock\ndef test_ok():\n    m = Mock(spec_set=int)\n    assert m is not None\n",
        },
        {
            "path": "tests/test_bad.py",
            "source": "from unittest.mock import MagicMock, patch\n@patch('a.b.c.d.e')\ndef test_x(p):\n    m = MagicMock()\n",
        },
    ]
    res = handle_tool("audit_mock_batch", {"files": files})
    assert res["ok"] is True
    ranked = res["result"]["ranked_files"]
    assert len(ranked) == 2
    assert ranked[0]["path"] == "tests/test_bad.py"
    assert ranked[0]["score"] < ranked[1]["score"]


def test_extract_patch_inventory() -> None:
    source = (
        "from unittest.mock import Mock, patch\n"
        "def test_inv(monkeypatch):\n"
        "    monkeypatch.setattr('app.cfg', 'MODE', 'test')\n"
        "    m = Mock(spec=dict)\n"
        "    with patch.object(m, 'get', autospec=True):\n"
        "        pass\n"
    )
    res = handle_tool("extract_patch_inventory", {"source": source})
    assert res["ok"] is True
    assert res["result"]["total"] == 3
    assert res["result"]["by_kind"]["mock_ctor"] == 1
    assert res["result"]["by_kind"]["patch"] == 1
    assert res["result"]["by_kind"]["monkeypatch"] == 1


def test_score_mock_density() -> None:
    source = (
        "from unittest.mock import Mock\n"
        "def test_dense():\n"
        "    m1 = Mock(spec_set=int)\n"
        "    m2 = Mock(spec_set=int)\n"
        "    m3 = Mock(spec_set=int)\n"
        "    m1.assert_called()\n"
    )
    res = handle_tool("score_mock_density", {"source": source, "max_mocks_per_test": 2})
    assert res["ok"] is True
    assert res["result"]["over_mocked_tests"] == 1
    row = res["result"]["tests"][0]
    assert row["density_tier"] == "high"
    assert row["bound_mocks"] == 3
    assert row["asserted_mocks"] == 1
    assert row["assertion_ratio"] == 0.33


def test_suggest_mock_fixes() -> None:
    source = "from unittest.mock import MagicMock\ndef test_f():\n    svc = MagicMock()\n    svc.go()\n"
    res = handle_tool("suggest_mock_fixes", {"source": source})
    assert res["ok"] is True
    rules = {s["rule"] for s in res["result"]["suggestions"]}
    assert "MS001" in rules
    assert "MS003" in rules
    assert any("spec_set=" in s["suggested_change"] for s in res["result"]["suggestions"])


def test_error_handling() -> None:
    assert handle_tool("unknown_tool", {})["ok"] is False
    assert handle_tool("audit_mock_hygiene", {"source": "def broken(:"})["ok"] is False
    assert handle_tool("audit_mock_batch", {"files": []})["ok"] is False
    assert handle_tool("audit_mock_hygiene", {"source": "x = 1", "max_mocks_per_test": 0})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert len(listed["tools"]) == 5
    payload = json.dumps({"source": "def test_empty():\n    assert 1 == 1\n"})
    assert main(["--tool", "audit_mock_hygiene", "--args", payload]) == 0
    invoked = json.loads(capsys.readouterr().out)
    assert invoked["ok"] is True
    assert invoked["result"]["score"] == 100
    assert main(["--tool", "audit_mock_hygiene", "--args", "{bad"]) == 1
