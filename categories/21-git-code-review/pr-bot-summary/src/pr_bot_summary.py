"""Unified diff parser and reviewer file-tour risk guide generator (pure stdlib)."""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from typing import Any

PLUGIN_ID = "superai-pr-bot-summary"

LAYER_ORDER = ["schema", "core", "adapters", "config", "tests", "docs", "assets"]

LAYER_LABELS: dict[str, str] = {
    "schema": "1. Schema & Contracts / 数据契约与迁移",
    "core": "2. Core Logic / 核心业务逻辑",
    "adapters": "3. Adapters & Interfaces / 适配层与接口",
    "config": "4. Config & Build / 配置与工程构建",
    "tests": "5. Tests / 测试验证",
    "docs": "6. Documentation / 文档说明",
    "assets": "7. Static & Generated / 静态与生成资源",
}

SENSITIVE_KEYWORDS = ("auth", "token", "crypto", "secret", "perm", "billing", "payment", "migration", "security", "acl")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_unified_diff",
        "description": "Parse unified diff text into per-file addition, deletion, hunk, and status metrics.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "diff_text": {"type": "string"},
            },
            "required": ["diff_text"],
        },
    },
    {
        "name": "build_review_tour",
        "description": "Order changed files from diff_text or files list into a logical reading tour with risk tags.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "diff_text": {"type": "string"},
                "files": {"type": "array", "items": {"type": "object"}},
            },
        },
    },
    {
        "name": "estimate_review_effort",
        "description": "Estimate review minutes and detect missing test updates relative to source changes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "diff_text": {"type": "string"},
                "files": {"type": "array", "items": {"type": "object"}},
            },
        },
    },
    {
        "name": "render_pr_tour_comment",
        "description": "Render a Markdown PR reviewer tour guide comment with effort estimate and risk highlights.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "diff_text": {"type": "string"},
                "files": {"type": "array", "items": {"type": "object"}},
                "pr_title": {"type": "string"},
            },
        },
    },
]


def parse_unified_diff(diff_text: str) -> dict[str, Any]:
    """Parse standard unified diff text into structured per-file statistics."""
    if not isinstance(diff_text, str):
        raise ValueError("'diff_text' must be a string.")
    files: list[dict[str, Any]] = []
    cur: dict[str, Any] | None = None

    for line in diff_text.splitlines():
        if line.startswith("diff --git "):
            if cur is not None:
                files.append(cur)
            parts = line.split()
            path = parts[-1][2:] if len(parts) >= 4 and parts[-1].startswith("b/") else (parts[-1] if parts else "unknown")
            cur = {"path": path, "additions": 0, "deletions": 0, "hunks": 0, "status": "modified"}
        elif cur is None and line.startswith("+++ "):
            target = line[4:].strip()
            path = target[2:] if target.startswith("b/") else target
            cur = {"path": path, "additions": 0, "deletions": 0, "hunks": 0, "status": "modified"}
        elif cur is not None:
            if line.startswith("new file mode "):
                cur["status"] = "added"
            elif line.startswith("deleted file mode "):
                cur["status"] = "deleted"
            elif line.startswith("rename to "):
                cur["status"] = "renamed"
                cur["path"] = line[len("rename to ") :].strip()
            elif line.startswith("+++ "):
                target = line[4:].strip()
                if target != "/dev/null":
                    cur["path"] = target[2:] if target.startswith("b/") else target
            elif line.startswith("@@ "):
                cur["hunks"] += 1
            elif line.startswith("+") and not line.startswith("+++"):
                cur["additions"] += 1
            elif line.startswith("-") and not line.startswith("---"):
                cur["deletions"] += 1

    if cur is not None:
        files.append(cur)

    total_add = sum(f["additions"] for f in files)
    total_del = sum(f["deletions"] for f in files)
    return {
        "file_count": len(files),
        "total_additions": total_add,
        "total_deletions": total_del,
        "total_churn": total_add + total_del,
        "files": files,
    }


def _extract_files(diff_text: str | None = None, files: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    if diff_text and diff_text.strip():
        return parse_unified_diff(diff_text)["files"]
    if files is None:
        return []
    if not isinstance(files, list):
        raise ValueError("'files' must be a list of file-change objects.")
    norm: list[dict[str, Any]] = []
    for raw in files:
        if not isinstance(raw, dict):
            raise ValueError("Each file entry must be a JSON object.")
        path = str(raw.get("path", "")).strip().replace("\\", "/").lstrip("/")
        if not path:
            raise ValueError("Each file entry requires a non-empty 'path'.")
        norm.append(
            {
                "path": path,
                "additions": max(0, int(raw.get("additions", 0))),
                "deletions": max(0, int(raw.get("deletions", 0))),
                "hunks": max(0, int(raw.get("hunks", 0))),
                "status": str(raw.get("status", "modified")).strip().lower() or "modified",
            }
        )
    return norm


def _classify_layer(path: str) -> str:
    low = path.lower()
    base = low.rsplit("/", 1)[-1]
    if base.endswith((".md", ".rst", ".txt")) or low.startswith("docs/"):
        return "docs"
    if low.startswith(("tests/", "test/", "spec/", "__tests__/")) or base.startswith("test_") or base.endswith(("_test.py", ".test.ts", ".spec.ts")):
        return "tests"
    if low.startswith(("migrations/", "schema/", "schemas/", "proto/", "sql/")) or base.endswith((".sql", ".proto", ".graphql", ".avsc")):
        return "schema"
    if base.endswith((".json", ".toml", ".yaml", ".yml", ".ini", ".cfg", ".lock")) or base in {"dockerfile", "makefile"}:
        return "config"
    if base.endswith((".png", ".jpg", ".svg", ".webp", ".ico", ".woff2", ".pdf", ".min.js")):
        return "assets"
    if any(seg in low for seg in ("/api/", "/routes/", "/handlers/", "/cli/", "/adapters/", "/views/", "/ui/", "controller", "client")):
        return "adapters"
    return "core"


def _risk_for_file(entry: dict[str, Any], layer: str) -> tuple[str, list[str]]:
    churn = entry["additions"] + entry["deletions"]
    low = entry["path"].lower()
    tags: list[str] = []
    score = 0

    if layer == "schema":
        score += 35
        tags.append("contract-change")
    elif layer == "core":
        score += 20
    elif layer in {"docs", "assets"}:
        score = max(0, score - 10)

    if any(kw in low for kw in SENSITIVE_KEYWORDS):
        score += 35
        tags.append("sensitive-domain")

    if churn >= 250:
        score += 30
        tags.append("large-change")
    elif churn >= 80:
        score += 15
        tags.append("moderate-change")

    if entry["deletions"] > entry["additions"] * 2 and entry["deletions"] >= 20:
        score += 15
        tags.append("heavy-deletion")

    if entry["status"] == "deleted":
        score += 15
        tags.append("file-deleted")

    if score >= 50:
        level = "high"
    elif score >= 25:
        level = "medium"
    else:
        level = "low"
    return level, tags


def build_review_tour(
    diff_text: str | None = None,
    files: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Arrange changed files into a prioritized architectural reading order."""
    entries = _extract_files(diff_text=diff_text, files=files)
    enriched: list[dict[str, Any]] = []
    layer_rank = {name: idx for idx, name in enumerate(LAYER_ORDER)}
    risk_rank = {"high": 0, "medium": 1, "low": 2}

    for entry in entries:
        layer = _classify_layer(entry["path"])
        risk, tags = _risk_for_file(entry, layer)
        churn = entry["additions"] + entry["deletions"]
        enriched.append(
            {
                **entry,
                "layer": layer,
                "churn": churn,
                "risk": risk,
                "risk_tags": tags,
            }
        )

    enriched.sort(key=lambda item: (layer_rank[item["layer"]], risk_rank[item["risk"]], -item["churn"], item["path"]))
    for step, item in enumerate(enriched, 1):
        item["step"] = step

    layer_counts = Counter(item["layer"] for item in enriched)
    risk_counts = Counter(item["risk"] for item in enriched)
    return {
        "file_count": len(enriched),
        "layer_counts": {layer: layer_counts[layer] for layer in LAYER_ORDER if layer_counts[layer]},
        "risk_counts": {
            "high": risk_counts["high"],
            "medium": risk_counts["medium"],
            "low": risk_counts["low"],
        },
        "tour": enriched,
    }


def estimate_review_effort(
    diff_text: str | None = None,
    files: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Estimate review minutes and check whether source changes include test updates."""
    tour = build_review_tour(diff_text=diff_text, files=files)
    minutes = 0.0
    code_files = 0
    test_files = 0

    for item in tour["tour"]:
        if item["layer"] in {"core", "adapters", "schema"}:
            code_files += 1
            rate = 0.09 if item["risk"] == "high" else 0.06
        elif item["layer"] == "tests":
            test_files += 1
            rate = 0.03
        elif item["layer"] == "config":
            rate = 0.04
        else:
            rate = 0.02
        minutes += max(1.0, item["churn"] * rate)

    est_minutes = round(minutes, 1) if tour["file_count"] else 0.0
    missing_tests = code_files > 0 and test_files == 0
    if est_minutes <= 10:
        size_band = "xs"
    elif est_minutes <= 25:
        size_band = "s"
    elif est_minutes <= 45:
        size_band = "m"
    else:
        size_band = "l"

    return {
        "file_count": tour["file_count"],
        "estimated_minutes": est_minutes,
        "size_band": size_band,
        "code_file_count": code_files,
        "test_file_count": test_files,
        "missing_test_warning": missing_tests,
        "high_risk_count": tour["risk_counts"]["high"],
    }


def render_pr_tour_comment(
    diff_text: str | None = None,
    files: list[dict[str, Any]] | None = None,
    pr_title: str = "Pull Request Review Guide",
) -> dict[str, Any]:
    """Render a Markdown reviewer file-tour comment."""
    tour = build_review_tour(diff_text=diff_text, files=files)
    effort = estimate_review_effort(diff_text=diff_text, files=files)

    lines = [
        f"# {pr_title}",
        "",
        f"- Files changed: **{tour['file_count']}** | Estimated review time: **~{effort['estimated_minutes']} min** (`{effort['size_band'].upper()}`)",
        f"- Risk breakdown: high=**{tour['risk_counts']['high']}**, medium=**{tour['risk_counts']['medium']}**, low=**{tour['risk_counts']['low']}**",
    ]
    if effort["missing_test_warning"]:
        lines.append("- **Warning**: Source code changed without accompanying test updates.")
    lines.append("")

    current_layer = ""
    for item in tour["tour"]:
        if item["layer"] != current_layer:
            current_layer = item["layer"]
            lines.append(f"## {LAYER_LABELS[current_layer]}")
            lines.append("")
        tag_str = f" [{', '.join(item['risk_tags'])}]" if item["risk_tags"] else ""
        lines.append(
            f"{item['step']}. `{item['path']}` (`+{item['additions']}/-{item['deletions']}`, risk=**{item['risk']}**){tag_str}"
        )

    return {
        "pr_title": pr_title,
        "estimated_minutes": effort["estimated_minutes"],
        "missing_test_warning": effort["missing_test_warning"],
        "markdown": "\n".join(lines).rstrip() + "\n",
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations for pr-bot-summary."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "parse_unified_diff":
        return parse_unified_diff(diff_text=args.get("diff_text", ""))
    if name == "build_review_tour":
        return build_review_tour(diff_text=args.get("diff_text"), files=args.get("files"))
    if name == "estimate_review_effort":
        return estimate_review_effort(diff_text=args.get("diff_text"), files=args.get("files"))
    if name == "render_pr_tour_comment":
        return render_pr_tour_comment(
            diff_text=args.get("diff_text"),
            files=args.get("files"),
            pr_title=str(args.get("pr_title", "Pull Request Review Guide")),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog="pr_bot_summary", description="PR reviewer tour guide CLI")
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
