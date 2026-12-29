"""Tests for qr-shortlink-kit plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import qr_shortlink_kit as mod


def test_manifest_valid() -> None:
    manifest_path = Path(__file__).resolve().parents[1] / "superai-plugin.json"
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert len(data) == 14
    assert data["id"] == mod.PLUGIN_ID == "superai-qr-shortlink-kit"
    assert data["category"] == "工具与能力"
    assert data["execution_mode"] == "cloud_mcp"
    assert data["license"] == "MIT"
    assert data["zero_trust_verified"] is True


def test_encode_qr_svg_and_determinism() -> None:
    r1 = mod.handle_tool("encode_qr_matrix", {"data": "https://superai.fan", "format": "svg", "scale": 4, "margin": 2})
    r2 = mod.handle_tool("encode_qr_matrix", {"data": "https://superai.fan", "format": "svg", "scale": 4, "margin": 2})
    assert r1["ok"] is True
    assert r1["result"]["output"] == r2["result"]["output"]
    svg = r1["result"]["output"]
    assert svg.startswith('<svg xmlns="http://www.w3.org/2000/svg"')
    assert svg.endswith("</svg>")
    assert r1["result"]["size"] == 21


def test_encode_qr_ascii_and_matrix() -> None:
    res_mat = mod.handle_tool("encode_qr_matrix", {"data": "hello" * 8, "format": "matrix"})
    assert res_mat["ok"] is True
    matrix = res_mat["result"]["output"]
    assert len(matrix) == 25
    assert matrix[0][:7] == [1, 1, 1, 1, 1, 1, 1]
    assert matrix[3][3] == 1

    res_ascii = mod.handle_tool("encode_qr_matrix", {"data": "hello", "format": "ascii", "margin": 1})
    assert res_ascii["ok"] is True
    assert "##" in res_ascii["result"]["output"]


def test_generate_short_code_deterministic() -> None:
    r1 = mod.handle_tool("generate_short_code", {"url": "https://example.com/docs", "length": 8})
    r2 = mod.handle_tool("generate_short_code", {"url": "https://example.com/docs", "length": 8})
    r3 = mod.handle_tool("generate_short_code", {"url": "https://example.com/docs", "length": 8, "salt": "v2"})
    assert r1["ok"] is True
    assert r1["result"]["code"] == r2["result"]["code"]
    assert len(r1["result"]["code"]) == 8
    assert r1["result"]["code"] != r3["result"]["code"]
    assert all(ch in mod.BASE62_ALPHABET for ch in r1["result"]["code"])


def test_build_utm_link_preserves_params_and_fragment() -> None:
    res = mod.handle_tool(
        "build_utm_link",
        {
            "url": "https://example.org/guide?lang=zh#top",
            "source": "newsletter",
            "medium": "email",
            "campaign": "spring_2026",
            "term": "plugins",
            "content": "cta_1",
        },
    )
    assert res["ok"] is True
    final_url = res["result"]["url"]
    assert "lang=zh" in final_url
    assert "utm_source=newsletter" in final_url
    assert "utm_campaign=spring_2026" in final_url
    assert final_url.endswith("#top")


def test_error_handling_disallows_bad_schemes() -> None:
    assert mod.handle_tool("generate_short_code", {"url": "javascript:alert(1)"})["ok"] is False
    assert mod.handle_tool("build_utm_link", {"url": "ftp://example.com", "source": "a", "medium": "b", "campaign": "c"})["ok"] is False
    assert mod.handle_tool("generate_short_code", {"url": "https://example.com", "length": 2})["ok"] is False
    assert mod.handle_tool("encode_qr_matrix", {"data": ""})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_main(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == mod.PLUGIN_ID
    assert len(listed["tools"]) == 3

    code = mod.main([
        "--tool", "generate_short_code",
        "--args", json.dumps({"url": "https://superai.fan/plugins/qr-shortlink-kit", "length": 6}),
    ])
    assert code == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert len(out["result"]["code"]) == 6
