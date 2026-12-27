"""Podcast Season & Asset Release Manifest QA using pure Python stdlib."""

from __future__ import annotations

import argparse
import datetime
import json
import re
import sys
from collections import Counter
from typing import Any

PLUGIN_ID = "superai-audio-file-manifest"

ALLOWED_AUDIO_EXTS = {".mp3", ".m4a", ".wav", ".flac", ".ogg", ".opus"}
RESERVED_WIN_NAMES = {
    "CON", "PRN", "AUX", "NUL",
    "COM1", "COM2", "COM3", "COM4", "LPT1", "LPT2", "LPT3", "LPT4",
}
CADENCE_DAYS = {"weekly": 7, "biweekly": 14, "monthly": 30}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_season_manifest",
        "description": "Audit a full podcast season manifest for numbering, filenames, audio specs, cover art, and schedule.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "season": {"type": "integer", "default": 1},
                "episodes": {"type": "array", "items": {"type": "object"}},
                "cover_art": {"type": "object"},
                "cadence": {"type": "string", "enum": list(CADENCE_DAYS.keys()), "default": "weekly"},
                "min_duration_sec": {"type": "number", "default": 60.0},
                "max_duration_sec": {"type": "number", "default": 14400.0},
            },
            "required": ["episodes"],
        },
    },
    {
        "name": "lint_audio_filenames",
        "description": "Lint audio asset filenames for cross-OS safety, casing, spaces, extensions, and naming suggestions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "filenames": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["filenames"],
        },
    },
    {
        "name": "audit_publish_schedule",
        "description": "Audit ISO publish dates for duplicates, ordering, and cadence gaps.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "dates": {"type": "array", "items": {"type": "string"}},
                "cadence": {"type": "string", "enum": list(CADENCE_DAYS.keys()), "default": "weekly"},
                "tolerance_days": {"type": "integer", "default": 2},
            },
            "required": ["dates"],
        },
    },
    {
        "name": "validate_cover_art_specs",
        "description": "Validate podcast cover-art metadata against 1400-3000px square RGB platform specs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "cover_art": {"type": "object"},
                "require_https": {"type": "boolean", "default": True},
            },
            "required": ["cover_art"],
        },
    },
]


def _suggest_safe_filename(name: str) -> str:
    stem = name.strip().lower()
    if "." in stem:
        base, ext = stem.rsplit(".", 1)
        ext = "." + ext
    else:
        base, ext = stem, ".mp3"
    base = re.sub(r"[^a-z0-9_\-]+", "_", base)
    base = re.sub(r"_+", "_", base).strip("_-") or "episode"
    return base + ext


def lint_audio_filenames(filenames: list[str]) -> dict[str, Any]:
    """Check audio filenames for cross-OS safety, duplicates, and podcast naming hygiene."""
    if not isinstance(filenames, list) or not filenames:
        raise ValueError("filenames must be a non-empty list.")
    issues: list[dict[str, str]] = []
    suggestions: dict[str, str] = {}
    seen_lower: set[str] = set()

    for raw in filenames:
        name = str(raw).strip()
        if not name:
            issues.append({"file": raw, "severity": "error", "code": "empty_filename", "detail": "Filename is blank."})
            continue
        low = name.lower()
        if low in seen_lower:
            issues.append({"file": name, "severity": "error", "code": "case_collision", "detail": "Duplicate name (case-insensitive)."})
        seen_lower.add(low)

        base = name.rsplit(".", 1)[0] if "." in name else name
        ext = ("." + name.rsplit(".", 1)[1].lower()) if "." in name else ""
        if ext not in ALLOWED_AUDIO_EXTS:
            issues.append({"file": name, "severity": "error", "code": "invalid_extension", "detail": f"ext={ext or '<none>'}"})
        if base.upper() in RESERVED_WIN_NAMES:
            issues.append({"file": name, "severity": "error", "code": "reserved_name", "detail": base})
        if re.search(r'[<>:"/\\|?*]', name):
            issues.append({"file": name, "severity": "error", "code": "illegal_chars", "detail": name})
        if " " in name:
            issues.append({"file": name, "severity": "warning", "code": "contains_spaces", "detail": name})
        if name != name.lower():
            issues.append({"file": name, "severity": "warning", "code": "uppercase_chars", "detail": name})
        if re.search(r"[^\x00-\x7f]", name):
            issues.append({"file": name, "severity": "warning", "code": "non_ascii_chars", "detail": name})

        safe = _suggest_safe_filename(name)
        if safe != name:
            suggestions[name] = safe

    error_count = sum(1 for i in issues if i["severity"] == "error")
    return {
        "file_count": len(filenames),
        "error_count": error_count,
        "warning_count": sum(1 for i in issues if i["severity"] == "warning"),
        "passed": error_count == 0,
        "suggestions": suggestions,
        "issues": issues,
    }


def validate_cover_art_specs(
    cover_art: dict[str, Any],
    require_https: bool = True,
) -> dict[str, Any]:
    """Validate podcast cover art dimensions, format, color mode, file size, and URL."""
    issues: list[dict[str, str]] = []
    width = int(cover_art.get("width", 0))
    height = int(cover_art.get("height", 0))
    fmt = str(cover_art.get("format", "")).strip().lower().lstrip(".")
    color_mode = str(cover_art.get("color_mode", "RGB")).strip().upper()
    size_kb = float(cover_art.get("size_kb", 0.0))
    url = str(cover_art.get("url", "")).strip()

    if width <= 0 or height <= 0:
        issues.append({"severity": "error", "code": "invalid_dimensions", "detail": f"{width}x{height}"})
    else:
        if width != height:
            issues.append({"severity": "error", "code": "not_square", "detail": f"{width}x{height}"})
        if width < 1400 or height < 1400:
            issues.append({"severity": "error", "code": "below_min_resolution", "detail": f"{width}x{height}<1400"})
        elif width > 3000 or height > 3000:
            issues.append({"severity": "warning", "code": "above_max_resolution", "detail": f"{width}x{height}>3000"})

    if fmt not in ("jpg", "jpeg", "png"):
        issues.append({"severity": "error", "code": "unsupported_format", "detail": fmt or "<missing>"})
    if color_mode != "RGB":
        issues.append({"severity": "error", "code": "invalid_color_mode", "detail": f"mode={color_mode}, expected RGB"})
    if size_kb > 2048.0:
        issues.append({"severity": "warning", "code": "cover_too_large", "detail": f"{size_kb:.0f} KB > 2048 KB"})
    elif size_kb <= 0.0:
        issues.append({"severity": "warning", "code": "missing_size_kb", "detail": "Provide size_kb for payload check."})

    if url and require_https and url.lower().startswith("http://"):
        issues.append({"severity": "warning", "code": "insecure_cover_url", "detail": url})

    error_count = sum(1 for i in issues if i["severity"] == "error")
    return {
        "dimensions": f"{width}x{height}",
        "format": fmt,
        "error_count": error_count,
        "warning_count": sum(1 for i in issues if i["severity"] == "warning"),
        "passed": error_count == 0,
        "issues": issues,
    }


def audit_publish_schedule(
    dates: list[str],
    cadence: str = "weekly",
    tolerance_days: int = 2,
) -> dict[str, Any]:
    """Audit ISO publish dates for order, duplicates, and cadence gaps."""
    if cadence not in CADENCE_DAYS:
        raise ValueError(f"Unsupported cadence: {cadence}. Expected one of {list(CADENCE_DAYS.keys())}.")
    if not dates:
        raise ValueError("dates must be a non-empty list.")
    expected_gap = CADENCE_DAYS[cadence]
    issues: list[dict[str, str]] = []
    parsed: list[datetime.date] = []

    for raw in dates:
        try:
            d = datetime.date.fromisoformat(str(raw).strip())
            parsed.append(d)
        except ValueError:
            issues.append({"severity": "error", "code": "invalid_date", "detail": str(raw)})

    seen: set[datetime.date] = set()
    for d in parsed:
        if d in seen:
            issues.append({"severity": "warning", "code": "duplicate_publish_date", "detail": d.isoformat()})
        seen.add(d)

    for idx in range(1, len(parsed)):
        delta = (parsed[idx] - parsed[idx - 1]).days
        if delta < 0:
            issues.append({"severity": "error", "code": "date_out_of_order", "detail": f"{parsed[idx]} < {parsed[idx - 1]}"})
        elif delta > expected_gap + tolerance_days:
            issues.append({"severity": "warning", "code": "schedule_gap", "detail": f"{delta}d between {parsed[idx - 1]} and {parsed[idx]}"})
        elif 0 < delta < max(1, expected_gap - tolerance_days):
            issues.append({"severity": "info", "code": "compressed_release", "detail": f"{delta}d between {parsed[idx - 1]} and {parsed[idx]}"})

    error_count = sum(1 for i in issues if i["severity"] == "error")
    return {
        "date_count": len(parsed),
        "cadence": cadence,
        "error_count": error_count,
        "warning_count": sum(1 for i in issues if i["severity"] == "warning"),
        "passed": error_count == 0,
        "issues": issues,
    }


def audit_season_manifest(
    episodes: list[dict[str, Any]],
    season: int = 1,
    cover_art: dict[str, Any] | None = None,
    cadence: str = "weekly",
    min_duration_sec: float = 60.0,
    max_duration_sec: float = 14400.0,
) -> dict[str, Any]:
    """Run complete QA across episode numbering, filenames, audio specs, cover art, and schedule."""
    if not isinstance(episodes, list) or not episodes:
        raise ValueError("episodes must be a non-empty list.")
    issues: list[dict[str, str]] = []

    numbers: list[int] = []
    filenames: list[str] = []
    dates: list[str] = []
    sample_rates: Counter[int] = Counter()
    bitrates: Counter[int] = Counter()
    channels_seen: Counter[int] = Counter()
    total_dur_sec = 0.0

    for idx, ep in enumerate(episodes, start=1):
        ep_num = ep.get("episode_number", ep.get("number"))
        if ep_num is None:
            issues.append({"severity": "error", "code": "missing_episode_number", "detail": f"index={idx}"})
        else:
            numbers.append(int(ep_num))
        if not str(ep.get("title", "")).strip():
            issues.append({"severity": "error", "code": "missing_episode_title", "detail": f"index={idx}"})
        if ep.get("filename"):
            filenames.append(str(ep["filename"]))
        if ep.get("publish_date"):
            dates.append(str(ep["publish_date"]))

        dur = float(ep.get("duration_sec", 0.0))
        total_dur_sec += max(0.0, dur)
        if dur <= 0.0:
            issues.append({"severity": "error", "code": "missing_duration", "detail": f"index={idx}"})
        elif dur < min_duration_sec:
            issues.append({"severity": "warning", "code": "episode_too_short", "detail": f"ep={ep_num} dur={dur}s"})
        elif dur > max_duration_sec:
            issues.append({"severity": "warning", "code": "episode_too_long", "detail": f"ep={ep_num} dur={dur}s"})

        if ep.get("sample_rate"):
            sample_rates[int(ep["sample_rate"])] += 1
        if ep.get("bitrate_kbps"):
            bitrates[int(ep["bitrate_kbps"])] += 1
        if ep.get("channels"):
            channels_seen[int(ep["channels"])] += 1

    # Numbering continuity
    num_counts = Counter(numbers)
    for num, cnt in num_counts.items():
        if cnt > 1:
            issues.append({"severity": "error", "code": "duplicate_episode_number", "detail": f"ep={num} (x{cnt})"})
    if numbers:
        ordered = sorted(set(numbers))
        for a, b in zip(ordered, ordered[1:]):
            if b - a > 1:
                missing = list(range(a + 1, b))
                issues.append({"severity": "warning", "code": "episode_number_gap", "detail": f"missing={missing}"})

    # Technical spec consistency
    if len(sample_rates) > 1:
        issues.append({"severity": "warning", "code": "mixed_sample_rates", "detail": str(dict(sample_rates))})
    if len(bitrates) > 1:
        issues.append({"severity": "warning", "code": "mixed_bitrates", "detail": str(dict(bitrates))})
    if len(channels_seen) > 1:
        issues.append({"severity": "warning", "code": "mixed_channel_counts", "detail": str(dict(channels_seen))})

    if filenames:
        fn_res = lint_audio_filenames(filenames)
        issues.extend({"severity": i["severity"], "code": f"file_{i['code']}", "detail": i["detail"]} for i in fn_res["issues"])
    if dates:
        sch_res = audit_publish_schedule(dates, cadence=cadence)
        issues.extend({"severity": i["severity"], "code": f"sched_{i['code']}", "detail": i["detail"]} for i in sch_res["issues"])
    if cover_art is not None:
        cov_res = validate_cover_art_specs(cover_art)
        issues.extend({"severity": i["severity"], "code": f"cover_{i['code']}", "detail": i["detail"]} for i in cov_res["issues"])

    error_count = sum(1 for i in issues if i["severity"] == "error")
    warning_count = sum(1 for i in issues if i["severity"] == "warning")
    score = max(0, 100 - error_count * 15 - warning_count * 4)

    return {
        "season": int(season),
        "episode_count": len(episodes),
        "total_duration_sec": round(total_dur_sec, 1),
        "error_count": error_count,
        "warning_count": warning_count,
        "readiness_score": score,
        "passed": error_count == 0,
        "issues": issues,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for audio-file-manifest."""
    args = arguments or {}
    if name == "audit_season_manifest":
        return audit_season_manifest(**args)
    if name == "lint_audio_filenames":
        return lint_audio_filenames(**args)
    if name == "audit_publish_schedule":
        return audit_publish_schedule(**args)
    if name == "validate_cover_art_specs":
        return validate_cover_art_specs(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Podcast Season & Asset Release Manifest QA CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print TOOL_SPEC as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments.")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>.")
    arguments = json.loads(parsed.args)
    result = handle_tool_call(parsed.tool, arguments)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
