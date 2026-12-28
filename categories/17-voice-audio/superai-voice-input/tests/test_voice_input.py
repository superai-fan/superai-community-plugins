"""Unit tests for SuperAI Voice Input."""
import math, struct, sys, wave
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import voice_input as mod


def _make_wav(path: Path) -> None:
    sr = 16000
    pcm = bytearray()
    # 0.15s silence + 0.25s 440Hz tone + 0.15s silence
    for i in range(int(sr * 0.15)):
        pcm.extend(struct.pack("<h", 0))
    for i in range(int(sr * 0.25)):
        pcm.extend(struct.pack("<h", int(10000 * math.sin(2 * math.pi * 440 * i / sr))))
    for i in range(int(sr * 0.15)):
        pcm.extend(struct.pack("<h", 0))
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(bytes(pcm))


def test_wav_inspect_and_vad(tmp_path: Path) -> None:
    wav_file = tmp_path / "sample.wav"
    _make_wav(wav_file)
    info = mod.inspect_wav_audio(str(wav_file))
    assert info["ok"] is True
    assert info["asr_ready_16k_mono"] is True
    assert info["duration_sec"] > 0.5

    vad = mod.detect_speech_segments(str(wav_file), frame_ms=25, rms_threshold=500, min_speech_ms=100)
    assert vad["ok"] is True
    assert vad["segment_count"] == 1


def test_asr_request_and_captions() -> None:
    req = mod.build_asr_request("meeting.wav", engine="sensevoice-small", language="zh")
    assert req["ok"] is True and req["offline_fallback"] is True

    srt = mod.format_captions([{"start": 0.5, "end": 2.25, "text": "Hello SuperAI"}], output_format="srt")
    assert srt["ok"] is True and "00:00:00,500 --> 00:00:02,250" in srt["content"]

    vtt = mod.format_captions([{"start": 0.0, "end": 1.0, "text": "Test"}], output_format="vtt")
    assert vtt["ok"] is True and vtt["content"].startswith("WEBVTT")
