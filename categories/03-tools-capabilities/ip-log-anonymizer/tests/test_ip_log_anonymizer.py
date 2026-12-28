"""Tests for ip-log-anonymizer plugin (RFC 5737 / RFC 3849 documentation IPs only)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import ip_log_anonymizer as mod

SAMPLE_LOG = (
    "GET /health from 192.0.2.45 status=200\n"
    "POST /login from 192.0.2.88 status=401\n"
    "GET /docs from 198.51.100.12 status=200\n"
    "GET /api from 2001:db8::42 status=200\n"
)


def test_manifest_strict_v2() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-ip-log-anonymizer"
    assert manifest["category"] == "工具与能力"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["zero_trust_verified"] is True


def test_anonymize_logs_truncate_and_zero_leak() -> None:
    res = mod.anonymize_logs(SAMPLE_LOG, mode="truncate", v4_prefix=24, v6_prefix=48)
    assert res["replaced_count"] == 4
    assert "192.0.2.0" in res["anonymized_text"]
    assert "192.0.2.45" not in res["anonymized_text"]
    assert "2001:db8::" in res["anonymized_text"]

    check = mod.verify_zero_leak(SAMPLE_LOG, res["anonymized_text"])
    assert check["passed"] is True and check["leak_count"] == 0


def test_anonymize_logs_hmac_subnet_consistency() -> None:
    res = mod.anonymize_logs(SAMPLE_LOG, mode="hmac_subnet", salt_key="demo-salt-key-1")
    assert "192.0.2.45" not in res["anonymized_text"]
    assert "198.51.100.12" not in res["anonymized_text"]
    lines = res["anonymized_text"].splitlines()
    tok1 = lines[0].split("from ")[1].split(" ")[0]
    tok2 = lines[1].split("from ")[1].split(" ")[0]
    # Same /24 subnet shares subnet tag!
    assert tok1.split("-")[1] == tok2.split("-")[1]
    assert tok1.split("-")[2] != tok2.split("-")[2]


def test_anonymize_logs_redact() -> None:
    res = mod.anonymize_logs(SAMPLE_LOG, mode="redact")
    assert "[REDACTED_IPV4]" in res["anonymized_text"]
    assert "[REDACTED_IPV6]" in res["anonymized_text"]


def test_bucket_by_cidr() -> None:
    res = mod.bucket_by_cidr(SAMPLE_LOG, v4_prefix=24, v6_prefix=48)
    by_cidr = {b["cidr"]: b["count"] for b in res["buckets"]}
    assert by_cidr["192.0.2.0/24"] == 2
    assert by_cidr["198.51.100.0/24"] == 1
    assert by_cidr["2001:db8::/48"] == 1


def test_pseudonymize_ips_deterministic() -> None:
    a = mod.pseudonymize_ips(["192.0.2.10", "203.0.113.5"], salt_key="k1")
    b = mod.pseudonymize_ips(["192.0.2.10", "203.0.113.5"], salt_key="k1")
    assert a["mappings"][0]["token"] == b["mappings"][0]["token"]
    c = mod.pseudonymize_ips(["192.0.2.10"], salt_key="k2")
    assert c["mappings"][0]["token"] != a["mappings"][0]["token"]


def test_extract_ip_inventory() -> None:
    inv = mod.extract_ip_inventory(SAMPLE_LOG)
    assert inv["total_occurrences"] == 4
    assert inv["version_counts"]["ipv4"] == 3
    assert inv["version_counts"]["ipv6"] == 1


def test_error_handling_and_envelope() -> None:
    assert mod.handle_tool("anonymize_logs", {"log_text": SAMPLE_LOG, "mode": "hmac_subnet"})["ok"] is False
    assert mod.handle_tool("bucket_by_cidr", {"log_text": SAMPLE_LOG, "v4_prefix": 40})["ok"] is False
    assert mod.handle_tool("pseudonymize_ips", {"ips": ["not-an-ip"], "salt_key": "k"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    leak_fail = mod.verify_zero_leak(SAMPLE_LOG, SAMPLE_LOG)
    assert leak_fail["passed"] is False and leak_fail["leak_count"] == 4

    ok = mod.handle_tool("extract_ip_inventory", {"log_text": SAMPLE_LOG})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["tool"] == "extract_ip_inventory"


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"log_text": "client 203.0.113.7", "mode": "redact"})
    assert mod.main(["--tool", "anonymize_logs", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert "[REDACTED_IPV4]" in out["result"]["anonymized_text"]
