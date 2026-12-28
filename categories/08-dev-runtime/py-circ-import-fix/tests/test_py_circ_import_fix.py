"""Tests for py-circ-import-fix plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import py_circ_import_fix as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}


def test_manifest_strict_schema() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-py-circ-import-fix"
    assert manifest["category"] == "开发与运行时"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["license"] == "MIT"
    assert manifest["zero_trust_verified"] is True
    assert 6 <= len(manifest["intent_tags"]) <= 10


def test_classify_edge_usage_annotation_vs_runtime() -> None:
    src = (
        "from typing import Any\n"
        "from models import User\n"
        "from utils import helper\n"
        "import unused_mod\n"
        "def run(u: User) -> Any:\n"
        "    return helper(u)\n"
    )
    out = mod.handle_tool("classify_edge_usage", {"source": src})
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    by_sym = {b["symbol"]: b["usage"] for b in out["result"]["bindings"]}
    assert by_sym["User"] == "annotation_only"
    assert by_sym["helper"] == "runtime"
    assert by_sym["unused_mod"] == "unused"


def test_plan_remediation_prefers_type_checking_cut() -> None:
    files = {
        "a.py": "from b import B\ndef fn(x: B) -> int:\n    return 1\n",
        "b.py": "from a import fn\nclass B:\n    pass\nVAL = fn(None)\n",
    }
    out = mod.handle_tool("plan_remediation", {"files": files})
    assert out["ok"] is True
    res = out["result"]
    assert res["cycle_count_before"] == 1
    assert res["cut_count"] == 1
    assert res["is_fix_acyclic"] is True
    assert res["remediation_steps"][0]["strategy"] == "move_to_type_checking"
    assert "TYPE_CHECKING" in res["remediation_steps"][0]["patch_preview"]


def test_find_init_cycles_isolates_reexport() -> None:
    files = {
        "pkg/__init__.py": "from .core import run\n",
        "pkg/core.py": "import pkg\ndef run():\n    return pkg\n",
    }
    out = mod.handle_tool("find_init_cycles", {"files": files})
    assert out["ok"] is True
    assert out["result"]["init_cycle_count"] == 1


def test_compute_cut_set_and_simulate_fix() -> None:
    files = {
        "a.py": "import b\nb.x()\n",
        "b.py": "import c\nc.y()\n",
        "c.py": "import a\na.z()\n",
    }
    cut = mod.handle_tool("compute_cut_set", {"files": files})
    assert cut["ok"] is True
    edges = [[e["source"], e["target"]] for e in cut["result"]["cut_edges"]]
    sim = mod.handle_tool("simulate_fix", {"files": files, "remove_edges": edges})
    assert sim["ok"] is True
    assert sim["result"]["is_acyclic"] is True


def test_acyclic_graph_needs_zero_cuts() -> None:
    files = {"core.py": "X = 1\n", "app.py": "from core import X\n"}
    out = mod.plan_remediation(files)
    assert out["cycle_count_before"] == 0
    assert out["cut_count"] == 0
    assert out["is_fix_acyclic"] is True


def test_error_handling_invalid_inputs() -> None:
    assert mod.handle_tool("plan_remediation", {"files": {}})["ok"] is False
    assert mod.handle_tool("plan_remediation", {"files": {"bad.py": "def (:"}})["ok"] is False
    assert mod.handle_tool("simulate_fix", {"files": {"a.py": ""}, "remove_edges": "bad"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == mod.PLUGIN_ID
    assert len(listed["tools"]) == 5

    args = json.dumps({"files": {"a.py": "import b\n", "b.py": "import a\n"}})
    assert mod.main(["--tool", "compute_cut_set", "--args", args]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["cut_count"] == 1
