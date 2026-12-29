"""Tests for supply-hash-verify plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import supply_hash_verify as mod

REQUIRED_MANIFEST_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == REQUIRED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-supply-hash-verify"
    assert manifest["slug"] == "supply-hash-verify"
    assert manifest["category"] == "安全与权限"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_hash_artifacts_sha256_and_sha512() -> None:
    res = mod.hash_artifacts({"b.txt": "beta", "a.txt": "alpha"})
    assert res["count"] == 2
    assert [a["name"] for a in res["artifacts"]] == ["a.txt", "b.txt"]
    assert len(res["artifacts"][0]["sha256"]) == 64
    assert len(res["artifacts"][0]["sha512"]) == 128


def test_generate_and_verify_manifest_pass_and_tamper() -> None:
    arts = {"bin/app": "binary-v1", "README.txt": "notes"}
    gen = mod.generate_checksum_manifest(arts, algorithm="sha256")
    assert gen["count"] == 2
    assert gen["manifest_text"].splitlines()[0].endswith("README.txt")

    ok = mod.verify_checksum_manifest(gen["manifest_text"], artifacts=arts)
    assert ok["verdict"] == "pass"
    assert len(ok["matched"]) == 2

    tampered = mod.verify_checksum_manifest(
        gen["manifest_text"],
        artifacts={"bin/app": "binary-v1-modified", "extra.txt": "surprise"},
    )
    assert tampered["verdict"] == "fail"
    assert tampered["missing"] == ["README.txt"]
    assert tampered["extra"] == ["extra.txt"]
    assert tampered["tampered"][0]["name"] == "bin/app"


def test_verify_manifest_sha512_with_precomputed_digests() -> None:
    gen = mod.generate_checksum_manifest({"pkg.tgz": "content"}, algorithm="sha512")
    res = mod.verify_checksum_manifest(gen["manifest_text"], digests=gen["entries"])
    assert res["algorithm"] == "sha512"
    assert res["verdict"] == "pass"


def test_verify_slsa_v1_provenance_pass_and_fail() -> None:
    gen = mod.generate_checksum_manifest({"release.bin": "payload"})
    digest = gen["entries"]["release.bin"]
    prov = {
        "_type": "https://in-toto.io/Statement/v1",
        "subject": [{"name": "release.bin", "digest": {"sha256": digest}}],
        "predicateType": "https://slsa.dev/provenance/v1",
        "predicate": {
            "buildDefinition": {
                "buildType": "https://example.org/ci/build/v1",
                "externalParameters": {"source": {"uri": "https://example.com/org/repo"}},
            },
            "runDetails": {"builder": {"id": "https://example.org/builders/trusted"}},
        },
    }
    ok = mod.verify_slsa_provenance(
        prov,
        expected_digests={"release.bin": digest},
        trusted_builders=["https://example.org/builders/trusted"],
        expected_source_repo="https://example.com/org/repo",
    )
    assert ok["verdict"] == "pass"
    assert ok["schema_version"] == "v1"

    bad = mod.verify_slsa_provenance(
        prov,
        expected_digests={"release.bin": "0" * 64},
        trusted_builders=["https://example.org/builders/other"],
        expected_source_repo="https://example.org/different/repo",
    )
    assert bad["verdict"] == "fail"
    assert len(bad["digest_mismatches"]) == 1
    assert len(bad["errors"]) >= 3


def test_verify_slsa_v02_provenance() -> None:
    digest = "a" * 64
    prov = {
        "_type": "https://in-toto.io/Statement/v0.1",
        "subject": [{"name": "lib.whl", "digest": {"sha256": digest}}],
        "predicateType": "https://slsa.dev/provenance/v0.2",
        "predicate": {
            "builder": {"id": "https://example.org/b1"},
            "buildType": "https://example.org/bt",
            "invocation": {"configSource": {"uri": "https://example.com/r1"}},
        },
    }
    res = mod.verify_slsa_provenance(prov, expected_digests={"lib.whl": digest})
    assert res["verdict"] == "pass"
    assert res["schema_version"] == "v0.2"


def test_diff_manifests() -> None:
    m1 = mod.generate_checksum_manifest({"keep.txt": "1", "mod.txt": "a", "old.txt": "x"})["manifest_text"]
    m2 = mod.generate_checksum_manifest({"keep.txt": "1", "mod.txt": "b", "new.txt": "y"})["manifest_text"]
    diff = mod.diff_manifests(m1, m2)
    assert diff["unchanged_count"] == 1
    assert diff["summary"]["added"] == 1
    assert diff["summary"]["removed"] == 1
    assert diff["summary"]["modified"] == 1
    assert diff["added"][0]["name"] == "new.txt"


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("hash_artifacts", {"artifacts": {}})["ok"] is False
    assert mod.handle_tool("verify_checksum_manifest", {"manifest": "bad"})["ok"] is False
    assert mod.handle_tool("verify_slsa_provenance", {"provenance": "{bad"})["ok"] is False

    out = mod.handle_tool("generate_checksum_manifest", {"artifacts": {"f.txt": "hi"}})
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["tool"] == "generate_checksum_manifest"

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "hash_artifacts", "--args", json.dumps({"artifacts": {"f": "abc"}})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["count"] == 1
    assert mod.main(["--tool", "hash_artifacts", "--args", "{bad"]) == 2
