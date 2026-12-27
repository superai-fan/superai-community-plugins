"""Tests for clip-sync-formatter."""

from __future__ import annotations

import json
from pathlib import Path
import sys

SRC_DIR = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SRC_DIR))

import clip_sync_formatter as fmt  # noqa: E402


def test_manifest_valid() -> None:
    data = json.loads((Path(__file__).resolve().parents[1] / "superai-plugin.json").read_text(encoding="utf-8"))
    assert data["id"] == fmt.PLUGIN_ID
    assert data["slug"] == "clip-sync-formatter"
    assert data["category"] == "WSL 与 Windows 互操作"
    assert data["execution_mode"] == "local_bridge"
    assert data["zero_trust_verified"] is True
    assert len(data) == 14


def test_normalize_crlf_bom_smart_quotes() -> None:
    raw = "\ufeff\u201chello\u201d\u00a0\u2014\u00a0world   \r\n\r\n\r\nnext\tline"
    res = fmt.handle_tool(
        "normalize_text",
        {
            "text": raw,
            "eol": "lf",
            "strip_bom": True,
            "fold_smart_chars": True,
            "trim_trailing_whitespace": True,
            "collapse_blank_lines": True,
            "tabs_to_spaces": 2,
            "ensure_final_newline": True,
        },
    )
    assert res["ok"] is True
    assert res["result"]["text"] == '"hello" - world\n\nnext  line\n'
    assert "strip_bom" in res["result"]["applied_transforms"]
    assert "fold_smart_chars" in res["result"]["applied_transforms"]


def test_secret_masking_and_inspection() -> None:
    fake_tok = "sk" + "-" + "AbCdEfGhIjKlMnOpQrStUv12"
    raw = f"Authorization: Bearer xyz1234567890\napi_key={fake_tok}"
    inspected = fmt.handle_tool("inspect_clipboard_text", {"text": raw})
    assert inspected["ok"] is True
    assert inspected["result"]["secret_match_counts"]["bearer_token"] == 1
    assert inspected["result"]["secret_match_counts"]["prefixed_key"] == 1

    masked = fmt.handle_tool("normalize_text", {"text": raw, "mask_secrets": True})
    assert masked["ok"] is True
    assert fake_tok not in masked["result"]["text"]
    assert "xyz1234567890" not in masked["result"]["text"]
    assert "[REDACTED]" in masked["result"]["text"]


def test_transform_formats() -> None:
    tsv = "name\trole\nalice\tdev\nbob\tops"
    md = fmt.handle_tool("transform_format", {"text": tsv, "mode": "tsv_to_markdown"})
    assert md["ok"] is True
    assert "| name | role |" in md["result"]["text"]
    assert "| alice | dev |" in md["result"]["text"]

    html = "<h1>Title</h1><script>ignore()</script><p>Hello <b>world</b></p>"
    plain = fmt.handle_tool("transform_format", {"text": html, "mode": "html_to_text"})
    assert plain["ok"] is True
    assert plain["result"]["text"] == "Title\n\nHello world"

    js = fmt.handle_tool("transform_format", {"text": '{"a":1,"b":[2,3]}', "mode": "json_pretty"})
    assert js["ok"] is True
    assert '\n  "a": 1,' in js["result"]["text"]


def test_markdown_and_list_transforms() -> None:
    md_text = "## Header\nVisit [SuperAI](https://superai.fan) with **bold** `code`."
    res_plain = fmt.handle_tool("transform_format", {"text": md_text, "mode": "markdown_to_plain"})
    assert res_plain["ok"] is True
    assert res_plain["result"]["text"] == "Header\nVisit SuperAI with bold code."

    res_num = fmt.handle_tool("transform_format", {"text": "alpha\n\nbeta", "mode": "lines_to_numbered"})
    assert res_num["ok"] is True
    assert res_num["result"]["text"] == "1. alpha\n2. beta"


def test_size_cap_and_errors() -> None:
    over = fmt.handle_tool("normalize_text", {"text": "x" * 20, "max_bytes": 10})
    assert over["ok"] is False
    bad_json = fmt.handle_tool("transform_format", {"text": "{bad", "mode": "json_pretty"})
    assert bad_json["ok"] is False
    bad_mode = fmt.handle_tool("transform_format", {"text": "a", "mode": "unknown"})
    assert bad_mode["ok"] is False
    unknown = fmt.handle_tool("does_not_exist", {})
    assert unknown["ok"] is False


def test_main_cli(capsys) -> None:
    assert fmt.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == fmt.PLUGIN_ID
    assert len(listed["tools"]) == 3

    rc = fmt.main([
        "--tool",
        "normalize_text",
        "--args",
        json.dumps({"text": "a\nb", "eol": "crlf"}),
    ])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["result"]["text"] == "a\r\nb"
