"""Tests for dep-graph-cycles plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import dep_graph_cycles as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}


def test_manifest_strict_schema() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-dep-graph-cycles"
    assert manifest["category"] == "开发与运行时"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["license"] == "MIT"
    assert manifest["zero_trust_verified"] is True
    assert 6 <= len(manifest["intent_tags"]) <= 10


def test_build_import_graph_relative_and_external() -> None:
    files = {
        "pkg/__init__.py": "",
        "pkg/core.py": "import json\n",
        "pkg/service.py": "from . import core\nfrom .util import helper\n",
        "pkg/util.py": "import math\ndef helper():\n    return math.pi\n",
    }
    out = mod.handle_tool("build_import_graph", {"files": files})
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["tool"] == "build_import_graph"
    edges = {(e["source"], e["target"]) for e in out["result"]["edges"]}
    assert ("pkg.service", "pkg.core") in edges
    assert ("pkg.service", "pkg.util") in edges


def test_detect_cycles_tarjan_scc() -> None:
    files = {
        "a.py": "import b\n",
        "b.py": "import c\n",
        "c.py": "import a\n",
        "d.py": "import a\n",
    }
    out = mod.handle_tool("detect_cycles", {"files": files})
    assert out["ok"] is True
    res = out["result"]
    assert res["has_cycles"] is True
    assert res["cycle_count"] == 1
    cyc = res["cycles"][0]
    assert cyc["modules"] == ["a", "b", "c"]
    assert len(cyc["break_suggestions"]) >= 1


def test_type_checking_guard_ignored_by_default() -> None:
    files = {
        "a.py": "from typing import TYPE_CHECKING\nif TYPE_CHECKING:\n    import b\n",
        "b.py": "import a\n",
    }
    default_out = mod.detect_cycles(files, include_type_checking=False)
    strict_out = mod.detect_cycles(files, include_type_checking=True)
    assert default_out["has_cycles"] is False
    assert strict_out["has_cycles"] is True


def test_compute_metrics_instability_and_blast_radius() -> None:
    files = {
        "core.py": "",
        "svc.py": "import core\n",
        "api.py": "import svc\nimport core\n",
        "lonely.py": "",
    }
    out = mod.handle_tool("compute_metrics", {"files": files})
    assert out["ok"] is True
    data = out["result"]
    assert data["is_dag"] is True
    by_mod = {m["module"]: m for m in data["modules"]}
    assert by_mod["core"]["fan_in"] == 2
    assert by_mod["core"]["instability"] == 0.0
    assert by_mod["core"]["blast_radius"] == 2
    assert by_mod["api"]["instability"] == 1.0
    assert by_mod["lonely"]["role"] == "orphan"


def test_check_layering_detects_violations() -> None:
    files = {
        "domain/user.py": "from api import views\n",
        "service/auth.py": "from domain import user\n",
        "api/views.py": "from service import auth\n",
    }
    rules = {
        "layers": ["domain", "service", "api"],
        "direction": "top_down",
        "forbidden": [{"from": "api", "to": "domain"}],
    }
    out = mod.handle_tool("check_layering", {"files": files, "rules": rules})
    assert out["ok"] is True
    assert out["result"]["compliant"] is False
    assert out["result"]["violations"][0]["source"] == "domain.user"
    assert out["result"]["violations"][0]["target"] == "api.views"


def test_export_mermaid_highlights_cycle_edges() -> None:
    files = {"x.py": "import y\n", "y.py": "import x\n"}
    out = mod.handle_tool("export_mermaid", {"files": files, "highlight_cycles": True})
    assert out["ok"] is True
    assert "flowchart LR" in out["result"]["mermaid"]
    assert "linkStyle" in out["result"]["mermaid"]
    assert out["result"]["cycle_edge_count"] == 2


def test_error_handling_invalid_inputs() -> None:
    assert mod.handle_tool("build_import_graph", {"files": {}})["ok"] is False
    assert mod.handle_tool("detect_cycles", {"files": {"bad.py": "def (:"}})["ok"] is False
    assert mod.handle_tool("check_layering", {"files": {"a.py": ""}, "rules": "bad"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == mod.PLUGIN_ID
    assert len(listed["tools"]) == 5

    args = json.dumps({"files": {"a.py": "import b\n", "b.py": "\n"}})
    assert mod.main(["--tool", "compute_metrics", "--args", args]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["is_dag"] is True
