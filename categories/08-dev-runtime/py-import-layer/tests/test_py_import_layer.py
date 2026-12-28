"""Tests for superai-py-import-layer."""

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

_LAYERS = ["api", "service", "domain"]


def test_manifest_contract() -> None:
    data = json.loads((PLUGIN_DIR / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(data.keys()) == EXPECTED_MANIFEST_KEYS
    assert data["id"] == PLUGIN_ID == "superai-py-import-layer"
    assert data["slug"] == "py-import-layer"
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


def test_check_layer_rules_clean_passes() -> None:
    modules = [
        {"module": "app.api.routes", "source": "from app.service import orders\n"},
        {"module": "app.service.orders", "source": "from app.domain import models\n"},
        {"module": "app.domain.models", "source": "import dataclasses\n"},
    ]
    res = handle_tool("check_layer_rules", {"layers": _LAYERS, "modules": modules})
    assert res["ok"] is True
    assert res["plugin_id"] == PLUGIN_ID
    assert res["result"]["compliant"] is True
    assert res["result"]["violation_count"] == 0
    assert res["result"]["score"] == 100


def test_check_layer_rules_detects_upward_forbidden_and_same() -> None:
    modules = [
        {"module": "app.domain.user", "source": "from ..api import routes\n"},
        {"module": "app.api.routes", "source": "from app.domain import user\n"},
        {"module": "app.service.a", "source": "from app.service import b\n"},
    ]
    res = handle_tool(
        "check_layer_rules",
        {
            "layers": _LAYERS,
            "modules": modules,
            "forbidden_edges": [["api", "domain"]],
            "allow_same_layer": False,
        },
    )
    assert res["ok"] is True
    rules = {v["rule"] for v in res["result"]["violations"]}
    assert rules == {"LY001", "LY002", "LY003"}
    assert res["result"]["compliant"] is False


def test_build_layer_graph() -> None:
    modules = [
        {"module": "app.api.web", "source": "from app.service import core\n"},
        {"module": "app.service.core", "source": "from app.domain import entity\n"},
        {"module": "app.utils.helpers", "source": "import json\n"},
    ]
    res = handle_tool("build_layer_graph", {"layers": _LAYERS, "modules": modules})
    assert res["ok"] is True
    assert len(res["result"]["layer_edges"]) == 2
    assert res["result"]["unclassified_modules"] == ["app.utils.helpers"]


def test_find_layer_violations() -> None:
    modules = [{"module": "app.domain.order", "source": "from app.service import billing\n"}]
    res = handle_tool("find_layer_violations", {"layers": _LAYERS, "modules": modules})
    assert res["ok"] is True
    assert res["result"]["violation_count"] == 1
    assert res["result"]["violations"][0]["from_layer"] == "domain"
    assert res["result"]["violations"][0]["to_layer"] == "service"


def test_render_layer_mermaid() -> None:
    modules = [
        {"module": "app.api.web", "source": "from app.service import core\n"},
        {"module": "app.domain.entity", "source": "from app.api import web\n"},
    ]
    res = handle_tool("render_layer_mermaid", {"layers": _LAYERS, "modules": modules})
    assert res["ok"] is True
    md = res["result"]["mermaid"]
    assert md.startswith("flowchart LR")
    assert "-->" in md
    assert "-.->" in md


def test_score_layer_coupling() -> None:
    modules = [
        {"module": "app.api.web", "source": "from app.service import core\n"},
        {"module": "app.service.core", "source": "from app.domain import entity\n"},
    ]
    res = handle_tool("score_layer_coupling", {"layers": _LAYERS, "modules": modules})
    assert res["ok"] is True
    by_name = {row["layer"]: row for row in res["result"]["layers"]}
    assert by_name["api"]["instability"] == 1.0
    assert by_name["domain"]["instability"] == 0.0
    assert by_name["service"]["instability"] == 0.5


def test_error_handling() -> None:
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("check_layer_rules", {"layers": ["only_one"], "modules": []})["ok"] is False
    assert handle_tool("check_layer_rules", {"layers": ["a", "a"], "modules": [{"module": "a", "source": ""}]})["ok"] is False
    assert handle_tool("check_layer_rules", {"layers": _LAYERS, "modules": [{"module": "app.api.x", "source": "def bad(:"}]})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert len(listed["tools"]) == 5
    payload = json.dumps({
        "layers": _LAYERS,
        "modules": [{"module": "app.api.v1", "source": "from app.service import s\n"}],
    })
    assert main(["--tool", "check_layer_rules", "--args", payload]) == 0
    invoked = json.loads(capsys.readouterr().out)
    assert invoked["ok"] is True
    assert invoked["result"]["compliant"] is True
    assert main(["--tool", "check_layer_rules", "--args", "{bad"]) == 1
