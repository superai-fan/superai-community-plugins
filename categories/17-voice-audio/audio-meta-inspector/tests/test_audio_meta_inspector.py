"""Tests for audio-meta-inspector plugin."""

from __future__ import annotations

import base64
import json
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import audio_meta_inspector as mod


def _make_wav_bytes(sample_rate: int = 44100, channels: int = 2, bits: int = 16, seconds: float = 1.0) -> bytes:
    byte_rate = sample_rate * channels * (bits // 8)
    block_align = channels * (bits // 8)
    data_size = int(byte_rate * seconds)
    fmt = struct.pack("<4sIHHIIHH", b"fmt ", 16, 1, channels, sample_rate, byte_rate, block_align, bits)
    data = struct.pack("<4sI", b"data", data_size) + b"\x00" * data_size
    riff_size = 4 + len(fmt) + len(data)
    return struct.pack("<4sI4s", b"RIFF", riff_size, b"WAVE") + fmt + data


def _make_flac_bytes(sample_rate: int = 48000, channels: int = 2, bits: int = 24, total_samples: int = 96000) -> bytes:
    packed = (sample_rate << 44) | ((channels - 1) << 41) | ((bits - 1) << 36) | total_samples
    streaminfo = struct.pack(">HH", 4096, 4096) + (0).to_bytes(6, "big") + packed.to_bytes(8, "big") + (b"\x00" * 16)
    block_hdr = bytes([0x80]) + len(streaminfo).to_bytes(3, "big")
    return b"fLaC" + block_hdr + streaminfo


def _make_mp3_with_id3(title: str = "Demo Track") -> bytes:
    t_payload = b"\x03" + title.encode("utf-8")
    frame = b"TIT2" + struct.pack(">I", len(t_payload)) + b"\x00\x00" + t_payload
    sz = len(frame)
    ss = bytes([(sz >> 21) & 0x7F, (sz >> 14) & 0x7F, (sz >> 7) & 0x7F, sz & 0x7F])
    id3 = b"ID3\x03\x00\x00" + ss + frame
    # MPEG1 Layer III, 128 kbps (idx 9), 44100 Hz (idx 0), Stereo (0)
    mpeg_hdr = struct.pack(">I", 0xFFFB9000)
    return id3 + mpeg_hdr + b"\x00" * 2048


def _make_ogg_opus_bytes(channels: int = 2) -> bytes:
    opus_head = b"OpusHead" + struct.pack("<BBHIhB", 1, channels, 312, 48000, 0, 0)
    seg_table = bytes([len(opus_head)])
    page = b"OggS\x00\x02" + b"\x00" * 8 + struct.pack("<III", 1234, 0, 0) + bytes([len(seg_table)]) + seg_table + opus_head
    return page


def test_manifest_valid() -> None:
    data = json.loads((Path(__file__).resolve().parents[1] / "superai-plugin.json").read_text(encoding="utf-8"))
    assert data["id"] == "superai-audio-meta-inspector"
    assert data["category"] == "语音与音频"
    assert data["execution_mode"] == "local_bridge"


def test_inspect_wav_bytes_and_qc() -> None:
    raw = _make_wav_bytes(sample_rate=44100, channels=2, bits=16, seconds=2.0)
    b64 = base64.b64encode(raw).decode("ascii")
    res = mod.handle_tool("inspect_audio_bytes", {"data_base64": b64, "filename": "test.wav"})
    assert res["ok"] is True
    m = res["result"]
    assert m["format"] == "wav"
    assert m["sample_rate"] == 44100
    assert m["channels"] == 2
    assert m["duration_s"] == 2.0
    assert m["qc_ok"] is True

    low_raw = _make_wav_bytes(sample_rate=8000, channels=1, bits=16, seconds=0.5)
    low = mod.inspect_audio_bytes(base64.b64encode(low_raw).decode("ascii"))
    assert any("Low sample rate" in w for w in low["qc_warnings"])


def test_inspect_flac_streaminfo() -> None:
    raw = _make_flac_bytes(48000, 2, 24, 96000)
    m = mod.inspect_audio_bytes(base64.b64encode(raw).decode("ascii"))
    assert m["format"] == "flac"
    assert m["valid"] is True
    assert m["sample_rate"] == 48000
    assert m["bit_depth"] == 24
    assert m["duration_s"] == 2.0


def test_inspect_mp3_id3_and_frame() -> None:
    raw = _make_mp3_with_id3("Hello Podcast")
    m = mod.inspect_audio_bytes(base64.b64encode(raw).decode("ascii"), total_size_bytes=160_000)
    assert m["format"] == "mp3"
    assert m["valid"] is True
    assert m["sample_rate"] == 44100
    assert m["bitrate_kbps"] == 128.0
    assert m["tags"]["TIT2"] == "Hello Podcast"
    assert m["duration_s"] is not None and m["duration_s"] > 9.0


def test_inspect_ogg_opus_header() -> None:
    raw = _make_ogg_opus_bytes(channels=2)
    m = mod.inspect_audio_bytes(base64.b64encode(raw).decode("ascii"))
    assert m["format"] == "ogg"
    assert m["codec"] == "Opus"
    assert m["sample_rate"] == 48000
    assert m["channels"] == 2


def test_file_and_batch_inspect(tmp_path: Path) -> None:
    f1 = tmp_path / "a.wav"
    f2 = tmp_path / "b.flac"
    f1.write_bytes(_make_wav_bytes(seconds=1.0))
    f2.write_bytes(_make_flac_bytes(48000, 2, 16, 48000))
    single = mod.handle_tool("inspect_audio_file", {"file_path": str(f1)})
    assert single["ok"] is True
    assert single["result"]["duration_s"] == 1.0

    batch = mod.handle_tool("batch_inspect_audio", {"file_paths": [str(f1), str(f2), str(tmp_path / "missing.mp3")]})
    assert batch["ok"] is True
    assert batch["result"]["file_count"] == 3
    assert batch["result"]["format_counts"]["wav"] == 1
    assert batch["result"]["format_counts"]["flac"] == 1
    assert batch["result"]["format_counts"]["error"] == 1


def test_unknown_and_cli(capsys) -> None:
    unknown = mod.inspect_audio_bytes(base64.b64encode(b"NOTAUDIO12345").decode("ascii"))
    assert unknown["valid"] is False
    assert unknown["format"] == "unknown"
    assert mod.handle_tool("nope", {})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 3
    b64 = base64.b64encode(_make_wav_bytes(seconds=0.5)).decode("ascii")
    assert mod.main(["--tool", "inspect_audio_bytes", "--args", json.dumps({"data_base64": b64})]) == 0
    assert json.loads(capsys.readouterr().out)["result"]["format"] == "wav"
