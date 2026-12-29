"""Tests for sbom-spdx-builder plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import sbom_spdx_builder as mod

REQUIRED_MANIFEST_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == REQUIRED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-sbom-spdx-builder"
    assert manifest["slug"] == "sbom-spdx-builder"
    assert manifest["category"] == "安全与权限"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True
    assert 6 <= len(manifest["intent_tags"]) <= 10


def test_generate_spdx_from_all_ecosystems() -> None:
    manifests = {
        "requirements.txt": "Flask[async]==3.0.3\n# comment\nclick>=8.1.0; python_version>='3.10'\n",
        "pyproject.toml": '[project]\nname="svc"\nversion="1.2.0"\nlicense="MIT"\ndependencies=["pydantic==2.7.0"]\n[project.optional-dependencies]\ndev=["pytest==8.2.0"]\n',
        "package.json": json.dumps({
            "dependencies": {"@scope/ui": "1.0.0", "lodash": "4.17.21"},
            "devDependencies": {"vitest": "^1.6.0"},
        }),
        "Cargo.toml": '[package]\nname="engine"\nversion="0.4.0"\n[dependencies]\nserde = "1.0.200"\ntokio = { version = "1.37.0", optional = true }\n',
    }
    res = mod.generate_sbom(manifests, fmt="spdx", license_map={"flask": "BSD-3-Clause", "serde": "MIT OR Apache-2.0"})
    assert res["spdxVersion"] == "SPDX-2.3"
    assert res["dataLicense"] == "CC0-1.0"
    assert len(res["packages"]) == 10  # 1 root + 9 deps
    purls = [r["referenceLocator"] for p in res["packages"] for r in p.get("externalRefs", [])]
    assert "pkg:pypi/flask@3.0.3" in purls
    assert "pkg:npm/%40scope/ui@1.0.0" in purls
    assert "pkg:cargo/serde@1.0.200" in purls


def test_generate_cyclonedx_lite() -> None:
    out = mod.handle_tool("generate_sbom", {
        "manifests": {"package.json": json.dumps({"name": "web", "version": "2.0.0", "dependencies": {"zod": "3.23.8"}})},
        "format": "cyclonedx",
        "license_map": {"zod": "MIT"},
    })
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["tool"] == "generate_sbom"
    doc = out["result"]
    assert doc["bomFormat"] == "CycloneDX"
    assert doc["components"][0]["licenses"][0]["expression"] == "MIT"
    assert len(doc["components"][0]["hashes"][0]["content"]) == 64


def test_audit_licenses_policy_gate() -> None:
    comps = [
        {"name": "flask", "version": "3.0.3", "ecosystem": "pypi", "license": "BSD-3-Clause"},
        {"name": "gpl-lib", "version": "1.0.0", "ecosystem": "cargo", "license": "GPL-3.0-only"},
        {"name": "dual-lib", "version": "2.0.0", "ecosystem": "cargo", "license": "MIT OR Apache-2.0"},
        {"name": "mystery", "version": "0.1.0", "ecosystem": "npm", "license": "NOASSERTION"},
        {"name": "mpl-lib", "version": "0.9.0", "ecosystem": "npm", "license": "MPL-2.0"},
    ]
    res = mod.audit_licenses(components=comps, policy={"fail_on_copyleft": True, "fail_on_unknown": False})
    assert res["verdict"] == "fail"
    assert res["category_counts"]["permissive"] == 2
    assert res["category_counts"]["strong_copyleft"] == 1
    assert res["category_counts"]["weak_copyleft"] == 1
    assert res["category_counts"]["unknown"] == 1
    assert len(res["violations"]) == 1
    assert res["violations"][0]["name"] == "gpl-lib"


def test_audit_licenses_allow_and_deny() -> None:
    res = mod.audit_licenses(
        components=[{"name": "a", "license": "MIT"}, {"name": "b", "license": "Apache-2.0"}],
        policy={"allow": ["MIT", "Apache-2.0"], "deny": ["Apache-2.0"]},
    )
    assert res["verdict"] == "fail"
    assert res["violations"][0]["reason"] == "denied_by_policy"


def test_diff_sboms_spdx_changes_and_license_drift() -> None:
    before = mod.generate_sbom(
        {"requirements.txt": "flask==3.0.0\noldpkg==1.0.0\nkeep==2.0.0\n"},
        license_map={"flask": "BSD-3-Clause", "keep": "MIT"},
    )
    after = mod.generate_sbom(
        {"requirements.txt": "flask==3.0.3\nnewpkg==0.5.0\nkeep==1.9.0\n"},
        license_map={"flask": "BSD-3-Clause", "keep": "GPL-3.0-only", "newpkg": "MIT"},
    )
    diff = mod.diff_sboms(before, after)
    assert diff["summary"]["added"] == 1
    assert diff["summary"]["removed"] == 1
    assert diff["summary"]["upgraded"] == 1
    assert diff["summary"]["downgraded"] == 1
    assert diff["summary"]["license_drift"] == 1
    assert diff["license_drift"][0]["to_category"] == "strong_copyleft"


def test_diff_sboms_cyclonedx() -> None:
    before = mod.generate_sbom({"package.json": json.dumps({"dependencies": {"zod": "3.22.0"}})}, fmt="cyclonedx")
    after = mod.generate_sbom({"package.json": json.dumps({"dependencies": {"zod": "3.23.0"}})}, fmt="cyclonedx")
    diff = mod.diff_sboms(before, after)
    assert diff["upgraded"][0]["name"] == "zod"
    assert diff["upgraded"][0]["to"] == "3.23.0"


def test_build_component_graph_duplicates() -> None:
    manifests = {
        "requirements.txt": "yaml==1.0.0\nclick==8.1.7\n",
        "package.json": json.dumps({"dependencies": {"yaml": "2.4.0"}}),
    }
    graph = mod.build_component_graph(manifests, project_name="mono")
    assert graph["node_count"] == 4
    assert graph["edge_count"] == 3
    assert "yaml" in graph["duplicate_packages"]
    assert graph["ecosystem_counts"] == {"pypi": 2, "npm": 1}


def test_compute_purl_and_hashes() -> None:
    res = mod.compute_purl_and_hashes([
        {"ecosystem": "pypi", "name": "My_Pkg.Core", "version": "1.2.3"},
        {"ecosystem": "npm", "name": "@org/tool", "version": "0.1.0"},
        {"ecosystem": "cargo", "name": "Serde_Json", "version": "1.0.1"},
    ])
    assert res["count"] == 3
    assert res["components"][0]["purl"] == "pkg:pypi/my-pkg-core@1.2.3"
    assert res["components"][1]["purl"] == "pkg:npm/%40org/tool@0.1.0"
    assert res["components"][2]["purl"] == "pkg:cargo/serde-json@1.0.1"
    assert len(res["components"][0]["hashes"]["SHA512"]) == 128


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown_tool", {})["ok"] is False
    assert mod.handle_tool("generate_sbom", {"manifests": {}})["ok"] is False
    assert mod.handle_tool("generate_sbom", {"manifests": {"notes.md": "hi"}})["ok"] is False
    assert mod.handle_tool("generate_sbom", {"manifests": {"pyproject.toml": "[broken"}})["ok"] is False
    assert mod.handle_tool("diff_sboms", {"before": {}, "after": {}})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main([
        "--tool", "compute_purl_and_hashes",
        "--args", json.dumps({"components": [{"ecosystem": "pypi", "name": "Flask", "version": "3.0.3"}]}),
    ]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["components"][0]["purl"] == "pkg:pypi/flask@3.0.3"
    assert mod.main(["--tool", "compute_purl_and_hashes", "--args", "{bad"]) == 2
