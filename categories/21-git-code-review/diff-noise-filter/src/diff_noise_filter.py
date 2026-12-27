"""Generated-File & Lockfile Diff Noise Filter (diff-noise-filter).

Pure Python 3.12 stdlib implementation providing:
- Unified diff section splitter (per file)
- Classification into signal vs noise (lockfile, generated, snapshot, vendor, minified)
- Whitespace-only diff file detector
- True review-effort estimator and signal-only diff extractor
"""

from __future__ import annotations

import argparse
import json
import re
from typing import Any

PLUGIN_ID = "superai-diff-noise-filter"

_LOCKFILE_NAMES = frozenset(
    {
        "package-lock.json",
        "yarn.lock",
        "pnpm-lock.yaml",
        "poetry.lock",
        "uv.lock",
        "pipfile.lock",
        "cargo.lock",
        "go.sum",
        "composer.lock",
        "gemfile.lock",
    }
)

_GENERATED_SUFFIXES = (
    ".pb.go",
    ".pb2.py",
    ".pb2.pyi",
    ".g.dart",
    ".generated.ts",
    ".generated.py",
    ".min.js",
    ".min.css",
    ".map",
)

_SNAPSHOT_SUFFIXES = (".snap", ".snapshot", ".golden")
_DIFF_HEADER_RE = r"^diff --git a/(.+) b/(.+)$"


def _parse_file_sections(diff_text: str) -> list[dict[str, Any]]:
    if not isinstance(diff_text, str) or not diff_text.strip():
        raise ValueError("'diff_text' must be a non-empty unified diff string.")

    lines = diff_text.replace("\r\n", "\n").split("\n")
    sections: list[dict[str, Any]] = []
    cur_path: str | None = None
    cur_lines: list[str] = []

    def flush() -> None:
        nonlocal cur_path, cur_lines
        if cur_path is None:
            return
        added: list[str] = []
        removed: list[str] = []
        for ln in cur_lines:
            if ln.startswith("+") and not ln.startswith("+++"):
                added.append(ln[1:])
            elif ln.startswith("-") and not ln.startswith("---"):
                removed.append(ln[1:])
        sections.append(
            {
                "path": cur_path,
                "raw": "\n".join(cur_lines),
                "added": added,
                "removed": removed,
                "added_count": len(added),
                "removed_count": len(removed),
                "total_changed": len(added) + len(removed),
            }
        )
        cur_path = None
        cur_lines = []

    for line in lines:
        m = re.match(_DIFF_HEADER_RE, line)
        if m:
            flush()
            cur_path = m.group(2).strip().replace("\\", "/")
            cur_lines = [line]
        elif cur_path is not None:
            cur_lines.append(line)

    flush()
    return sections


def _classify_noise(section: dict[str, Any], extra_ignore: list[str]) -> str | None:
    path = section["path"].lower()
    base = path.rsplit("/", 1)[-1]
    parts = path.split("/")

    if base in _LOCKFILE_NAMES:
        return "lockfile"
    if base.endswith(_SNAPSHOT_SUFFIXES) or "__snapshots__" in parts:
        return "snapshot"
    if base.endswith(_GENERATED_SUFFIXES) or "generated" in parts or "dist" in parts or "build" in parts:
        return "generated"
    if "vendor" in parts or "third_party" in parts or "node_modules" in parts:
        return "vendor"
    for pat in extra_ignore:
        if pat.lower() in path:
            return "custom_ignore"
    head_text = "\n".join(section["added"][:5] + section["removed"][:5]).lower()
    if "@generated" in head_text or "code generated" in head_text or "do not edit" in head_text:
        return "generated"
    if _is_whitespace_only(section):
        return "whitespace_only"
    return None


def _is_whitespace_only(section: dict[str, Any]) -> bool:
    added = section["added"]
    removed = section["removed"]
    if not added and not removed:
        return False
    norm_add = [re.sub(r"\s+", "", ln) for ln in added]
    norm_rem = [re.sub(r"\s+", "", ln) for ln in removed]
    return [x for x in norm_add if x] == [x for x in norm_rem if x]


def detect_whitespace_only_files(diff_text: str) -> dict[str, Any]:
    """Identify files in a unified diff whose changes affect whitespace only."""
    sections = _parse_file_sections(diff_text)
    ws_files = [
        {"path": s["path"], "total_changed": s["total_changed"]}
        for s in sections
        if _is_whitespace_only(s)
    ]
    return {
        "file_count": len(sections),
        "whitespace_only_count": len(ws_files),
        "files": ws_files,
    }


def filter_diff_noise(
    diff_text: str,
    extra_ignore_patterns: list[str] | None = None,
) -> dict[str, Any]:
    """Partition unified diff files into human-authored signal vs noise categories."""
    sections = _parse_file_sections(diff_text)
    extras = extra_ignore_patterns or []
    signal: list[dict[str, Any]] = []
    noise: list[dict[str, Any]] = []
    noise_by_category: dict[str, int] = {}

    for sec in sections:
        cat = _classify_noise(sec, extras)
        record = {
            "path": sec["path"],
            "added": sec["added_count"],
            "removed": sec["removed_count"],
            "total_changed": sec["total_changed"],
        }
        if cat is None:
            signal.append(record)
        else:
            record["category"] = cat
            noise.append(record)
            noise_by_category[cat] = noise_by_category.get(cat, 0) + sec["total_changed"]

    sig_lines = sum(s["total_changed"] for s in signal)
    noise_lines = sum(n["total_changed"] for n in noise)
    total_lines = sig_lines + noise_lines
    noise_pct = round((noise_lines / total_lines) * 100.0, 1) if total_lines else 0.0

    return {
        "total_files": len(sections),
        "signal_file_count": len(signal),
        "noise_file_count": len(noise),
        "total_lines_changed": total_lines,
        "signal_lines": sig_lines,
        "noise_lines": noise_lines,
        "noise_reduction_pct": noise_pct,
        "noise_by_category": noise_by_category,
        "signal_files": signal,
        "noise_files": noise,
    }


def estimate_review_effort(
    diff_text: str,
    lines_per_minute: float = 15.0,
    extra_ignore_patterns: list[str] | None = None,
) -> dict[str, Any]:
    """Estimate realistic code review duration after filtering diff noise."""
    if lines_per_minute <= 0:
        raise ValueError("'lines_per_minute' must be positive.")
    filtered = filter_diff_noise(diff_text, extra_ignore_patterns=extra_ignore_patterns)
    raw_minutes = round(filtered["total_lines_changed"] / lines_per_minute, 1)
    true_minutes = round(filtered["signal_lines"] / lines_per_minute, 1)
    snr = round(filtered["signal_lines"] / filtered["total_lines_changed"], 3) if filtered["total_lines_changed"] else 1.0

    return {
        "raw_lines": filtered["total_lines_changed"],
        "signal_lines": filtered["signal_lines"],
        "noise_lines": filtered["noise_lines"],
        "signal_to_noise_ratio": snr,
        "raw_estimated_minutes": raw_minutes,
        "true_estimated_minutes": true_minutes,
        "minutes_saved": round(raw_minutes - true_minutes, 1),
        "noise_by_category": filtered["noise_by_category"],
    }


def extract_signal_diff(
    diff_text: str,
    extra_ignore_patterns: list[str] | None = None,
) -> dict[str, Any]:
    """Return a clean unified diff containing only human-authored signal files."""
    sections = _parse_file_sections(diff_text)
    extras = extra_ignore_patterns or []
    kept_blocks: list[str] = []
    dropped: list[str] = []

    for sec in sections:
        if _classify_noise(sec, extras) is None:
            kept_blocks.append(sec["raw"])
        else:
            dropped.append(sec["path"])

    return {
        "kept_file_count": len(kept_blocks),
        "dropped_file_count": len(dropped),
        "dropped_files": dropped,
        "signal_diff": ("\n".join(kept_blocks) + "\n") if kept_blocks else "",
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "filter_diff_noise",
        "description": "Separate unified diff files into human-authored signal vs noise categories.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "diff_text": {"type": "string"},
                "extra_ignore_patterns": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["diff_text"],
        },
    },
    {
        "name": "detect_whitespace_only_files",
        "description": "Identify files in a unified diff whose changes alter whitespace only.",
        "inputSchema": {
            "type": "object",
            "properties": {"diff_text": {"type": "string"}},
            "required": ["diff_text"],
        },
    },
    {
        "name": "estimate_review_effort",
        "description": "Estimate true review minutes and signal-to-noise ratio after stripping diff noise.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "diff_text": {"type": "string"},
                "lines_per_minute": {"type": "number", "default": 15.0},
                "extra_ignore_patterns": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["diff_text"],
        },
    },
    {
        "name": "extract_signal_diff",
        "description": "Return a unified diff containing only human-authored signal files.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "diff_text": {"type": "string"},
                "extra_ignore_patterns": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["diff_text"],
        },
    },
]


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")

    if name == "filter_diff_noise":
        return filter_diff_noise(
            diff_text=args["diff_text"],
            extra_ignore_patterns=args.get("extra_ignore_patterns"),
        )
    if name == "detect_whitespace_only_files":
        return detect_whitespace_only_files(diff_text=args["diff_text"])
    if name == "estimate_review_effort":
        return estimate_review_effort(
            diff_text=args["diff_text"],
            lines_per_minute=float(args.get("lines_per_minute", 15.0)),
            extra_ignore_patterns=args.get("extra_ignore_patterns"),
        )
    if name == "extract_signal_diff":
        return extract_signal_diff(
            diff_text=args["diff_text"],
            extra_ignore_patterns=args.get("extra_ignore_patterns"),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool / --args."""
    parser = argparse.ArgumentParser(description="Generated-File & Lockfile Diff Noise Filter MCP plugin")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specifications as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON string of tool arguments.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>.")
    parsed_args = json.loads(ns.args)
    result = handle_tool_call(ns.tool, parsed_args)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
