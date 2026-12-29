"""Pure-stdlib code-review rubric, PR readiness scorer, and comment template builder."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-pr-review-checklist"

_TEST_PAT_RE = re.compile(r"(?:^|/)(tests?|spec|__tests__)/|_test\.|\.test\.|\.spec\.|^test_", re.IGNORECASE)
_SENSITIVE_PATTERNS: tuple[tuple[str, str], ...] = (
    ("auth", r"(?:^|/)(auth|oauth|oidc|login|rbac|acl|perm)"),
    ("billing", r"(?:^|/)(billing|payment|checkout|invoice|charge)"),
    ("migration", r"(?:^|/)(migration|migrations|schema|alembic)|\.sql$"),
    ("infra", r"(?:^|/)(infra|terraform|k8s|helm|deploy|ci|workflows)"),
    ("security", r"(?:^|/)(crypto|security|policy|guard|token)"),
)
_CHECKBOX_OPEN_RE = re.compile(r"^\s*[-*]\s*\[\s\]", re.MULTILINE)
_CHECKBOX_DONE_RE = re.compile(r"^\s*[-*]\s*\[[xX]\]", re.MULTILINE)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "evaluate_pr_scope",
        "description": "Classify PR size, directory scatter, and split recommendations.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "files": {"type": "array", "items": {"type": "string"}},
                "lines_added": {"type": "integer"},
                "lines_deleted": {"type": "integer"},
            },
            "required": ["files"],
        },
    },
    {
        "name": "audit_pr_body",
        "description": "Inspect PR description Markdown for summary, test plan, breaking, and rollout notes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "body": {"type": "string"},
                "is_breaking": {"type": "boolean"},
            },
            "required": ["body"],
        },
    },
    {
        "name": "assess_pr_risk",
        "description": "Score PR change risk from sensitive paths, test ratio, size, and breaking changes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "files": {"type": "array", "items": {"type": "string"}},
                "lines_added": {"type": "integer"},
                "lines_deleted": {"type": "integer"},
                "is_breaking": {"type": "boolean"},
                "has_feature_flag": {"type": "boolean"},
            },
            "required": ["files"],
        },
    },
    {
        "name": "score_readiness",
        "description": "Compute reviewer readiness score (0-100) and author prep recommendations.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "files": {"type": "array", "items": {"type": "string"}},
                "lines_added": {"type": "integer"},
                "lines_deleted": {"type": "integer"},
                "body": {"type": "string"},
                "is_breaking": {"type": "boolean"},
                "has_feature_flag": {"type": "boolean"},
            },
            "required": ["files", "body"],
        },
    },
    {
        "name": "render_review_comment",
        "description": "Render a structured Markdown code-review comment template.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "files": {"type": "array", "items": {"type": "string"}},
                "lines_added": {"type": "integer"},
                "lines_deleted": {"type": "integer"},
                "body": {"type": "string"},
                "is_breaking": {"type": "boolean"},
                "has_feature_flag": {"type": "boolean"},
                "blocking_notes": {"type": "array", "items": {"type": "string"}},
                "suggestions": {"type": "array", "items": {"type": "string"}},
                "nits": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["title", "files", "body"],
        },
    },
]


def _classify_files(files: list[str]) -> tuple[list[str], list[str], list[str]]:
    src_files: list[str] = []
    test_files: list[str] = []
    top_dirs: set[str] = set()
    for raw in files:
        norm = str(raw).strip().replace("\\", "/")
        if not norm:
            continue
        parts = norm.split("/")
        top_dirs.add(parts[0] if len(parts) > 1 else "(root)")
        if _TEST_PAT_RE.search(norm):
            test_files.append(norm)
        elif not norm.lower().endswith((".md", ".rst", ".txt")):
            src_files.append(norm)
    return src_files, test_files, sorted(top_dirs)


def evaluate_pr_scope(
    files: list[str],
    lines_added: int = 0,
    lines_deleted: int = 0,
) -> dict[str, Any]:
    """Classify PR size, directory scatter, and split recommendations."""
    if not isinstance(files, list) or not files:
        raise ValueError("files must be a non-empty list")
    added = max(0, int(lines_added))
    deleted = max(0, int(lines_deleted))
    total_lines = added + deleted
    src_files, test_files, top_dirs = _classify_files(files)

    if total_lines <= 50:
        size = "xs"
    elif total_lines <= 200:
        size = "s"
    elif total_lines <= 400:
        size = "m"
    elif total_lines <= 800:
        size = "l"
    else:
        size = "xl"

    flags: list[str] = []
    if size in ("l", "xl"):
        flags.append("oversized_diff_consider_splitting")
    if len(files) > 20:
        flags.append("many_files_touched")
    if len(top_dirs) >= 4:
        flags.append("wide_directory_scatter")
    if src_files and not test_files:
        flags.append("source_changed_without_tests")

    return {
        "size": size,
        "file_count": len(files),
        "source_file_count": len(src_files),
        "test_file_count": len(test_files),
        "lines_added": added,
        "lines_deleted": deleted,
        "total_lines": total_lines,
        "top_directories": top_dirs,
        "split_recommended": size == "xl" or len(files) > 25,
        "flags": flags,
    }


def audit_pr_body(body: str, is_breaking: bool = False) -> dict[str, Any]:
    """Inspect PR description Markdown for required sections and checkboxes."""
    if not isinstance(body, str):
        raise ValueError("body must be a string")
    lower = body.lower()
    checks = {
        "summary": any(k in lower for k in ("summary", "what changed", "overview", "摘要")),
        "test_plan": any(k in lower for k in ("test", "verification", "pytest", "测试")),
        "rollout_or_rollback": any(k in lower for k in ("rollout", "rollback", "revert", "feature flag", "回滚", "灰度")),
        "motivation_or_issue": any(k in lower for k in ("why", "motivation", "fixes #", "closes #", "refs #", "背景", "原因")),
    }
    if is_breaking:
        checks["breaking_change_note"] = any(k in lower for k in ("breaking", "migration", "deprecat", "破坏性"))

    missing = [key for key, present in checks.items() if not present]
    open_boxes = len(_CHECKBOX_OPEN_RE.findall(body))
    done_boxes = len(_CHECKBOX_DONE_RE.findall(body))
    score = round(((len(checks) - len(missing)) / len(checks)) * 100) if checks else 0
    if open_boxes > 0:
        score = max(0, score - min(15, open_boxes * 5))
    return {
        "completeness_score": score,
        "checks": checks,
        "missing_sections": missing,
        "open_checkboxes": open_boxes,
        "done_checkboxes": done_boxes,
    }


def assess_pr_risk(
    files: list[str],
    lines_added: int = 0,
    lines_deleted: int = 0,
    is_breaking: bool = False,
    has_feature_flag: bool = False,
) -> dict[str, Any]:
    """Score PR change risk and recommend required reviewer count."""
    scope = evaluate_pr_scope(files, lines_added=lines_added, lines_deleted=lines_deleted)
    sensitive_hits: set[str] = set()
    for raw in files:
        norm = str(raw).strip().replace("\\", "/").lower()
        for category, pattern in _SENSITIVE_PATTERNS:
            if re.search(pattern, norm):
                sensitive_hits.add(category)

    score = 0
    score += {"xs": 5, "s": 10, "m": 20, "l": 30, "xl": 40}[scope["size"]]
    score += min(30, len(sensitive_hits) * 15)
    if is_breaking:
        score += 20
    if scope["source_file_count"] > 0 and scope["test_file_count"] == 0:
        score += 20
    if has_feature_flag:
        score -= 10
    score = max(0, min(100, score))

    if score >= 75:
        level = "critical"
        reviewers = 3
    elif score >= 50:
        level = "high"
        reviewers = 2
    elif score >= 25:
        level = "medium"
        reviewers = 2
    else:
        level = "low"
        reviewers = 1

    test_ratio = round(scope["test_file_count"] / max(1, scope["source_file_count"]), 2)
    return {
        "risk_score": score,
        "risk_level": level,
        "recommended_reviewers": reviewers,
        "sensitive_areas": sorted(sensitive_hits),
        "test_to_source_ratio": test_ratio,
        "scope": scope,
    }


def score_readiness(
    files: list[str],
    body: str,
    lines_added: int = 0,
    lines_deleted: int = 0,
    is_breaking: bool = False,
    has_feature_flag: bool = False,
) -> dict[str, Any]:
    """Compute overall reviewer readiness score and actionable prep steps."""
    risk = assess_pr_risk(files, lines_added=lines_added, lines_deleted=lines_deleted, is_breaking=is_breaking, has_feature_flag=has_feature_flag)
    body_audit = audit_pr_body(body, is_breaking=is_breaking)
    scope = risk["scope"]

    score = round(body_audit["completeness_score"] * 0.55 + (100 - (25 if scope["split_recommended"] else 0)) * 0.25 + (100 if scope["test_file_count"] > 0 or scope["source_file_count"] == 0 else 20) * 0.20)
    score = max(0, min(100, score))
    grade = "A" if score >= 90 else ("B" if score >= 75 else ("C" if score >= 60 else "D"))

    if scope["split_recommended"]:
        verdict = "split_recommended"
    elif score >= 75 and not body_audit["missing_sections"]:
        verdict = "ready_for_review"
    else:
        verdict = "needs_author_prep"

    prep_actions: list[str] = []
    if body_audit["missing_sections"]:
        prep_actions.append(f"Add missing PR sections: {', '.join(body_audit['missing_sections'])}.")
    if scope["source_file_count"] > 0 and scope["test_file_count"] == 0:
        prep_actions.append("Add automated tests covering the changed behavior or explain why skipped.")
    if scope["split_recommended"]:
        prep_actions.append("Split oversized PR into smaller, independently reviewable commits.")
    if body_audit["open_checkboxes"]:
        prep_actions.append(f"Complete {body_audit['open_checkboxes']} unchecked item(s) in PR checklist.")

    return {
        "score": score,
        "grade": grade,
        "verdict": verdict,
        "risk": risk,
        "body_audit": body_audit,
        "prep_actions": prep_actions,
    }


def render_review_comment(
    title: str,
    files: list[str],
    body: str,
    lines_added: int = 0,
    lines_deleted: int = 0,
    is_breaking: bool = False,
    has_feature_flag: bool = False,
    blocking_notes: list[str] | None = None,
    suggestions: list[str] | None = None,
    nits: list[str] | None = None,
) -> dict[str, Any]:
    """Render a constructive Markdown code-review comment template."""
    if not isinstance(title, str) or not title.strip():
        raise ValueError("title must be a non-empty string")
    ready = score_readiness(files, body, lines_added=lines_added, lines_deleted=lines_deleted, is_breaking=is_breaking, has_feature_flag=has_feature_flag)
    risk = ready["risk"]
    blockers = [str(n).strip() for n in (blocking_notes or []) if str(n).strip()]
    sugs = [str(n).strip() for n in (suggestions or []) if str(n).strip()]
    nit_list = [str(n).strip() for n in (nits or []) if str(n).strip()]

    decision = "request_changes" if blockers else ("comment" if ready["verdict"] != "ready_for_review" else "approve")
    lines: list[str] = [
        f"## Code Review: {title.strip()}",
        "",
        "| Field | Value |",
        "| --- | --- |",
        f"| Scope Size | `{risk['scope']['size'].upper()}` ({risk['scope']['total_lines']} lines / {risk['scope']['file_count']} files) |",
        f"| Risk Level | **`{risk['risk_level']}`** ({risk['risk_score']}/100, {risk['recommended_reviewers']} reviewer(s)) |",
        f"| Readiness | {ready['score']}/100 (Grade {ready['grade']}, `{ready['verdict']}`) |",
        f"| Suggested Action | **`{decision}`** |",
        "",
        "### [blocking]",
    ]
    lines.extend(f"- {item}" for item in blockers) if blockers else lines.append("- None.")
    lines.extend(["", "### [suggestion]"])
    lines.extend(f"- {item}" for item in sugs) if sugs else lines.append("- None.")
    lines.extend(["", "### [nit]"])
    lines.extend(f"- {item}" for item in nit_list) if nit_list else lines.append("- None.")

    if ready["prep_actions"]:
        lines.extend(["", "### Checklist Follow-Ups"])
        lines.extend(f"- [ ] {act}" for act in ready["prep_actions"])

    return {
        "decision": decision,
        "readiness_score": ready["score"],
        "risk_level": risk["risk_level"],
        "markdown": "\n".join(lines) + "\n",
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool invocation and return the standard SuperAI envelope."""
    payload = args or {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "evaluate_pr_scope":
            result = evaluate_pr_scope(payload["files"], int(payload.get("lines_added", 0)), int(payload.get("lines_deleted", 0)))
        elif name == "audit_pr_body":
            result = audit_pr_body(payload["body"], bool(payload.get("is_breaking", False)))
        elif name == "assess_pr_risk":
            result = assess_pr_risk(
                payload["files"],
                int(payload.get("lines_added", 0)),
                int(payload.get("lines_deleted", 0)),
                bool(payload.get("is_breaking", False)),
                bool(payload.get("has_feature_flag", False)),
            )
        elif name == "score_readiness":
            result = score_readiness(
                payload["files"],
                payload["body"],
                int(payload.get("lines_added", 0)),
                int(payload.get("lines_deleted", 0)),
                bool(payload.get("is_breaking", False)),
                bool(payload.get("has_feature_flag", False)),
            )
        elif name == "render_review_comment":
            result = render_review_comment(
                title=payload["title"],
                files=payload["files"],
                body=payload["body"],
                lines_added=int(payload.get("lines_added", 0)),
                lines_deleted=int(payload.get("lines_deleted", 0)),
                is_breaking=bool(payload.get("is_breaking", False)),
                has_feature_flag=bool(payload.get("has_feature_flag", False)),
                blocking_notes=payload.get("blocking_notes"),
                suggestions=payload.get("suggestions"),
                nits=payload.get("nits"),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Code-review rubric and PR checklist skill")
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
