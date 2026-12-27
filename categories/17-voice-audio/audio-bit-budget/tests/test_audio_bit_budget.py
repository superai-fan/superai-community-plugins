"""Unit tests for audio-bit-budget."""

from __future__ import annotations

import pytest

from src.audio_bit_budget import (
    PLUGIN_ID,
    TOOL_SPEC,
    compare_codec_profiles,
    estimate_audio_size,
    estimate_hosting_budget,
    handle_tool_call,
    solve_max_duration,
)


def test_estimate_pcm_wav_exact():
    # 1 second of 48kHz 16-bit stereo = 192,000 bytes + 44 header
    res = estimate_audio_size(1.0, codec="wav", sample_rate=48000, bit_depth=16, channels=2)
    assert res["total_bytes"] == 192_044
    assert res["effective_bitrate_kbps"] == 1536.0


def test_estimate_mp3_one_hour_128kbps():
    # 3600s * 16,000 B/s + 64,000 overhead = 57,664,000 bytes
    res = estimate_audio_size(3600.0, codec="mp3", bitrate_kbps=128.0, metadata_overhead_kb=64.0)
    assert res["total_bytes"] == 57_664_000
    assert abs(res["size_mb"] - 57.664) < 0.001
    assert res["compression_ratio_vs_pcm"] > 10.0


def test_estimate_flac_smaller_than_wav():
    wav = estimate_audio_size(60.0, codec="wav", sample_rate=48000, bit_depth=16, channels=2)
    flac = estimate_audio_size(60.0, codec="flac", sample_rate=48000, bit_depth=16, channels=2, flac_ratio=0.55)
    assert flac["total_bytes"] < wav["total_bytes"] * 0.6


def test_compare_codec_profiles_sorted_and_complete():
    cmp_res = compare_codec_profiles(duration_sec=1800.0)
    assert cmp_res["profile_count"] == 8
    sizes = [p["size_mb"] for p in cmp_res["profiles"]]
    assert sizes == sorted(sizes)
    assert cmp_res["smallest_profile"] == "opus_voice_mono_32"
    assert cmp_res["largest_profile"] == "wav_master_48k24"


def test_solve_max_duration_matches_estimate():
    solved = solve_max_duration(max_size_mb=25.0, codec="mp3", bitrate_kbps=128.0, metadata_overhead_kb=64.0)
    check = estimate_audio_size(solved["max_duration_sec"], codec="mp3", bitrate_kbps=128.0, metadata_overhead_kb=64.0)
    assert abs(check["size_mb"] - 25.0) < 0.01
    assert solved["max_duration_min"] > 25.0


def test_estimate_hosting_budget_math():
    res = estimate_hosting_budget(
        episodes_per_month=4,
        avg_duration_min=30,
        bitrate_kbps=128,
        downloads_per_episode=1000,
        existing_episodes=10,
        storage_cost_per_gb_month=0.02,
        egress_cost_per_gb=0.05,
    )
    assert res["episode_size_mb"] > 28.0
    assert res["monthly_egress_gb"] > 100.0
    assert abs(res["annual_egress_gb"] - res["monthly_egress_gb"] * 12.0) < 0.1
    assert res["est_monthly_total_run_rate"] > 5.0


def test_zero_duration_returns_header_only():
    res = estimate_audio_size(0.0, codec="wav")
    assert res["total_bytes"] == 44


def test_handle_tool_call_and_errors():
    assert PLUGIN_ID == "superai-audio-bit-budget"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("solve_max_duration", {"max_size_mb": 10.0, "codec": "opus", "bitrate_kbps": 64.0})
    assert out["max_duration_min"] > 20.0
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("bad_tool", {})
    with pytest.raises(ValueError, match="Unsupported codec"):
        estimate_audio_size(60.0, codec="wma")
    with pytest.raises(ValueError, match="positive"):
        solve_max_duration(max_size_mb=0.0)
