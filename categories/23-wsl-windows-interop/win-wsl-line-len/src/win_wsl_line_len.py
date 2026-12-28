"""Long-Path & Deep-Tree Repo Hygiene Audit plugin (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-win-wsl-line-len"

BS = chr(92)
DEFAULT_MAX_PATH = 260
DEFAULT_WARN_MARGIN = 40
DEFAULT_MAX_DEPTH = 8
DEFAULT_MAX_SEGMENT_BYTES = 255
DEFAULT_MAX_SEGMENT_CHARS = 100
SEVERITY_PENALTY = {"error": 20, "warning": 8, "info": 2}
ABBREV_MAP = {
    "application": "app",
    "applications": "apps",
    "components": "cmp",
    "component": "cmp",
    "configuration": "cfg",
    "config": "cfg",
    "documentation": "docs",
    "implementation": "impl",
    "integration": "int",
    "management": "mgmt",
    "navigation": "nav",
    "packages": "pkg",
    "package": "pkg",
    "repository": "repo",
    "services": "svc",
    "service": "svc",
    "utilities": "util",
    "utility": "util",
}


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_repo_path_lengths",
        "description": "Audit repository paths for Windows MAX_PATH breaches, warning headroom, deep nesting, and segment length limits.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "paths": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "List of repo-relative file paths.",
                },
                "checkout_prefix_len": {
                    "type": "integer",
                    "description": "Assumed local checkout root prefix length in chars (default 40).",
                },
                "max_path": {
                    "type": "integer",
                    "description": "Absolute path character cap (default 260).",
                },
                "max_depth": {
                    "type": "integer",
                    "description": "Maximum allowed directory depth before warning (default 8).",
                },
                "warn_margin": {
                    "type": "integer",
                    "description": "Warn when remaining chars before max_path drops below this margin (default 40).",
                },
            },
            "required": ["paths"],
        },
    },
    {
        "name": "compute_checkout_budget",
        "description": "Calculate maximum safe checkout prefix length before the longest repository path hits max_path.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "paths": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "List of repo-relative file paths.",
                },
                "max_path": {
                    "type": "integer",
                    "description": "Target MAX_PATH limit (default 260).",
                },
            },
            "required": ["paths"],
        },
    },
    {
        "name": "rank_longest_paths",
        "description": "Rank top-N longest and deepest repository paths with headroom metrics.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "paths": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "List of repo-relative file paths.",
                },
                "top_n": {
                    "type": "integer",
                    "description": "Maximum items to return (default 10).",
                },
                "checkout_prefix_len": {
                    "type": "integer",
                    "description": "Assumed checkout root prefix length (default 40).",
                },
                "max_path": {
                    "type": "integer",
                    "description": "Target MAX_PATH limit (default 260).",
                },
            },
            "required": ["paths"],
        },
    },
    {
        "name": "suggest_path_shortening",
        "description": "Propose shortened alternatives for paths exceeding max_rel_len or max_depth.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "paths": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "List of repo-relative file paths.",
                },
                "max_rel_len": {
                    "type": "integer",
                    "description": "Threshold relative length to flag (default 100).",
                },
            },
            "required": ["paths"],
        },
    },
]


def _norm_rel(raw: str) -> str:
    clean = re.sub(r"/+", "/", raw.strip().replace(BS, "/"))
    while clean.startswith("./"):
        clean = clean[2:]
    return clean.strip("/")


def _validate_paths(paths: Any) -> list[str]:
    if not isinstance(paths, list) or not all(isinstance(p, str) for p in paths):
        raise ValueError("paths must be a list of strings")
    return [_norm_rel(p) for p in paths if _norm_rel(p)]


def _depth_of(norm: str) -> int:
    parts = [s for s in norm.split("/") if s]
    return max(0, len(parts) - 1)


def audit_repo_path_lengths(
    paths: list[str],
    checkout_prefix_len: int = 40,
    max_path: int = DEFAULT_MAX_PATH,
    max_depth: int = DEFAULT_MAX_DEPTH,
    warn_margin: int = DEFAULT_WARN_MARGIN,
) -> dict[str, Any]:
    """Audit repository paths for MAX_PATH overflow, headroom warnings, and deep nesting."""
    norm_paths = _validate_paths(paths)
    if checkout_prefix_len < 0 or max_path < 1 or max_depth < 1 or warn_margin < 0:
        raise ValueError("limits must be non-negative (max_path/max_depth >= 1)")

    findings: list[dict[str, Any]] = []
    max_rel = 0
    max_seen_depth = 0

    for path in norm_paths:
        rel_len = len(path)
        full_len = checkout_prefix_len + 1 + rel_len if checkout_prefix_len > 0 else rel_len
        depth = _depth_of(path)
        max_rel = max(max_rel, rel_len)
        max_seen_depth = max(max_seen_depth, depth)

        if full_len > max_path:
            findings.append(
                {
                    "code": "MAX_PATH_EXCEEDED",
                    "severity": "error",
                    "path": path,
                    "full_len": full_len,
                    "message": f"Estimated full path length {full_len} exceeds max_path={max_path}.",
                }
            )
        elif full_len >= max_path - warn_margin:
            findings.append(
                {
                    "code": "MAX_PATH_HEADROOM_LOW",
                    "severity": "warning",
                    "path": path,
                    "full_len": full_len,
                    "message": f"Estimated length {full_len} leaves only {max_path - full_len} chars before {max_path}.",
                }
            )

        if depth > max_depth:
            findings.append(
                {
                    "code": "DEEP_TREE_NESTING",
                    "severity": "warning",
                    "path": path,
                    "depth": depth,
                    "message": f"Directory depth {depth} exceeds max_depth={max_depth}.",
                }
            )

        for seg in path.split("/"):
            utf8_bytes = len(seg.encode("utf-8"))
            if utf8_bytes > DEFAULT_MAX_SEGMENT_BYTES:
                findings.append(
                    {
                        "code": "SEGMENT_BYTE_LIMIT",
                        "severity": "error",
                        "path": path,
                        "segment": seg,
                        "message": f"Segment '{seg}' is {utf8_bytes} UTF-8 bytes (> {DEFAULT_MAX_SEGMENT_BYTES}).",
                    }
                )
            elif len(seg) > DEFAULT_MAX_SEGMENT_CHARS:
                findings.append(
                    {
                        "code": "LONG_SEGMENT_NAME",
                        "severity": "info",
                        "path": path,
                        "segment": seg,
                        "message": f"Segment '{seg}' is {len(seg)} chars (> {DEFAULT_MAX_SEGMENT_CHARS}).",
                    }
                )

    counts = {"error": 0, "warning": 0, "info": 0}
    score = 100
    for item in findings:
        sev = item["severity"]
        counts[sev] = counts.get(sev, 0) + 1
        score -= SEVERITY_PENALTY.get(sev, 0)
    score = max(0, score)

    return {
        "path_count": len(norm_paths),
        "max_rel_len": max_rel,
        "max_full_len": (checkout_prefix_len + 1 + max_rel) if (norm_paths and checkout_prefix_len > 0) else max_rel,
        "max_depth": max_seen_depth,
        "score": score,
        "status": "pass" if counts["error"] == 0 else "fail",
        "counts": counts,
        "findings": findings,
    }


def compute_checkout_budget(
    paths: list[str],
    max_path: int = DEFAULT_MAX_PATH,
) -> dict[str, Any]:
    """Compute maximum safe checkout prefix length given repo paths and max_path."""
    norm_paths = _validate_paths(paths)
    if max_path < 1:
        raise ValueError("max_path must be >= 1")
    if not norm_paths:
        return {
            "path_count": 0,
            "longest_path": None,
            "longest_rel_len": 0,
            "max_path": max_path,
            "max_checkout_prefix_len": max_path,
            "status": "pass",
        }
    longest = max(norm_paths, key=len)
    budget = max_path - len(longest) - 1
    return {
        "path_count": len(norm_paths),
        "longest_path": longest,
        "longest_rel_len": len(longest),
        "max_path": max_path,
        "max_checkout_prefix_len": max(0, budget),
        "negative_deficit": abs(budget) if budget < 0 else 0,
        "status": "pass" if budget >= 20 else ("warning" if budget >= 0 else "fail"),
    }


def rank_longest_paths(
    paths: list[str],
    top_n: int = 10,
    checkout_prefix_len: int = 40,
    max_path: int = DEFAULT_MAX_PATH,
) -> dict[str, Any]:
    """Return top-N longest paths with depth and headroom stats."""
    norm_paths = _validate_paths(paths)
    if top_n < 1:
        raise ValueError("top_n must be >= 1")

    ranked = sorted(norm_paths, key=lambda p: (len(p), _depth_of(p), p), reverse=True)[:top_n]
    items = []
    for p in ranked:
        full_len = checkout_prefix_len + 1 + len(p) if checkout_prefix_len > 0 else len(p)
        items.append(
            {
                "path": p,
                "rel_len": len(p),
                "full_len": full_len,
                "depth": _depth_of(p),
                "headroom": max_path - full_len,
            }
        )
    return {"total_paths": len(norm_paths), "top_n": len(items), "items": items}


def suggest_path_shortening(
    paths: list[str],
    max_rel_len: int = 100,
) -> dict[str, Any]:
    """Suggest deterministic shortened paths for entries exceeding max_rel_len."""
    norm_paths = _validate_paths(paths)
    if max_rel_len < 10:
        raise ValueError("max_rel_len must be >= 10")

    suggestions: list[dict[str, Any]] = []
    for p in norm_paths:
        if len(p) <= max_rel_len:
            continue
        segs = p.split("/")
        new_segs: list[str] = []
        for idx, seg in enumerate(segs):
            is_file = idx == len(segs) - 1
            if is_file:
                new_segs.append(seg)
            else:
                low = seg.lower()
                new_segs.append(ABBREV_MAP.get(low, seg))
        shortened = "/".join(new_segs)
        if len(shortened) == len(p) and len(new_segs) > 3:
            shortened = "/".join([new_segs[0], "...", new_segs[-2], new_segs[-1]])
        suggestions.append(
            {
                "original": p,
                "original_len": len(p),
                "suggested": shortened,
                "suggested_len": len(shortened),
                "saved_chars": len(p) - len(shortened),
            }
        )

    return {"suggestion_count": len(suggestions), "suggestions": suggestions}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocation by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "audit_repo_path_lengths":
        return audit_repo_path_lengths(
            paths=args["paths"],
            checkout_prefix_len=int(args.get("checkout_prefix_len", 40)),
            max_path=int(args.get("max_path", DEFAULT_MAX_PATH)),
            max_depth=int(args.get("max_depth", DEFAULT_MAX_DEPTH)),
            warn_margin=int(args.get("warn_margin", DEFAULT_WARN_MARGIN)),
        )
    if name == "compute_checkout_budget":
        return compute_checkout_budget(
            paths=args["paths"],
            max_path=int(args.get("max_path", DEFAULT_MAX_PATH)),
        )
    if name == "rank_longest_paths":
        return rank_longest_paths(
            paths=args["paths"],
            top_n=int(args.get("top_n", 10)),
            checkout_prefix_len=int(args.get("checkout_prefix_len", 40)),
            max_path=int(args.get("max_path", DEFAULT_MAX_PATH)),
        )
    if name == "suggest_path_shortening":
        return suggest_path_shortening(
            paths=args["paths"],
            max_rel_len=int(args.get("max_rel_len", 100)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Long-Path & Deep-Tree Repo Hygiene Audit CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to execute")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if ns.tool:
        parsed = json.loads(ns.args)
        result = handle_tool_call(ns.tool, parsed)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
