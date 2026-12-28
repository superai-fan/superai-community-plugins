"""Unit tests for SuperAI Voice TTS."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import voice_tts as mod


def test_chunking_and_payload() -> None:
    text = "第一句测试文本。第二句测试文本！Third English sentence here."
    res = mod.chunk_speech_text(text, max_chars=35)
    assert res["ok"] is True and res["chunk_count"] >= 2

    pay = mod.build_tts_payload(text, voice_id="zh-cn-news-male", speed=1.2)
    assert pay["ok"] is True and pay["speed"] == 1.2 and len(pay["requests"]) >= 1
    assert mod.list_voice_presets()["count"] >= 4


def test_offline_wav_synthesis(tmp_path: Path) -> None:
    out_wav = tmp_path / "chime.wav"
    res = mod.synthesize_preview_wav(str(out_wav), duration_sec=0.2, frequency_hz=520.0)
    assert res["ok"] is True and out_wav.is_file() and res["bytes"] > 1000
