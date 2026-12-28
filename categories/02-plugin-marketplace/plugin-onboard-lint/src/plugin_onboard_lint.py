"""Pure-stdlib new-plugin submission pre-flight checklist and reviewer-note generator."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-plugin-onboard-lint"

_SLUG_RE = re.compile(r"^[a-z][a-z0-9]*(?:-[a-z0-9]+)*$")
_RESERVED_SLUGS: frozenset[str] = frozenset({"test", "demo", "plugin", "admin", "root", "default", "sample", "core"})
_CJK_RE = re.compile(r"[\u4e00-\u9fff]")

_CATEGORY_KEYWORDS: dict[str, frozenset[str]] = {
    "安全与权限": frozenset({"security", "rbac", "iam", "firewall", "sbom", "jwt", "cvss", "vuln", "audit", "安全", "权限"}),
    "插件市场与管理": frozenset({"registry", "catalog", "manifest", "semver", "marketplace", "bundle", "onboarding", "注册表", "市场", "清单"}),
    "工具与能力": frozenset({"json", "csv", "sql", "diff", "codec", "math", "matrix", "stats", "parser", "工具", "转换"}),
    "工作流与自动化": frozenset({"workflow", "dag", "retry", "cron", "queue", "saga", "pipeline", "canary", "工作流", "调度"}),
    "会话与消息": frozenset({"thread", "meeting", "dialog", "summary", "sentiment", "feedback", "standup", "会话", "摘要"}),
    "记忆": frozenset({"memory", "rag", "bm25", "graph", "kg", "vector", "recall", "flashcard", "记忆", "图谱"}),
    "视觉与多模态": frozenset({"svg", "chart", "diagram", "layout", "color", "heatmap", "treemap", "图表", "视觉"}),
    "开发与运行时": frozenset({"ast", "pytest", "lint", "docstring", "fixture", "async", "refactor", "代码", "测试"}),
    "浏览器与网页": frozenset({"html", "css", "http", "seo", "aria", "etag", "cookie", "rss", "网页", "样式"}),
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "check_slug_conventions",
        "description": "Validate slug kebab-case format, length bounds, reserved words, and uniqueness.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "slug": {"type": "string"},
                "existing_slugs": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["slug"],
        },
    },
    {
        "name": "check_category_fit",
        "description": "Evaluate whether a plugin's declared category matches its tags and summary.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "category": {"type": "string"},
                "intent_tags": {"type": "array", "items": {"type": "string"}},
                "summary": {"type": "string"},
            },
            "required": ["category", "intent_tags"],
        },
    },
    {
        "name": "run_preflight_checklist",
        "description": "Evaluate complete submission readiness gates for a new plugin.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "submission": {"type": "object"},
                "existing_slugs": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["submission"],
        },
    },
    {
        "name": "generate_reviewer_note",
        "description": "Generate a Markdown reviewer handoff note for a plugin submission.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "submission": {"type": "object"},
                "existing_slugs": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["submission"],
        },
    },
    {
        "name": "batch_preflight_screen",
        "description": "Screen multiple submissions into fast_track, manual_review, or return_to_author.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "submissions": {"type": "array", "items": {"type": "object"}},
                "existing_slugs": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["submissions"],
        },
    },
]


def check_slug_conventions(
    slug: str,
    existing_slugs: list[str] | None = None,
) -> dict[str, Any]:
    """Validate slug formatting, length, reserved words, and uniqueness."""
    if not isinstance(slug, str):
        raise ValueError("slug must be a string")
    s = slug.strip()
    issues: list[str] = []
    if not s:
        issues.append("slug cannot be empty")
    else:
        if not _SLUG_RE.match(s):
            issues.append("slug must use lowercase kebab-case (a-z, 0-9, hyphens)")
        if not (5 <= len(s) <= 32):
            issues.append(f"slug length {len(s)} outside recommended [5, 32]")
        if s.startswith("superai-"):
            issues.append("slug must not include the 'superai-' prefix")
        if s in _RESERVED_SLUGS:
            issues.append(f"slug '{s}' is reserved")
        existing = {str(x).strip().lower() for x in (existing_slugs or [])}
        if s.lower() in existing:
            issues.append(f"slug '{s}' collides with an existing catalog plugin")
    return {"slug": s, "valid": len(issues) == 0, "issues": issues}


def check_category_fit(
    category: str,
    intent_tags: list[str],
    summary: str = "",
) -> dict[str, Any]:
    """Score declared category alignment against intent_tags and summary text."""
    if not isinstance(intent_tags, list):
        raise ValueError("intent_tags must be a list of strings")
    declared = str(category).strip()
    bag = {str(t).strip().lower() for t in intent_tags if str(t).strip()}
    for tok in re.findall(r"[a-z0-9]+|[\u4e00-\u9fff]{2}", str(summary).lower()):
        bag.add(tok)

    scores: dict[str, int] = {}
    for cat, kws in _CATEGORY_KEYWORDS.items():
        hits = sum(1 for kw in kws if kw in bag)
        if hits > 0:
            scores[cat] = hits

    declared_score = scores.get(declared, 0)
    best_cat = max(scores.items(), key=lambda kv: (kv[1], kv[0]))[0] if scores else declared
    best_score = scores.get(best_cat, 0)
    good_fit = declared_score > 0 and declared_score >= best_score - 1
    return {
        "declared_category": declared,
        "declared_score": declared_score,
        "best_match_category": best_cat,
        "good_fit": good_fit,
        "scores": dict(sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))),
    }


def run_preflight_checklist(
    submission: dict[str, Any],
    existing_slugs: list[str] | None = None,
) -> dict[str, Any]:
    """Run all new-plugin submission pre-flight gates."""
    if not isinstance(submission, dict):
        raise ValueError("submission must be an object")
    slug = str(submission.get("slug", "")).strip()
    slug_res = check_slug_conventions(slug, existing_slugs=existing_slugs)
    cat_res = check_category_fit(
        str(submission.get("category", "")),
        submission.get("intent_tags") or [],
        summary=str(submission.get("summary_en", "")),
    )
    tags = [str(t).strip() for t in (submission.get("intent_tags") or []) if str(t).strip()]
    has_bilingual_tags = any(_CJK_RE.search(t) for t in tags) and any(not _CJK_RE.search(t) for t in tags)
    mode = str(submission.get("execution_mode", "local_bridge"))
    skill_ok = True if mode != "skill_md" else bool(submission.get("has_skill_md", False))

    checks = {
        "slug_valid": slug_res["valid"],
        "manifest_valid": bool(submission.get("manifest_valid", False)),
        "mit_license": bool(submission.get("mit_license", False)),
        "readme_bilingual": bool(submission.get("readme_bilingual", False)),
        "tags_unique_6_to_10": 6 <= len(tags) <= 10 and len({t.lower() for t in tags}) == len(tags),
        "tags_bilingual": has_bilingual_tags,
        "skill_md_if_required": skill_ok,
        "tests_ge_8": int(submission.get("test_count", 0)) >= 8,
        "loc_ge_220": int(submission.get("effective_loc", 0)) >= 220,
        "zero_red": int(submission.get("red_findings", 0)) == 0,
        "zero_network": bool(submission.get("zero_network", False)),
    }

    blockers = sorted(k for k, ok in checks.items() if not ok)
    warnings: list[str] = []
    if not cat_res["good_fit"]:
        warnings.append(f"Category '{cat_res['declared_category']}' may fit better under '{cat_res['best_match_category']}'")
    warnings.extend(slug_res["issues"] if not slug_res["valid"] else [])

    if blockers:
        disposition = "return_to_author"
    elif warnings:
        disposition = "manual_review"
    else:
        disposition = "fast_track"

    return {
        "slug": slug,
        "disposition": disposition,
        "passed_count": sum(1 for v in checks.values() if v),
        "total_checks": len(checks),
        "checks": checks,
        "blockers": blockers,
        "warnings": warnings,
        "category_fit": cat_res,
    }


def generate_reviewer_note(
    submission: dict[str, Any],
    existing_slugs: list[str] | None = None,
) -> dict[str, Any]:
    """Generate a structured Markdown reviewer handoff note."""
    pf = run_preflight_checklist(submission, existing_slugs=existing_slugs)
    lines = [
        f"## Reviewer Pre-Flight Note: `{pf['slug']}`",
        f"- Disposition: **`{pf['disposition']}`** ({pf['passed_count']}/{pf['total_checks']} checks passed)",
        f"- Category Fit: `{pf['category_fit']['declared_category']}` (best match: `{pf['category_fit']['best_match_category']}`)",
    ]
    if pf["blockers"]:
        lines.append("- Blockers: " + ", ".join(f"`{b}`" for b in pf["blockers"]))
    if pf["warnings"]:
        lines.append("- Warnings: " + "; ".join(pf["warnings"]))
    if not pf["blockers"] and not pf["warnings"]:
        lines.append("- Notes: Ready for fast-track merge approval.")
    return {"slug": pf["slug"], "disposition": pf["disposition"], "markdown": "\n".join(lines)}


def batch_preflight_screen(
    submissions: list[dict[str, Any]],
    existing_slugs: list[str] | None = None,
) -> dict[str, Any]:
    """Batch-screen multiple incoming submissions."""
    if not isinstance(submissions, list):
        raise ValueError("submissions must be a list of submission dicts")
    seen_slugs = set(str(s).strip().lower() for s in (existing_slugs or []))
    summary = {"fast_track": 0, "manual_review": 0, "return_to_author": 0}
    results: list[dict[str, Any]] = []

    for sub in submissions:
        res = run_preflight_checklist(sub, existing_slugs=sorted(seen_slugs))
        summary[res["disposition"]] += 1
        results.append(res)
        if res["slug"]:
            seen_slugs.add(res["slug"].lower())

    return {"total": len(results), "summary": summary, "results": results}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "check_slug_conventions":
            res = check_slug_conventions(str(args["slug"]), existing_slugs=args.get("existing_slugs"))
        elif tool_name == "check_category_fit":
            res = check_category_fit(
                str(args["category"]),
                args["intent_tags"],
                summary=str(args.get("summary", "")),
            )
        elif tool_name == "run_preflight_checklist":
            res = run_preflight_checklist(args["submission"], existing_slugs=args.get("existing_slugs"))
        elif tool_name == "generate_reviewer_note":
            res = generate_reviewer_note(args["submission"], existing_slugs=args.get("existing_slugs"))
        elif tool_name == "batch_preflight_screen":
            res = batch_preflight_screen(args["submissions"], existing_slugs=args.get("existing_slugs"))
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="New-plugin onboarding pre-flight linter")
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
