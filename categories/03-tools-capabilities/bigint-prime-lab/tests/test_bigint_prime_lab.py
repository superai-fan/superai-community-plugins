"""Tests for superai-bigint-prime-lab."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main

PLUGIN_DIR = Path(__file__).resolve().parent.parent


def test_manifest_contract() -> None:
    manifest = json.loads((PLUGIN_DIR / "superai-plugin.json").read_text(encoding="utf-8"))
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
    assert manifest["id"] == PLUGIN_ID == "superai-bigint-prime-lab"
    assert manifest["category"] == "工具与能力"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["homepage"].endswith("/plugins/bigint-prime-lab")
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 5


def test_check_prime_and_neighbors() -> None:
    r1 = handle_tool("check_prime", {"n": 2147483647, "find_neighbors": True})  # Mersenne prime 2^31-1
    assert r1["ok"] is True
    assert r1["result"]["is_prime"] is True
    assert r1["result"]["deterministic"] is True
    assert r1["result"]["next_prime"] > 2147483647

    carmichael = handle_tool("check_prime", {"n": 561})
    assert carmichael["ok"] is True
    assert carmichael["result"]["is_prime"] is False


def test_factorize_semiprime_and_totient() -> None:
    # 1000003 * 1000033 = 1000036000099
    res = handle_tool("factorize", {"n": 1000003 * 1000033})
    assert res["ok"] is True
    data = res["result"]
    assert data["factors"] == {"1000003": 1, "1000033": 1}
    assert data["divisor_count"] == 4
    assert data["euler_totient"] == 1000002 * 1000032


def test_extended_gcd_and_mod_inverse() -> None:
    res = handle_tool("extended_gcd", {"a": 17, "b": 3120, "mod_inverse": True})
    assert res["ok"] is True
    data = res["result"]
    assert data["gcd"] == 1
    assert data["check_identity"] is True
    assert (17 * data["mod_inverse"]) % 3120 == 1

    multi = handle_tool("extended_gcd", {"values": [12, 18, 30]})
    assert multi["result"]["gcd"] == 6
    assert multi["result"]["lcm"] == 180


def test_solve_crt_coprime_and_general() -> None:
    classic = handle_tool("solve_crt", {"congruences": [[2, 3], [3, 5], [2, 7]]})
    assert classic["ok"] is True
    assert classic["result"]["solvable"] is True
    assert classic["result"]["x"] == 23
    assert classic["result"]["modulus"] == 105
    assert classic["result"]["verified"] is True

    compat = handle_tool("solve_crt", {"congruences": [[2, 6], [5, 9]]})
    assert compat["result"]["solvable"] is True
    assert compat["result"]["x"] == 14
    assert compat["result"]["modulus"] == 18

    bad = handle_tool("solve_crt", {"congruences": [[1, 4], [2, 6]]})
    assert bad["result"]["solvable"] is False


def test_mod_pow_ops_and_order() -> None:
    res = handle_tool("mod_pow_ops", {"base": 3, "exp": -1, "modulus": 11, "compute_order": True})
    assert res["ok"] is True
    assert res["result"]["result"] == 4
    assert res["result"]["euler_totient"] == 10
    assert res["result"]["multiplicative_order"] == 5


def test_factorize_prime_power() -> None:
    res = handle_tool("factorize", {"n": 360})
    assert res["ok"] is True
    assert res["result"]["factors"] == {"2": 3, "3": 2, "5": 1}
    assert res["result"]["divisor_count"] == 24
    assert res["result"]["euler_totient"] == 96


def test_error_handling_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert handle_tool("nope", {})["ok"] is False
    assert handle_tool("factorize", {"n": 1})["ok"] is False
    assert handle_tool("solve_crt", {"congruences": [[1, 0]]})["ok"] is False
    assert handle_tool("mod_pow_ops", {"base": 2, "exp": -1, "modulus": 4})["ok"] is False

    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    rc = main(["--tool", "check_prime", "--args", '{"n":97}'])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["is_prime"] is True
    assert main(["--tool", "check_prime", "--args", "{bad"]) == 1
