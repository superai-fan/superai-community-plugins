"""Pure-stdlib plugin bundle size, zlib compression, and footprint auditor."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import zlib
from typing import Any

PLUGIN_ID = "superai-bundle-size-auditor"

_BINARY_EXTS: frozenset[str] = frozenset({
    ".exe", ".dll", ".so", ".dylib", ".bin", ".zip", ".tar", ".gz", ".whl", ".png", ".jpg", ".mp4",
})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_bundle_sizes",
        "description": "Audit raw bytes, zlib-compressed bytes, effective LOC, and budgets for a plugin file map.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "files": {"type": "object", "description": "Mapping of relative file path -> text content."},
                "max_total_bytes": {"type": "integer"},
                "max_file_bytes": {"type": "integer"},
            },
            "required": ["files"],
        },
    },
    {
        "name": "estimate_compression_ratio",
        "description": "Compare zlib compression sizes across levels 1, 6, and 9 for a bundle file map.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "files": {"type": "object"},
            },
            "required": ["files"],
        },
    },
    {
        "name": "detect_duplicate_blobs",
        "description": "Find exact duplicate file contents using SHA-256 and compute reclaimable bytes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "files": {"type": "object"},
            },
            "required": ["files"],
        },
    },
    {
        "name": "check_bundle_hygiene",
        "description": "Flag missing LICENSE/README, oversized files, and binary/archive extensions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "files": {"type": "object"},
                "max_asset_bytes": {"type": "integer"},
            },
            "required": ["files"],
        },
    },
    {
        "name": "recommend_size_optimizations",
        "description": "Emit a ranked bundle optimization checklist with estimated byte savings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "files": {"type": "object"},
                "max_total_bytes": {"type": "integer"},
                "max_file_bytes": {"type": "integer"},
            },
            "required": ["files"],
        },
    },
]


def _classify_path(path: str) -> str:
    norm = path.replace("\\", "/").lower()
    base = norm.rsplit("/", 1)[-1]
    if base == "superai-plugin.json":
        return "manifest"
    if norm.startswith("tests/") or base.startswith("test_"):
        return "tests"
    if base.endswith(".md") or base in ("license", "license.txt", "copying"):
        return "docs"
    if base.endswith(".py"):
        return "code"
    return "assets"


def _effective_loc(text: str) -> int:
    return sum(1 for ln in text.splitlines() if ln.strip() and not ln.strip().startswith("#"))


def _validate_files_map(files: Any) -> dict[str, str]:
    if not isinstance(files, dict):
        raise ValueError("files must be an object mapping relative paths to text contents")
    return {str(k).replace("\\", "/"): str(v) for k, v in files.items()}


def audit_bundle_sizes(
    files: dict[str, str],
    max_total_bytes: int = 200_000,
    max_file_bytes: int = 60_000,
) -> dict[str, Any]:
    """Compute per-file and per-category raw/compressed sizes and budget violations."""
    fmap = _validate_files_map(files)
    entries: list[dict[str, Any]] = []
    by_category: dict[str, dict[str, int]] = {}
    violations: list[dict[str, Any]] = []
    total_raw = 0
    total_comp = 0
    total_code_loc = 0

    for path, content in sorted(fmap.items()):
        data = content.encode("utf-8")
        raw_sz = len(data)
        comp_sz = len(zlib.compress(data, level=6))
        cat = _classify_path(path)
        loc = _effective_loc(content) if cat in ("code", "tests") else 0
        if cat == "code":
            total_code_loc += loc
        ratio = round(comp_sz / raw_sz, 4) if raw_sz > 0 else 1.0
        total_raw += raw_sz
        total_comp += comp_sz

        bucket = by_category.setdefault(cat, {"files": 0, "raw_bytes": 0, "compressed_bytes": 0, "loc": 0})
        bucket["files"] += 1
        bucket["raw_bytes"] += raw_sz
        bucket["compressed_bytes"] += comp_sz
        bucket["loc"] += loc

        entries.append({
            "path": path,
            "category": cat,
            "raw_bytes": raw_sz,
            "compressed_bytes": comp_sz,
            "compression_ratio": ratio,
            "effective_loc": loc,
        })
        if raw_sz > max_file_bytes:
            violations.append({
                "kind": "file_over_budget",
                "path": path,
                "actual_bytes": raw_sz,
                "limit_bytes": max_file_bytes,
            })

    if total_raw > max_total_bytes:
        violations.append({
            "kind": "total_over_budget",
            "actual_bytes": total_raw,
            "limit_bytes": max_total_bytes,
        })

    entries.sort(key=lambda e: e["raw_bytes"], reverse=True)
    overall_ratio = round(total_comp / total_raw, 4) if total_raw > 0 else 1.0
    return {
        "file_count": len(entries),
        "total_raw_bytes": total_raw,
        "total_compressed_bytes": total_comp,
        "overall_compression_ratio": overall_ratio,
        "savings_pct": round((1.0 - overall_ratio) * 100.0, 2),
        "total_code_loc": total_code_loc,
        "within_budget": len(violations) == 0,
        "violations": violations,
        "categories": dict(sorted(by_category.items())),
        "files": entries,
    }


def estimate_compression_ratio(files: dict[str, str]) -> dict[str, Any]:
    """Compare zlib compression sizes across levels 1, 6, and 9."""
    fmap = _validate_files_map(files)
    raw_total = 0
    totals = {1: 0, 6: 0, 9: 0}
    for content in fmap.values():
        data = content.encode("utf-8")
        raw_total += len(data)
        for lvl in (1, 6, 9):
            totals[lvl] += len(zlib.compress(data, level=lvl))

    levels: dict[str, dict[str, Any]] = {}
    for lvl in (1, 6, 9):
        comp = totals[lvl]
        ratio = round(comp / raw_total, 4) if raw_total > 0 else 1.0
        levels[f"level_{lvl}"] = {
            "compressed_bytes": comp,
            "ratio": ratio,
            "savings_pct": round((1.0 - ratio) * 100.0, 2),
        }
    return {"file_count": len(fmap), "raw_bytes": raw_total, "levels": levels}


def detect_duplicate_blobs(files: dict[str, str]) -> dict[str, Any]:
    """Detect exact duplicate file contents via SHA-256."""
    fmap = _validate_files_map(files)
    by_hash: dict[str, list[str]] = {}
    sizes: dict[str, int] = {}
    for path, content in sorted(fmap.items()):
        data = content.encode("utf-8")
        digest = hashlib.sha256(data).hexdigest()
        by_hash.setdefault(digest, []).append(path)
        sizes[digest] = len(data)

    groups: list[dict[str, Any]] = []
    reclaimable = 0
    for digest, paths in sorted(by_hash.items()):
        if len(paths) > 1:
            saved = sizes[digest] * (len(paths) - 1)
            reclaimable += saved
            groups.append({
                "sha256": digest[:16],
                "paths": paths,
                "each_bytes": sizes[digest],
                "reclaimable_bytes": saved,
            })

    groups.sort(key=lambda g: g["reclaimable_bytes"], reverse=True)
    return {
        "has_duplicates": len(groups) > 0,
        "duplicate_group_count": len(groups),
        "reclaimable_bytes": reclaimable,
        "groups": groups,
    }


def check_bundle_hygiene(files: dict[str, str], max_asset_bytes: int = 32_768) -> dict[str, Any]:
    """Flag missing metadata docs, oversized assets, and binary/archive extensions."""
    fmap = _validate_files_map(files)
    basenames = {p.rsplit("/", 1)[-1].lower() for p in fmap}
    issues: list[dict[str, str]] = []

    if "license" not in basenames and "license.txt" not in basenames:
        issues.append({"kind": "missing_license", "severity": "error", "detail": "Missing LICENSE file"})
    if "readme.md" not in basenames:
        issues.append({"kind": "missing_readme", "severity": "warning", "detail": "Missing README.md file"})
    if "superai-plugin.json" not in basenames:
        issues.append({"kind": "missing_manifest", "severity": "error", "detail": "Missing superai-plugin.json"})

    for path, content in sorted(fmap.items()):
        lower = path.lower()
        for ext in _BINARY_EXTS:
            if lower.endswith(ext):
                issues.append({"kind": "binary_extension", "severity": "error", "detail": f"Disallowed asset extension in {path}"})
                break
        if _classify_path(path) == "assets":
            sz = len(content.encode("utf-8"))
            if sz > max_asset_bytes:
                issues.append({"kind": "bloated_asset", "severity": "warning", "detail": f"{path} is {sz} bytes (> {max_asset_bytes})"})

    error_count = sum(1 for i in issues if i["severity"] == "error")
    return {
        "healthy": error_count == 0,
        "error_count": error_count,
        "warning_count": len(issues) - error_count,
        "issues": issues,
    }


def recommend_size_optimizations(
    files: dict[str, str],
    max_total_bytes: int = 200_000,
    max_file_bytes: int = 60_000,
) -> dict[str, Any]:
    """Generate a prioritized optimization checklist with estimated byte savings."""
    audit = audit_bundle_sizes(files, max_total_bytes=max_total_bytes, max_file_bytes=max_file_bytes)
    dupes = detect_duplicate_blobs(files)
    hygiene = check_bundle_hygiene(files)
    actions: list[dict[str, Any]] = []

    if dupes["reclaimable_bytes"] > 0:
        actions.append({
            "priority": "high",
            "kind": "dedupe_files",
            "estimated_savings_bytes": dupes["reclaimable_bytes"],
            "action": f"Deduplicate {dupes['duplicate_group_count']} identical file group(s).",
        })
    test_bytes = audit["categories"].get("tests", {}).get("raw_bytes", 0)
    if test_bytes > 0:
        actions.append({
            "priority": "low",
            "kind": "exclude_tests_from_runtime_archive",
            "estimated_savings_bytes": test_bytes,
            "action": "Optionally omit tests/ when shipping minimal runtime-only distributions.",
        })
    for v in audit["violations"]:
        if v["kind"] == "file_over_budget":
            actions.append({
                "priority": "high",
                "kind": "split_large_file",
                "estimated_savings_bytes": v["actual_bytes"] - v["limit_bytes"],
                "action": f"Refactor or split {v['path']} ({v['actual_bytes']} > {v['limit_bytes']} bytes).",
            })
    for issue in hygiene["issues"]:
        if issue["severity"] == "error":
            actions.append({
                "priority": "high",
                "kind": issue["kind"],
                "estimated_savings_bytes": 0,
                "action": issue["detail"],
            })

    total_est = sum(a["estimated_savings_bytes"] for a in actions)
    return {
        "total_raw_bytes": audit["total_raw_bytes"],
        "estimated_savings_bytes": total_est,
        "action_count": len(actions),
        "actions": actions,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "audit_bundle_sizes":
            res = audit_bundle_sizes(
                args["files"],
                max_total_bytes=int(args.get("max_total_bytes", 200_000)),
                max_file_bytes=int(args.get("max_file_bytes", 60_000)),
            )
        elif tool_name == "estimate_compression_ratio":
            res = estimate_compression_ratio(args["files"])
        elif tool_name == "detect_duplicate_blobs":
            res = detect_duplicate_blobs(args["files"])
        elif tool_name == "check_bundle_hygiene":
            res = check_bundle_hygiene(args["files"], max_asset_bytes=int(args.get("max_asset_bytes", 32_768)))
        elif tool_name == "recommend_size_optimizations":
            res = recommend_size_optimizations(
                args["files"],
                max_total_bytes=int(args.get("max_total_bytes", 200_000)),
                max_file_bytes=int(args.get("max_file_bytes", 60_000)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline plugin bundle size auditor")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for the tool")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        payload = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(parsed.tool, payload)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
