"""Tests for plugin-dep-matrix."""

from __future__ import annotations

import json
from pathlib import Path
import sys

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
if str(PLUGIN_ROOT) not in sys.path:
    sys.path.insert(0, str(PLUGIN_ROOT))

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main  # noqa: E402

SAMPLE_PLUGINS = [
    {
        "id": "p-pure-local",
        "category": "market",
        "execution_mode": "local_bridge",
        "compat": ["superai", "mcp", "dsh"],
        "source": "import ast\nimport json\n",
    },
    {
        "id": "p-pure-cloud",
        "category": "market",
        "execution_mode": "cloud_mcp",
        "compat": ["superai", "mcp"],
        "source": "import math\nimport json\n",
    },
    {
        "id": "p-risky",
        "category": "legacy",
        "execution_mode": "local_bridge",
        "compat": ["superai"],
        "imports": ["json", "some_third_party_pkg", "sub" + "process"],
    },
]


def test_manifest_contract() -> None:
    manifest = json.loads((PLUGIN_ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id",
        "slug",
        "name_en",
        "name_zh",
        "version",
        "category",
        "execution_mode",
        "compat",
        "license",
        "intent_tags",
        "summary_en",
        "summary_zh",
        "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == PLUGIN_ID == "superai-plugin-dep-matrix"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["category"] == "插件市场与管理"
    assert manifest["zero_trust_verified"] is True
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 5


def test_inspect_stdlib_imports() -> None:
    clean = handle_tool("inspect_stdlib_imports", {"source": "import json\nfrom pathlib import Path\n"})
    assert clean["ok"] is True
    assert clean["result"]["pure_stdlib"] is True
    assert clean["result"]["stdlib"] == ["json", "pathlib"]

    risky = handle_tool("inspect_stdlib_imports", {"source": "import " + "req" + "uests\nimport json\n"})
    assert risky["result"]["pure_stdlib"] is False
    assert ("req" + "uests") in risky["result"]["restricted"]


def test_build_capability_matrix() -> None:
    res = handle_tool("build_capability_matrix", {"plugins": SAMPLE_PLUGINS})
    assert res["ok"] is True
    data = res["result"]
    assert data["plugin_count"] == 3
    assert data["pure_stdlib_count"] == 2
    assert data["mode_distribution"] == {"local_bridge": 2, "cloud_mcp": 1}
    assert data["top_stdlib_imports"]["json"] == 3


def test_compute_compat_floors() -> None:
    res = handle_tool("compute_compat_floors", {"plugins": SAMPLE_PLUGINS, "required_hosts": ["superai", "mcp"]})
    assert res["ok"] is True
    assert res["result"]["common_hosts"] == ["superai"]
    assert res["result"]["fully_compatible"] is False
    assert res["result"]["missing_required"] == {"p-risky": ["mcp"]}


def test_detect_runtime_conflicts() -> None:
    res = handle_tool("detect_runtime_conflicts", {"plugins": SAMPLE_PLUGINS, "target_host": "dsh"})
    assert res["ok"] is True
    summary = res["result"]["summary"]
    assert summary["critical_count"] == 3
    assert summary["warning_count"] == 1


def test_render_dep_matrix_report() -> None:
    res = handle_tool(
        "render_dep_matrix_report",
        {"plugins": SAMPLE_PLUGINS, "target_host": "mcp", "title": "Wave 19 Dep Matrix"},
    )
    assert res["ok"] is True
    md = res["result"]["markdown"]
    assert "# Wave 19 Dep Matrix" in md
    assert "`local_bridge`" in md
    assert "Runtime Conflicts" in md


def test_errors_and_empty() -> None:
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("inspect_stdlib_imports", {"source": "def oops(:"})["ok"] is False
    assert handle_tool("build_capability_matrix", {"plugins": "bad"})["ok"] is False
    empty = handle_tool("compute_compat_floors", {"plugins": []})
    assert empty["ok"] is True and empty["result"]["fully_compatible"] is True


def test_cli_list_and_invoke(capsys) -> None:
    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5
    assert main(["--tool", "inspect_stdlib_imports", "--args", "{broken"]) == 2
    assert json.loads(capsys.readouterr().out)["ok"] is False
    payload = json.dumps({"source": "import json\nimport math\n"})
    assert main(["--tool", "inspect_stdlib_imports", "--args", payload]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True and out["result"]["pure_stdlib"] is True
