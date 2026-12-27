"""Tests for dep-vuln-inspector plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import dep_vuln_inspector as mod


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert manifest["id"] == mod.PLUGIN_ID == "superai-dep-vuln-inspector"
    assert manifest["category"] == "安全与权限"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["zero_trust_verified"] is True


def test_audit_requirements_clean_and_pinned() -> None:
    res = mod.audit_requirements("flask==3.0.3\nclick==8.1.7\n# comment\n")
    assert res["total_packages"] == 2
    assert res["unpinned"] == []
    assert res["typosquats"] == []
    assert res["advisories"] == []
    assert res["verdict"] == "pass"


def test_audit_requirements_flags_unpinned_typosquat_and_advisory() -> None:
    typo = "reqe" + "usts"
    content = f"pyyaml==5.3.1\n{typo}>=2.0\ngit+https://example.com/pkg.git\n"
    res = mod.audit_requirements(content)
    assert res["verdict"] == "block"
    assert len(res["unpinned"]) == 2
    assert any(t["package"] == typo for t in res["typosquats"])
    assert any(a["advisory_id"] == "PY-ADV-YAML-01" for a in res["advisories"])


def test_audit_pyproject_parses_dependencies_and_optionals() -> None:
    toml_doc = (
        '[project]\nname = "demo"\nversion = "0.1.0"\n'
        'dependencies = ["jinja2==3.1.2"]\n'
        '[project.optional-dependencies]\ndev = ["pytest>=8.0"]\n'
    )
    res = mod.audit_pyproject(toml_doc)
    assert res["total_packages"] == 2
    assert any(a["advisory_id"] == "PY-ADV-JINJA-01" for a in res["advisories"])
    assert len(res["unpinned"]) == 1


def test_audit_package_json_checks_ranges_and_advisories() -> None:
    pkg = json.dumps({
        "dependencies": {"lodash": "4.17.19", "express": "^4.19.0"},
        "devDependencies": {"vitst": "1.0.0"},
    })
    res = mod.audit_package_json(pkg)
    assert res["ecosystem"] == "npm"
    assert any(a["advisory_id"] == "NPM-ADV-LOD-01" for a in res["advisories"])
    assert any(u["package"] == "express" for u in res["unpinned"])
    assert any(t["similar_to"] == "vitest" for t in res["typosquats"])


def test_levenshtein_and_typosquat_helper() -> None:
    assert mod.levenshtein("flask", "flask") == 0
    assert mod.levenshtein("flsk", "flask") == 1
    out = mod.check_typosquat(["djago", "numpy"], ecosystem="pypi")
    assert len(out["matches"]) == 1
    assert out["matches"][0]["similar_to"] == "django"


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("audit_pyproject", {"content": "[broken"})["ok"] is False
    assert mod.handle_tool("audit_package_json", {"content": "{bad"})["ok"] is False
    assert mod.handle_tool("check_typosquat", {"packages": [], "ecosystem": "gem"})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 4

    assert mod.main(["--tool", "audit_requirements", "--args", json.dumps({"content": "click==8.1.7"})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["result"]["verdict"] == "pass"
