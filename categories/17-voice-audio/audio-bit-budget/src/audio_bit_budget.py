"""Pure-Python audio bitrate, file-size, max-runtime, and podcast hosting bandwidth budgeter."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-audio-bit-budget"

_DEFAULT_PROFILES: list[dict[str, Any]] = [
    {"name": "opus_voice_mono_32", "codec": "opus", "bitrate_kbps": 32, "channels": 1, "use_case": "Ultra-lean speech"},
    {"name": "opus_voice_stereo_64", "codec": "opus", "bitrate_kbps": 64, "channels": 2, "use_case": "Modern web podcast"},
    {"name": "mp3_voice_mono_64", "codec": "mp3", "bitrate_kbps": 64, "channels": 1, "use_case": "Classic mono talk show"},
    {"name": "mp3_podcast_96", "codec": "mp3", "bitrate_kbps": 96, "channels": 1, "use_case": "Standard mono podcast"},
    {"name": "mp3_stereo_128", "codec": "mp3", "bitrate_kbps": 128, "channels": 2, "use_case": "Standard stereo podcast"},
    {"name": "aac_stereo_192", "codec": "aac", "bitrate_kbps": 192, "channels": 2, "use_case": "High-quality mixed show"},
    {"name": "flac_lossless_48k16", "codec": "flac", "sample_rate": 48000, "bit_depth": 16, "channels": 2, "use_case": "Lossless archive"},
    {"name": "wav_master_48k24", "codec": "wav", "sample_rate": 48000, "bit_depth": 24, "channels": 2, "use_case": "Broadcast master"},
]

_VALID_CODECS = {"wav", "mp3", "aac", "opus", "flac"}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "estimate_audio_size",
        "description": "Estimate exact PCM WAV or compressed MP3/AAC/Opus/FLAC file size in bytes, MB, and MiB.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "duration_sec": {"type": "number"},
                "codec": {"type": "string", "enum": sorted(_VALID_CODECS), "default": "mp3"},
                "bitrate_kbps": {"type": "number", "default": 128.0},
                "sample_rate": {"type": "integer", "default": 48000},
                "bit_depth": {"type": "integer", "default": 16},
                "channels": {"type": "integer", "default": 2},
                "metadata_overhead_kb": {"type": "number", "default": 64.0},
                "flac_ratio": {"type": "number", "default": 0.55},
            },
            "required": ["duration_sec"],
        },
    },
    {
        "name": "compare_codec_profiles",
        "description": "Compare file sizes and compression ratios across built-in or custom codec/bitrate profiles.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "duration_sec": {"type": "number"},
                "profiles": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["duration_sec"],
        },
    },
    {
        "name": "solve_max_duration",
        "description": "Solve the maximum audio duration fitting within a target file-size ceiling in MB.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "max_size_mb": {"type": "number"},
                "codec": {"type": "string", "enum": sorted(_VALID_CODECS), "default": "mp3"},
                "bitrate_kbps": {"type": "number", "default": 128.0},
                "sample_rate": {"type": "integer", "default": 48000},
                "bit_depth": {"type": "integer", "default": 16},
                "channels": {"type": "integer", "default": 2},
                "metadata_overhead_kb": {"type": "number", "default": 64.0},
            },
            "required": ["max_size_mb"],
        },
    },
    {
        "name": "estimate_hosting_budget",
        "description": "Project monthly and annual podcast storage GB, download egress GB, and optional hosting costs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "episodes_per_month": {"type": "number"},
                "avg_duration_min": {"type": "number"},
                "bitrate_kbps": {"type": "number", "default": 128.0},
                "downloads_per_episode": {"type": "number", "default": 1000.0},
                "existing_episodes": {"type": "integer", "default": 0},
                "storage_cost_per_gb_month": {"type": "number", "default": 0.023},
                "egress_cost_per_gb": {"type": "number", "default": 0.05},
            },
            "required": ["episodes_per_month", "avg_duration_min"],
        },
    },
]


def _fmt_hms(seconds: float) -> str:
    s = max(0, int(round(seconds)))
    h, rem = divmod(s, 3600)
    m, sec = divmod(rem, 60)
    return f"{h:02d}:{m:02d}:{sec:02d}"


def estimate_audio_size(
    duration_sec: float,
    codec: str = "mp3",
    bitrate_kbps: float = 128.0,
    sample_rate: int = 48000,
    bit_depth: int = 16,
    channels: int = 2,
    metadata_overhead_kb: float = 64.0,
    flac_ratio: float = 0.55,
) -> dict[str, Any]:
    """Calculate byte, MB (1e6), and MiB (2^20) size estimates for an audio file."""
    dur = float(duration_sec)
    if dur < 0.0:
        raise ValueError("duration_sec must be non-negative.")
    c = codec.strip().lower()
    if c not in _VALID_CODECS:
        raise ValueError(f"Unsupported codec: {codec}")
    sr = int(sample_rate)
    bd = int(bit_depth)
    ch = int(channels)
    if sr <= 0 or bd <= 0 or ch <= 0:
        raise ValueError("sample_rate, bit_depth, and channels must be positive.")

    pcm_payload = int(round(dur * sr * ch * (bd / 8.0)))
    overhead_bytes = max(0, int(round(float(metadata_overhead_kb) * 1000.0)))

    if c == "wav":
        header = 44
        total_bytes = header + pcm_payload
        eff_kbps = (sr * ch * bd) / 1000.0
    elif c == "flac":
        ratio = max(0.2, min(1.0, float(flac_ratio)))
        total_bytes = overhead_bytes + int(round(pcm_payload * ratio))
        eff_kbps = ((sr * ch * bd) / 1000.0) * ratio
    else:
        br = float(bitrate_kbps)
        if br <= 0.0:
            raise ValueError("bitrate_kbps must be positive.")
        payload = int(round(dur * (br * 1000.0 / 8.0)))
        total_bytes = overhead_bytes + payload
        eff_kbps = br

    comp_ratio = round(pcm_payload / float(total_bytes), 2) if total_bytes > 0 and pcm_payload > 0 else 1.0
    return {
        "codec": c,
        "duration_sec": round(dur, 2),
        "duration_hms": _fmt_hms(dur),
        "effective_bitrate_kbps": round(eff_kbps, 2),
        "total_bytes": total_bytes,
        "size_mb": round(total_bytes / 1_000_000.0, 3),
        "size_mib": round(total_bytes / (1024.0 * 1024.0), 3),
        "pcm_reference_bytes": pcm_payload + 44,
        "compression_ratio_vs_pcm": comp_ratio,
    }


def compare_codec_profiles(
    duration_sec: float,
    profiles: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Compare size and compression ratios across multiple codec/bitrate profiles."""
    if float(duration_sec) <= 0.0:
        raise ValueError("duration_sec must be positive.")
    active = profiles if profiles is not None else _DEFAULT_PROFILES
    if not isinstance(active, list) or not active:
        raise ValueError("profiles must be a non-empty list.")
    rows: list[dict[str, Any]] = []
    for p in active:
        est = estimate_audio_size(
            duration_sec=duration_sec,
            codec=str(p.get("codec", "mp3")),
            bitrate_kbps=float(p.get("bitrate_kbps", 128.0)),
            sample_rate=int(p.get("sample_rate", 48000)),
            bit_depth=int(p.get("bit_depth", 16)),
            channels=int(p.get("channels", 2)),
        )
        rows.append(
            {
                "name": str(p.get("name") or f"{est['codec']}_{int(est['effective_bitrate_kbps'])}"),
                "codec": est["codec"],
                "bitrate_kbps": est["effective_bitrate_kbps"],
                "size_mb": est["size_mb"],
                "size_mib": est["size_mib"],
                "compression_ratio_vs_pcm": est["compression_ratio_vs_pcm"],
                "use_case": str(p.get("use_case", "")),
            }
        )
    rows.sort(key=lambda r: r["size_mb"])
    return {
        "duration_sec": float(duration_sec),
        "duration_hms": _fmt_hms(duration_sec),
        "profile_count": len(rows),
        "smallest_profile": rows[0]["name"],
        "largest_profile": rows[-1]["name"],
        "profiles": rows,
    }


def solve_max_duration(
    max_size_mb: float,
    codec: str = "mp3",
    bitrate_kbps: float = 128.0,
    sample_rate: int = 48000,
    bit_depth: int = 16,
    channels: int = 2,
    metadata_overhead_kb: float = 64.0,
) -> dict[str, Any]:
    """Compute maximum duration fitting inside max_size_mb (decimal MB = 1e6 bytes)."""
    cap_bytes = float(max_size_mb) * 1_000_000.0
    if cap_bytes <= 0.0:
        raise ValueError("max_size_mb must be positive.")
    c = codec.strip().lower()
    if c not in _VALID_CODECS:
        raise ValueError(f"Unsupported codec: {codec}")
    overhead = 44.0 if c == "wav" else max(0.0, float(metadata_overhead_kb) * 1000.0)
    avail = max(0.0, cap_bytes - overhead)

    if c == "wav":
        bytes_per_sec = float(sample_rate) * float(channels) * (float(bit_depth) / 8.0)
    elif c == "flac":
        bytes_per_sec = float(sample_rate) * float(channels) * (float(bit_depth) / 8.0) * 0.55
    else:
        br = float(bitrate_kbps)
        if br <= 0.0:
            raise ValueError("bitrate_kbps must be positive.")
        bytes_per_sec = br * 1000.0 / 8.0

    max_sec = avail / bytes_per_sec if bytes_per_sec > 0 else 0.0
    return {
        "codec": c,
        "max_size_mb": float(max_size_mb),
        "bytes_per_sec": round(bytes_per_sec, 2),
        "max_duration_sec": round(max_sec, 2),
        "max_duration_min": round(max_sec / 60.0, 2),
        "max_duration_hms": _fmt_hms(max_sec),
    }


def estimate_hosting_budget(
    episodes_per_month: float,
    avg_duration_min: float,
    bitrate_kbps: float = 128.0,
    downloads_per_episode: float = 1000.0,
    existing_episodes: int = 0,
    storage_cost_per_gb_month: float = 0.023,
    egress_cost_per_gb: float = 0.05,
) -> dict[str, Any]:
    """Project monthly and annual podcast storage GB, egress GB, and hosting costs."""
    eps_mo = float(episodes_per_month)
    dur_min = float(avg_duration_min)
    dls = float(downloads_per_episode)
    if eps_mo < 0.0 or dur_min <= 0.0 or dls < 0.0:
        raise ValueError("episodes_per_month/downloads must be >= 0 and avg_duration_min > 0.")
    ep_size = estimate_audio_size(dur_min * 60.0, codec="mp3", bitrate_kbps=bitrate_kbps)
    ep_gb = ep_size["total_bytes"] / 1_000_000_000.0

    monthly_new_storage_gb = eps_mo * ep_gb
    monthly_egress_gb = eps_mo * dls * ep_gb
    end_year_storage_gb = (max(0, int(existing_episodes)) + eps_mo * 12.0) * ep_gb
    monthly_storage_cost_end_year = end_year_storage_gb * float(storage_cost_per_gb_month)
    monthly_egress_cost = monthly_egress_gb * float(egress_cost_per_gb)

    return {
        "episode_size_mb": ep_size["size_mb"],
        "episodes_per_month": eps_mo,
        "monthly_new_storage_gb": round(monthly_new_storage_gb, 3),
        "end_of_year_archive_gb": round(end_year_storage_gb, 3),
        "monthly_egress_gb": round(monthly_egress_gb, 2),
        "annual_egress_gb": round(monthly_egress_gb * 12.0, 2),
        "est_monthly_egress_cost": round(monthly_egress_cost, 2),
        "est_year_end_monthly_storage_cost": round(monthly_storage_cost_end_year, 2),
        "est_monthly_total_run_rate": round(monthly_egress_cost + monthly_storage_cost_end_year, 2),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object.")
    if name == "estimate_audio_size":
        return estimate_audio_size(**args)
    if name == "compare_codec_profiles":
        return compare_codec_profiles(**args)
    if name == "solve_max_duration":
        return solve_max_duration(**args)
    if name == "estimate_hosting_budget":
        return estimate_hosting_budget(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Audio File-Size, Bitrate & Hosting Budget CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print TOOL_SPEC as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON argument object")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>.")
    try:
        arg_obj = json.loads(parsed.args)
        result = handle_tool_call(parsed.tool, arg_obj)
    except (json.JSONDecodeError, ValueError, TypeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
