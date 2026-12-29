"""Repository bloat, large-blob, and Git LFS policy auditor (pure stdlib)."""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from typing import Any

PLUGIN_ID = "superai-repo-size-budget"

DEFAULT_POLICY: dict[str, Any] = {
    "soft_file_bytes": 1 * 1024 * 1024,      # 1 MiB
    "hard_file_bytes": 10 * 1024 * 1024,     # 10 MiB
    "total_budget_bytes": 100 * 1024 * 1024, # 100 MiB
    "lfs_extensions": [
        ".bin", ".pt", ".pth", ".onnx", ".safetensors", ".gguf", ".ckpt",
        ".parquet", ".sqlite", ".db", ".zip", ".tar", ".gz", ".7z",
        ".mp4", ".mov", ".wav", ".flac", ".psd", ".pdf", ".wasm", ".so", ".dll",
    ],
    "artifact_prefixes": [
        "node_modules/", "dist/", "build/", "target/", ".venv/", "venv/", "__pycache__/",
    ],
    "artifact_extensions": [".pyc", ".pyo", ".o", ".obj", ".class", ".tmp", ".log"],
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_repo_size",
        "description": "Audit tracked repository file sizes against soft/hard file budgets, total cap, and artifact rules.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "files": {"type": "array", "items": {"type": "object"}},
                "policy": {"type": "object"},
            },
            "required": ["files"],
        },
    },
    {
        "name": "recommend_lfs_rules",
        "description": "Generate .gitattributes LFS patterns and .gitignore suggestions from oversized or artifact files.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "files": {"type": "array", "items": {"type": "object"}},
                "policy": {"type": "object"},
            },
            "required": ["files"],
        },
    },
    {
        "name": "breakdown_by_extension",
        "description": "Break down repository storage usage by file extension and top-level directory.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "files": {"type": "array", "items": {"type": "object"}},
                "top_n": {"type": "integer"},
            },
            "required": ["files"],
        },
    },
    {
        "name": "render_size_report",
        "description": "Render a Markdown audit report of repo size budget, oversized blobs, and LFS recommendations.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "files": {"type": "array", "items": {"type": "object"}},
                "repo_name": {"type": "string"},
                "policy": {"type": "object"},
            },
            "required": ["files"],
        },
    },
]


def _merge_policy(policy: dict[str, Any] | None) -> dict[str, Any]:
    cfg = {
        "soft_file_bytes": int(DEFAULT_POLICY["soft_file_bytes"]),
        "hard_file_bytes": int(DEFAULT_POLICY["hard_file_bytes"]),
        "total_budget_bytes": int(DEFAULT_POLICY["total_budget_bytes"]),
        "lfs_extensions": [e.lower() for e in DEFAULT_POLICY["lfs_extensions"]],
        "artifact_prefixes": [p.lower() for p in DEFAULT_POLICY["artifact_prefixes"]],
        "artifact_extensions": [e.lower() for e in DEFAULT_POLICY["artifact_extensions"]],
    }
    if not policy:
        return cfg
    for key in ("soft_file_bytes", "hard_file_bytes", "total_budget_bytes"):
        if key in policy:
            val = int(policy[key])
            if val <= 0:
                raise ValueError(f"Policy field '{key}' must be positive.")
            cfg[key] = val
    if cfg["hard_file_bytes"] < cfg["soft_file_bytes"]:
        raise ValueError("Policy 'hard_file_bytes' must be >= 'soft_file_bytes'.")
    for key in ("lfs_extensions", "artifact_prefixes", "artifact_extensions"):
        if key in policy:
            cfg[key] = [str(item).strip().lower() for item in policy[key] if str(item).strip()]
    return cfg


def _format_bytes(num_bytes: int) -> str:
    if num_bytes >= 1024 * 1024:
        return f"{num_bytes / (1024 * 1024):.2f} MiB"
    if num_bytes >= 1024:
        return f"{num_bytes / 1024:.1f} KiB"
    return f"{num_bytes} B"


def _extension_of(path: str) -> str:
    base = path.rsplit("/", 1)[-1]
    if "." not in base or base.startswith(".") and base.count(".") == 1:
        return "<no-ext>"
    return "." + base.rsplit(".", 1)[-1].lower()


def _normalize_file(raw: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise ValueError("Each file entry must be a JSON object.")
    path = str(raw.get("path", "")).strip().replace("\\", "/").lstrip("/")
    if not path:
        raise ValueError("Each file entry requires a non-empty 'path'.")
    if "size_bytes" in raw:
        size = int(raw["size_bytes"])
    elif "size_kb" in raw:
        size = int(float(raw["size_kb"]) * 1024)
    elif "size_mb" in raw:
        size = int(float(raw["size_mb"]) * 1024 * 1024)
    else:
        raise ValueError(f"File '{path}' requires 'size_bytes', 'size_kb', or 'size_mb'.")
    if size < 0:
        raise ValueError(f"File '{path}' size must be non-negative.")
    return {
        "path": path,
        "path_lower": path.lower(),
        "ext": _extension_of(path),
        "top_dir": path.split("/", 1)[0] if "/" in path else "<root>",
        "size_bytes": size,
        "tracked_lfs": bool(raw.get("tracked_lfs", False)),
    }


def _artifact_reason(entry: dict[str, Any], cfg: dict[str, Any]) -> str | None:
    plower = entry["path_lower"]
    for pref in cfg["artifact_prefixes"]:
        if plower.startswith(pref) or f"/{pref}" in f"/{plower}":
            return f"under artifact directory '{pref}'"
    if entry["ext"] in cfg["artifact_extensions"]:
        return f"artifact extension '{entry['ext']}'"
    return None


def audit_repo_size(
    files: list[dict[str, Any]],
    policy: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Check repository total size, large blobs, and tracked build artifacts."""
    if not isinstance(files, list):
        raise ValueError("'files' must be a list of file-size objects.")
    cfg = _merge_policy(policy)
    entries = [_normalize_file(item) for item in files]
    total_bytes = sum(e["size_bytes"] for e in entries)
    non_lfs_bytes = sum(e["size_bytes"] for e in entries if not e["tracked_lfs"])

    violations: list[dict[str, Any]] = []
    for entry in entries:
        art_reason = _artifact_reason(entry, cfg)
        if art_reason:
            violations.append(
                {
                    "path": entry["path"],
                    "size_bytes": entry["size_bytes"],
                    "size_human": _format_bytes(entry["size_bytes"]),
                    "severity": "medium",
                    "rule": "tracked_artifact",
                    "message": f"Tracked build/cache artifact ({art_reason}).",
                }
            )
        if entry["tracked_lfs"]:
            continue
        if entry["size_bytes"] >= cfg["hard_file_bytes"]:
            violations.append(
                {
                    "path": entry["path"],
                    "size_bytes": entry["size_bytes"],
                    "size_human": _format_bytes(entry["size_bytes"]),
                    "severity": "high",
                    "rule": "hard_file_limit",
                    "message": f"Exceeds hard limit {_format_bytes(cfg['hard_file_bytes'])}.",
                }
            )
        elif entry["size_bytes"] >= cfg["soft_file_bytes"]:
            violations.append(
                {
                    "path": entry["path"],
                    "size_bytes": entry["size_bytes"],
                    "size_human": _format_bytes(entry["size_bytes"]),
                    "severity": "medium",
                    "rule": "soft_file_limit",
                    "message": f"Exceeds soft limit {_format_bytes(cfg['soft_file_bytes'])}.",
                }
            )

    total_over_budget = non_lfs_bytes > cfg["total_budget_bytes"]
    if total_over_budget:
        violations.append(
            {
                "path": "<repository>",
                "size_bytes": non_lfs_bytes,
                "size_human": _format_bytes(non_lfs_bytes),
                "severity": "high",
                "rule": "total_budget_exceeded",
                "message": f"Non-LFS total {_format_bytes(non_lfs_bytes)} exceeds budget {_format_bytes(cfg['total_budget_bytes'])}.",
            }
        )

    violations.sort(key=lambda v: ({"high": 0, "medium": 1, "low": 2}[v["severity"]], -v["size_bytes"], v["path"]))
    high_cnt = sum(1 for v in violations if v["severity"] == "high")
    med_cnt = sum(1 for v in violations if v["severity"] == "medium")
    budget_used_pct = round((non_lfs_bytes / cfg["total_budget_bytes"]) * 100.0, 1)

    return {
        "file_count": len(entries),
        "total_bytes": total_bytes,
        "total_human": _format_bytes(total_bytes),
        "non_lfs_bytes": non_lfs_bytes,
        "budget_used_pct": budget_used_pct,
        "total_over_budget": total_over_budget,
        "passed": high_cnt == 0,
        "high_count": high_cnt,
        "medium_count": med_cnt,
        "violations": violations,
    }


def recommend_lfs_rules(
    files: list[dict[str, Any]],
    policy: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Recommend .gitattributes LFS tracking lines and .gitignore patterns."""
    if not isinstance(files, list):
        raise ValueError("'files' must be a list of file-size objects.")
    cfg = _merge_policy(policy)
    entries = [_normalize_file(item) for item in files]

    lfs_exts: set[str] = set()
    lfs_paths: list[str] = []
    ignore_patterns: set[str] = set()

    for entry in entries:
        plower = entry["path_lower"]
        for pref in cfg["artifact_prefixes"]:
            if plower.startswith(pref) or f"/{pref}" in f"/{plower}":
                ignore_patterns.add(pref)
        if entry["ext"] in cfg["artifact_extensions"]:
            ignore_patterns.add(f"*{entry['ext']}")
        if entry["tracked_lfs"]:
            continue
        if entry["size_bytes"] >= cfg["soft_file_bytes"]:
            if entry["ext"] in cfg["lfs_extensions"]:
                lfs_exts.add(entry["ext"])
            else:
                lfs_paths.append(entry["path"])

    gitattributes_lines = [f"*{ext} filter=lfs diff=lfs merge=lfs -text" for ext in sorted(lfs_exts)]
    for path in sorted(lfs_paths):
        gitattributes_lines.append(f"{path} filter=lfs diff=lfs merge=lfs -text")

    return {
        "lfs_rule_count": len(gitattributes_lines),
        "ignore_rule_count": len(ignore_patterns),
        "gitattributes_lines": gitattributes_lines,
        "gitignore_patterns": sorted(ignore_patterns),
    }


def breakdown_by_extension(files: list[dict[str, Any]], top_n: int = 10) -> dict[str, Any]:
    """Aggregate tracked bytes by extension and top-level directory."""
    if not isinstance(files, list):
        raise ValueError("'files' must be a list of file-size objects.")
    limit = max(1, int(top_n))
    entries = [_normalize_file(item) for item in files]
    total = sum(e["size_bytes"] for e in entries)

    by_ext: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    by_dir: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for entry in entries:
        by_ext[entry["ext"]][0] += entry["size_bytes"]
        by_ext[entry["ext"]][1] += 1
        by_dir[entry["top_dir"]][0] += entry["size_bytes"]
        by_dir[entry["top_dir"]][1] += 1

    ext_rows = [
        {
            "extension": ext,
            "file_count": vals[1],
            "size_bytes": vals[0],
            "size_human": _format_bytes(vals[0]),
            "share_pct": round((vals[0] / total) * 100.0, 1) if total else 0.0,
        }
        for ext, vals in by_ext.items()
    ]
    ext_rows.sort(key=lambda r: (-r["size_bytes"], r["extension"]))

    dir_rows = [
        {
            "directory": dname,
            "file_count": vals[1],
            "size_bytes": vals[0],
            "size_human": _format_bytes(vals[0]),
            "share_pct": round((vals[0] / total) * 100.0, 1) if total else 0.0,
        }
        for dname, vals in by_dir.items()
    ]
    dir_rows.sort(key=lambda r: (-r["size_bytes"], r["directory"]))

    return {
        "total_bytes": total,
        "total_human": _format_bytes(total),
        "by_extension": ext_rows[:limit],
        "by_directory": dir_rows[:limit],
    }


def render_size_report(
    files: list[dict[str, Any]],
    repo_name: str = "repository",
    policy: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Render a Markdown bloat and Git LFS policy audit report."""
    audit = audit_repo_size(files, policy=policy)
    recs = recommend_lfs_rules(files, policy=policy)
    bd = breakdown_by_extension(files, top_n=8)

    lines = [
        f"# Repository Size Budget Report: {repo_name}",
        "",
        f"- Files scanned: **{audit['file_count']}**",
        f"- Total size: **{audit['total_human']}** (non-LFS budget used: **{audit['budget_used_pct']}%**)",
        f"- Status: **{'PASS' if audit['passed'] else 'FAIL'}** (high={audit['high_count']}, medium={audit['medium_count']})",
        "",
    ]

    if audit["violations"]:
        lines.append("## Violations / 超限与异常文件")
        lines.append("")
        lines.append("| Severity | Rule | Path | Size | Message |")
        lines.append("| --- | --- | --- | ---: | --- |")
        for viol in audit["violations"][:15]:
            lines.append(
                f"| {viol['severity']} | {viol['rule']} | `{viol['path']}` | {viol['size_human']} | {viol['message']} |"
            )
        lines.append("")

    if recs["gitattributes_lines"]:
        lines.append("## Suggested `.gitattributes` LFS Rules")
        lines.append("")
        lines.append("```text")
        lines.extend(recs["gitattributes_lines"])
        lines.append("```")
        lines.append("")

    if recs["gitignore_patterns"]:
        lines.append("## Suggested `.gitignore` Patterns")
        lines.append("")
        lines.append("```text")
        lines.extend(recs["gitignore_patterns"])
        lines.append("```")
        lines.append("")

    if bd["by_extension"]:
        lines.append("## Top Extensions / 扩展名体积分布")
        lines.append("")
        lines.append("| Extension | Files | Size | Share |")
        lines.append("| --- | ---: | ---: | ---: |")
        for row in bd["by_extension"]:
            lines.append(f"| `{row['extension']}` | {row['file_count']} | {row['size_human']} | {row['share_pct']}% |")

    return {
        "repo_name": repo_name,
        "passed": audit["passed"],
        "budget_used_pct": audit["budget_used_pct"],
        "markdown": "\n".join(lines).rstrip() + "\n",
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations for repo-size-budget."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "audit_repo_size":
        return audit_repo_size(files=args.get("files", []), policy=args.get("policy"))
    if name == "recommend_lfs_rules":
        return recommend_lfs_rules(files=args.get("files", []), policy=args.get("policy"))
    if name == "breakdown_by_extension":
        return breakdown_by_extension(files=args.get("files", []), top_n=int(args.get("top_n", 10)))
    if name == "render_size_report":
        return render_size_report(
            files=args.get("files", []),
            repo_name=str(args.get("repo_name", "repository")),
            policy=args.get("policy"),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog="repo_size_budget", description="Repo bloat and LFS policy auditor CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specifications as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for --tool")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>.")
    try:
        parsed_args = json.loads(ns.args)
        result = handle_tool_call(ns.tool, parsed_args)
    except (ValueError, json.JSONDecodeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
