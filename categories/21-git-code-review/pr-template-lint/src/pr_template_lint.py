"""Pull Request Description & Evidence Linter (pr-template-lint).

Pure Python 3.12 stdlib implementation providing:
- PR body section parser and completeness scorer
- Markdown checkbox checklist completion analyzer
- Concrete verification evidence checker (commands, test counts, metrics)
- Bilingual PR template generator (feat / fix / refactor / security)
"""

from __future__ import annotations

import argparse
import json
import re
from typing import Any

PLUGIN_ID = "superai-pr-template-lint"

_HEADING_RE = r"^#{1,3}\s+(.+?)\s*$"
_CHECKBOX_RE = r"^\s*[-*]\s+\[([ xX])\]\s+(.*)$"
_ISSUE_RE = r"(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?|refs?)\s+#\d+|(?<![A-Za-z0-9_])#\d+|[A-Z][A-Z0-9]+-\d+"
_PLACEHOLDER_RE = r"(?:<!--.*?-->|\bTBD\b|\bTODO\b|<fill\s+in>|describe changes here)"

_SECTION_ALIASES: dict[str, tuple[str, ...]] = {
    "summary": ("summary", "what", "overview", "motivation", "摘要", "变更说明"),
    "test_plan": ("test plan", "testing", "verification", "how to test", "测试计划", "验证"),
    "risk_rollback": ("risk", "rollback", "impact", "deployment", "风险", "回滚"),
    "breaking": ("breaking", "migration", "破坏性变更", "迁移"),
}


def _split_sections(body: str) -> dict[str, str]:
    sections: dict[str, list[str]] = {"(intro)": []}
    current = "(intro)"
    for raw in body.replace("\r\n", "\n").split("\n"):
        hm = re.match(_HEADING_RE, raw)
        if hm:
            current = hm.group(1).strip().lower()
            sections.setdefault(current, [])
        else:
            sections.setdefault(current, []).append(raw)
    return {k: "\n".join(v).strip() for k, v in sections.items()}


def _find_section(sections: dict[str, str], canonical: str) -> str | None:
    aliases = _SECTION_ALIASES[canonical]
    for heading, content in sections.items():
        if any(alias in heading for alias in aliases):
            return content
    return None


def parse_pr_checklist(body: str) -> dict[str, Any]:
    """Parse Markdown checkbox tasks from a PR body and compute completion metrics."""
    if not isinstance(body, str):
        raise ValueError("'body' must be a string.")
    items: list[dict[str, Any]] = []
    for line_no, raw in enumerate(body.replace("\r\n", "\n").split("\n"), start=1):
        m = re.match(_CHECKBOX_RE, raw)
        if not m:
            continue
        checked = m.group(1).lower() == "x"
        label = m.group(2).strip()
        items.append({"line": line_no, "checked": checked, "label": label})

    total = len(items)
    done = sum(1 for item in items if item["checked"])
    pct = round((done / total) * 100.0, 1) if total else 100.0
    return {
        "total_items": total,
        "checked_count": done,
        "unchecked_count": total - done,
        "completion_pct": pct,
        "unchecked_items": [i["label"] for i in items if not i["checked"]],
        "items": items,
    }


def detect_missing_evidence(body: str) -> dict[str, Any]:
    """Check whether PR description provides concrete test/verification evidence."""
    if not isinstance(body, str):
        raise ValueError("'body' must be a string.")
    sections = _split_sections(body)
    test_text = _find_section(sections, "test_plan") or ""
    full = body

    has_command = bool(re.search(r"(?:pytest|npm test|go test|cargo test|unittest|python -m|`[^`]+`)", test_text or full, flags=re.IGNORECASE))
    has_outcome = bool(re.search(r"(?:\b\d+\s+(?:passed|tests?|assertions?)\b|exit\s*code\s*0|100%|all green|ok\b)", test_text or full, flags=re.IGNORECASE))
    has_artifact = bool(re.search(r"(?:screenshot|recording|benchmark|latency|ms\b|p95|coverage)", full, flags=re.IGNORECASE))
    is_vague = bool(re.search(r"\b(?:tested locally|works on my machine|trust me|looks good)\b", full, flags=re.IGNORECASE)) and not has_outcome

    issues: list[str] = []
    if not test_text.strip():
        issues.append("Missing dedicated Test Plan / Verification section.")
    if not has_command:
        issues.append("No verification command or code block cited.")
    if not has_outcome:
        issues.append("No concrete test outcome (e.g. '12 passed') recorded.")
    if is_vague:
        issues.append("Contains vague claim without reproducible test evidence.")

    return {
        "has_test_section": bool(test_text.strip()),
        "has_command": has_command,
        "has_outcome": has_outcome,
        "has_artifact_or_metric": has_artifact,
        "evidence_complete": len(issues) == 0,
        "issues": issues,
    }


def audit_pr_body(
    body: str,
    require_risk_section: bool = True,
    require_issue_link: bool = True,
    is_breaking: bool = False,
) -> dict[str, Any]:
    """Audit a PR body for required sections, issue links, evidence, and checklists."""
    if not isinstance(body, str) or not body.strip():
        raise ValueError("'body' must be a non-empty string.")

    sections = _split_sections(body)
    summary_raw = _find_section(sections, "summary") or sections.get("(intro)", "")
    summary_text = re.sub(r"<!--.*?-->", "", summary_raw, flags=re.DOTALL)
    summary_text = re.sub(r"^\s*[-*]\s+\[[ xX]\].*$", "", summary_text, flags=re.MULTILINE).strip()
    risk_text = _find_section(sections, "risk_rollback")
    breaking_text = _find_section(sections, "breaking")
    checklist = parse_pr_checklist(body)
    evidence = detect_missing_evidence(body)

    has_issue = bool(re.search(_ISSUE_RE, body, flags=re.IGNORECASE))
    placeholders = re.findall(_PLACEHOLDER_RE, body, flags=re.IGNORECASE | re.DOTALL)

    findings: list[dict[str, str]] = []
    score = 100

    def flag(rule: str, severity: str, detail: str, penalty: int) -> None:
        nonlocal score
        score = max(0, score - penalty)
        findings.append({"rule": rule, "severity": severity, "detail": detail})

    if len(summary_text.strip()) < 20:
        flag("missing_summary", "error", "Summary section is missing or too brief (< 20 chars).", 20)
    if require_issue_link and not has_issue:
        flag("missing_issue_link", "warning", "No linked issue or ticket ID found.", 15)
    if not evidence["evidence_complete"]:
        for iss in evidence["issues"]:
            flag("verification_evidence", "warning", iss, 10)
    if require_risk_section and not (risk_text and risk_text.strip()):
        flag("missing_risk_rollback", "warning", "Missing Risk / Rollback notes section.", 15)
    if is_breaking and not (breaking_text and breaking_text.strip()):
        flag("missing_breaking_notes", "error", "Breaking PR requires migration notes section.", 20)
    if checklist["unchecked_count"] > 0:
        flag("unchecked_checklist", "warning", f"{checklist['unchecked_count']} checklist item(s) remain unchecked.", 10)
    if placeholders:
        flag("template_placeholders", "warning", f"Detected {len(placeholders)} unfilled template placeholder(s).", 10)

    has_error = any(f["severity"] == "error" for f in findings)
    status = "fail" if (has_error or score < 60) else ("warn" if findings else "pass")
    return {
        "status": status,
        "score": score,
        "has_issue_link": has_issue,
        "checklist": checklist,
        "evidence": evidence,
        "finding_count": len(findings),
        "findings": findings,
    }


def generate_pr_template(kind: str = "feat", include_zh: bool = True) -> dict[str, Any]:
    """Generate a structured Markdown PR template tailored to change kind."""
    clean_kind = kind.strip().lower()
    if clean_kind not in {"feat", "fix", "refactor", "security"}:
        raise ValueError("kind must be one of: feat, fix, refactor, security.")

    title_map = {
        "feat": "Summary / 变更摘要" if include_zh else "Summary",
        "fix": "Root Cause & Fix / 根因与修复" if include_zh else "Root Cause & Fix",
        "refactor": "Refactoring Scope / 重构范围" if include_zh else "Refactoring Scope",
        "security": "Security Impact & Mitigation / 安全影响与修复" if include_zh else "Security Impact & Mitigation",
    }
    extra_check = {
        "feat": "- [ ] Added unit tests and updated documentation / 已补单测并更新文档" if include_zh else "- [ ] Added unit tests and updated documentation",
        "fix": "- [ ] Added regression test covering the bug / 已补充回归测试用例" if include_zh else "- [ ] Added regression test covering the bug",
        "refactor": "- [ ] Verified zero behavior changes / 已确认无外部行为变化" if include_zh else "- [ ] Verified zero behavior changes",
        "security": "- [ ] Verified no sensitive tokens or regressions / 已确认无敏感泄露或回退" if include_zh else "- [ ] Verified no sensitive tokens or regressions",
    }[clean_kind]

    issue_hdr = "Linked Issue / 关联单号" if include_zh else "Linked Issue"
    test_hdr = "Test Plan / 验证证据" if include_zh else "Test Plan"
    risk_hdr = "Risk & Rollback / 风险与回滚" if include_zh else "Risk & Rollback"
    chk_hdr = "Checklist / 自查清单" if include_zh else "Checklist"
    self_rev = "- [ ] Self-reviewed diff for cleanliness / 已自查差异" if include_zh else "- [ ] Self-reviewed diff for cleanliness"

    lines = [
        f"## {title_map[clean_kind]}",
        "Explain motivation and key changes.",
        "",
        f"## {issue_hdr}",
        "Closes #000",
        "",
        f"## {test_hdr}",
        "- Command: `python -m pytest -q`",
        "- Result: `N passed`",
        "",
        f"## {risk_hdr}",
        "- Risk level: low / medium / high",
        "- Rollback plan: revert PR cleanly.",
        "",
        f"## {chk_hdr}",
        extra_check,
        self_rev,
    ]
    return {
        "kind": clean_kind,
        "include_zh": include_zh,
        "markdown": "\n".join(lines) + "\n",
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_pr_body",
        "description": "Audit a PR description for summary, issue link, test evidence, risk/rollback, and checklists.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "body": {"type": "string"},
                "require_risk_section": {"type": "boolean", "default": True},
                "require_issue_link": {"type": "boolean", "default": True},
                "is_breaking": {"type": "boolean", "default": False},
            },
            "required": ["body"],
        },
    },
    {
        "name": "parse_pr_checklist",
        "description": "Extract Markdown checkbox tasks and report checked/unchecked completion metrics.",
        "inputSchema": {
            "type": "object",
            "properties": {"body": {"type": "string"}},
            "required": ["body"],
        },
    },
    {
        "name": "detect_missing_evidence",
        "description": "Verify whether a PR description cites concrete test commands and outcomes.",
        "inputSchema": {
            "type": "object",
            "properties": {"body": {"type": "string"}},
            "required": ["body"],
        },
    },
    {
        "name": "generate_pr_template",
        "description": "Generate a bilingual Markdown PR template for feat, fix, refactor, or security changes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "kind": {"type": "string", "default": "feat"},
                "include_zh": {"type": "boolean", "default": True},
            },
        },
    },
]


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")

    if name == "audit_pr_body":
        return audit_pr_body(
            body=args["body"],
            require_risk_section=bool(args.get("require_risk_section", True)),
            require_issue_link=bool(args.get("require_issue_link", True)),
            is_breaking=bool(args.get("is_breaking", False)),
        )
    if name == "parse_pr_checklist":
        return parse_pr_checklist(body=args["body"])
    if name == "detect_missing_evidence":
        return detect_missing_evidence(body=args["body"])
    if name == "generate_pr_template":
        return generate_pr_template(
            kind=str(args.get("kind", "feat")),
            include_zh=bool(args.get("include_zh", True)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool / --args."""
    parser = argparse.ArgumentParser(description="Pull Request Description & Evidence Linter MCP plugin")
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
