"""Tests for srt-vtt-studio plugin."""

from __future__ import annotations

import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import srt_vtt_studio as mod

SAMPLE_SRT = """1
00:00:01,000 --> 00:00:03,500
Hello world and welcome to the show.

2
00:00:04,000 --> 00:00:06,250
Today we discuss audio engineering tools.
"""

SAMPLE_VTT = """WEBVTT

NOTE intro section

00:00:01.100 --> 00:00:03.600 align:start
你好，欢迎来到本期播客节目。

00:00:04.200 --> 00:00:06.100
今天我们聊聊音频工程工具。
"""


def test_manifest_valid() -> None:
    data = json.loads((Path(__file__).resolve().parents[1] / "superai-plugin.json").read_text(encoding="utf-8"))
    assert data["id"] == "superai-srt-vtt-studio"
    assert data["category"] == "语音与音频"
    assert data["execution_mode"] == "cloud_mcp"


def test_bidirectional_convert_srt_vtt_json_text() -> None:
    to_vtt = mod.handle_tool("convert_subtitles", {"source": SAMPLE_SRT, "output_format": "vtt"})
    assert to_vtt["ok"] is True
    vtt_text = to_vtt["result"]["output"]
    assert vtt_text.startswith("WEBVTT")
    assert "00:00:01.000 --> 00:00:03.500" in vtt_text

    back_json = mod.convert_subtitles(vtt_text, "json")
    assert back_json["cue_count"] == 2
    assert back_json["output"][0]["start_ms"] == 1000

    as_text = mod.convert_subtitles(back_json["output"], "text")
    assert "Hello world" in as_text["output"]
    assert "-->" not in as_text["output"]


def test_vtt_note_stripped_and_settings_preserved() -> None:
    vtt_out = mod.convert_subtitles(SAMPLE_VTT, "vtt", keep_cue_settings=True)
    assert "NOTE" not in vtt_out["output"]
    assert "align:start" in vtt_out["output"]

    srt_out = mod.convert_subtitles(SAMPLE_VTT, "srt")
    assert "align:start" not in srt_out["output"]
    assert "00:00:01,100 --> 00:00:03,600" in srt_out["output"]


def test_retime_shift_stretch_and_clamp() -> None:
    res = mod.handle_tool(
        "retime_subtitles",
        {"source": SAMPLE_SRT, "offset_ms": -1500, "scale": 2.0, "output_format": "json"},
    )
    assert res["ok"] is True
    cues = res["result"]["output"]
    assert cues[0]["start_ms"] == 500  # 1000*2 - 1500
    assert cues[1]["end_ms"] == 11000  # 6250*2 - 1500

    clamped = mod.retime_subtitles(SAMPLE_SRT, offset_ms=-5000, scale=1.0, output_format="json")
    assert clamped["clamped_count"] >= 2
    assert clamped["output"][0]["start_ms"] == 0


def test_wrap_subtitle_lines_latin_and_cjk() -> None:
    long_srt = "1\n00:00:00,000 --> 00:00:04,000\nThis is a very long English subtitle line that should wrap evenly.\n"
    res = mod.wrap_subtitle_lines(long_srt, max_chars_per_line=36, max_lines=2, output_format="json")
    lines = res["output"][0]["text"].split("\n")
    assert len(lines) == 2
    assert res["wrapped_cues"] == 1

    cjk_srt = "1\n00:00:00,000 --> 00:00:04,000\n这是一段非常长的中文字幕内容需要在合适的宽字符位置自动换行显示\n"
    res_cjk = mod.wrap_subtitle_lines(cjk_srt, max_chars_per_line=24, max_lines=4, output_format="json")
    assert res_cjk["output"][0]["text"].count("\n") >= 2


def test_merge_bilingual_subtitles() -> None:
    res = mod.handle_tool(
        "merge_bilingual_subtitles",
        {"primary": SAMPLE_SRT, "secondary": SAMPLE_VTT, "order": "primary_top", "output_format": "json"},
    )
    assert res["ok"] is True
    info = res["result"]
    assert info["matched_count"] == 2
    assert "Hello world" in info["output"][0]["text"].split("\n")[0]
    assert "你好" in info["output"][0]["text"].split("\n")[1]


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("convert_subtitles", {"source": SAMPLE_SRT, "output_format": "ass"})["ok"] is False
    assert mod.handle_tool("retime_subtitles", {"source": SAMPLE_SRT, "scale": 0})["ok"] is False
    assert mod.handle_tool("unknown_tool", {})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listing = json.loads(capsys.readouterr().out)
    assert len(listing["tools"]) == 4

    rc = mod.main(["--tool", "convert_subtitles", "--args", json.dumps({"source": SAMPLE_SRT, "output_format": "vtt"})])
    assert rc == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True
