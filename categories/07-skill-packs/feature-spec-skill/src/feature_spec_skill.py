"""Pure-stdlib feature specification and Gherkin acceptance-criteria toolkit."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-feature-spec-skill"

_SCENARIO_SPLIT_RE = re.compile(r"^\s*Scenario(?: Outline)?:\s*(.+?)\s*$", re.MULTILINE | re.IGNORECASE)
_PLACEHOLDER_RE = re.compile(r"\b(TBD|TODO|FIXME)\b")
_VAGUE_ASSERT_RE = re.compile(r"\b(works correctly|works properly|looks good|as expected|handles errors? properly|should be fine)\b", re.IGNORECASE)
_REQUIRED_SECTIONS = ("problem", "goals", "non-goals", "acceptance criteria", "metrics", "rollout")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "create_feature_spec",
        "description": "Scaffold a structured feature spec / PRD Markdown with Gherkin scenarios.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "owner": {"type": "string"},
                "problem": {"type": "string"},
                "goals": {"type": "array", "items": {"type": "string"}},
                "non_goals": {"type": "array", "items": {"type": "string"}},
                "scenarios": {"type": "array", "items": {"type": "object"}},
                "metrics": {"type": "array", "items": {"type": "string"}},
                "rollout": {"type": "string"},
            },
            "required": ["title"],
        },
    },
    {
        "name": "validate_gherkin",
        "description": "Validate Given/When/Then Gherkin scenarios for completeness and specificity.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
            },
            "required": ["text"],
        },
    },
    {
        "name": "audit_feature_spec",
        "description": "Audit feature spec Markdown for required sections and TBD placeholders.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
            },
            "required": ["markdown"],
        },
    },
    {
        "name": "score_eng_readiness",
        "description": "Score engineering readiness (0-100, Grade A-D) for a feature specification.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
            },
            "required": ["markdown"],
        },
    },
    {
        "name": "render_acceptance_matrix",
        "description": "Render a Markdown QA traceability matrix from Gherkin acceptance scenarios.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
            },
            "required": ["text"],
        },
    },
]


def _extract_scenarios(text: str) -> list[dict[str, Any]]:
    matches = list(_SCENARIO_SPLIT_RE.finditer(text))
    parsed: list[dict[str, Any]] = []
    for idx, match in enumerate(matches):
        name = match.group(1).strip()
        start = match.end()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(text)
        block = text[start:end]
        # Stop at closing code fence or next Markdown heading.
        block = re.split(r"(?m)^(?:```|##\s+)", block, maxsplit=1)[0]
        given: list[str] = []
        when: list[str] = []
        then: list[str] = []
        curr = ""
        for raw_line in block.splitlines():
            line = raw_line.strip()
            if not line:
                continue
            low = line.lower()
            if low.startswith("given "):
                curr = "given"
                given.append(line[6:].strip())
            elif low.startswith("when "):
                curr = "when"
                when.append(line[5:].strip())
            elif low.startswith("then "):
                curr = "then"
                then.append(line[5:].strip())
            elif low.startswith(("and ", "but ")):
                body = line.split(" ", 1)[1].strip()
                if curr == "given":
                    given.append(body)
                elif curr == "when":
                    when.append(body)
                elif curr == "then":
                    then.append(body)
        parsed.append({"name": name, "given": given, "when": when, "then": then})
    return parsed


def validate_gherkin(text: str) -> dict[str, Any]:
    """Validate Given/When/Then scenarios for completeness and specificity."""
    if not isinstance(text, str):
        raise ValueError("text must be a string")
    scenarios = _extract_scenarios(text)
    issues: list[dict[str, str]] = []
    if not scenarios:
        issues.append({"scenario": "*", "rule": "no_scenarios_found", "severity": "error", "detail": "Add at least one 'Scenario:' block."})
    for sc in scenarios:
        for clause in ("given", "when", "then"):
            if not sc[clause]:
                issues.append({"scenario": sc["name"], "rule": f"missing_{clause}", "severity": "error", "detail": f"Scenario '{sc['name']}' is missing a {clause.title()} clause."})
        for assertion in sc["then"]:
            if _VAGUE_ASSERT_RE.search(assertion):
                issues.append({"scenario": sc["name"], "rule": "vague_assertion", "severity": "warning", "detail": f"Assertion '{assertion}' is vague; specify observable output."})

    errors = sum(1 for i in issues if i["severity"] == "error")
    return {
        "valid": errors == 0,
        "scenario_count": len(scenarios),
        "error_count": errors,
        "warning_count": sum(1 for i in issues if i["severity"] == "warning"),
        "scenarios": scenarios,
        "issues": issues,
    }


def create_feature_spec(
    title: str,
    owner: str = "@product-owner",
    problem: str = "",
    goals: list[str] | None = None,
    non_goals: list[str] | None = None,
    scenarios: list[dict[str, Any]] | None = None,
    metrics: list[str] | None = None,
    rollout: str = "",
) -> dict[str, Any]:
    """Scaffold a structured feature specification Markdown document."""
    if not isinstance(title, str) or not title.strip():
        raise ValueError("title must be a non-empty string")
    g_list = goals or ["TBD: define measurable user outcome."]
    ng_list = non_goals or ["TBD: explicitly list out-of-scope behavior."]
    m_list = metrics or ["TBD: define primary KPI and guardrail metric."]
    sc_list = scenarios or [
        {
            "name": "Happy path",
            "given": "an authenticated user with valid permissions",
            "when": f"they complete the '{title.strip()}' workflow",
            "then": "the updated state is persisted and confirmed in the UI",
        }
    ]

    lines = [
        f"# Feature Spec: {title.strip()}",
        "",
        f"- **Owner:** {owner}",
        "",
        "## Problem",
        problem.strip() or "TBD: describe the user problem and supporting evidence.",
        "",
        "## Goals",
    ]
    lines.extend(f"- {g}" for g in g_list)
    lines.extend(["", "## Non-Goals"])
    lines.extend(f"- {n}" for n in ng_list)
    lines.extend(["", "## Acceptance Criteria", "```gherkin"])
    for sc in sc_list:
        lines.append(f"Scenario: {sc.get('name', 'Scenario')}")
        lines.append(f"  Given {sc.get('given', 'TBD')}")
        lines.append(f"  When {sc.get('when', 'TBD')}")
        lines.append(f"  Then {sc.get('then', 'TBD')}")
        lines.append("")
    lines.extend(["```", "", "## Success Metrics"])
    lines.extend(f"- {m}" for m in m_list)
    lines.extend([
        "",
        "## Rollout & Rollback",
        rollout.strip() or "TBD: feature flag rollout stages and rollback trigger.",
        "",
    ])
    md = "\n".join(lines)
    readiness = score_eng_readiness(md)
    return {"title": title.strip(), "markdown": md, "readiness": readiness}


def audit_feature_spec(markdown: str) -> dict[str, Any]:
    """Audit feature spec Markdown for required sections and placeholders."""
    if not isinstance(markdown, str) or not markdown.strip():
        raise ValueError("markdown must be a non-empty string")
    lower = markdown.lower()
    missing = [sec for sec in _REQUIRED_SECTIONS if sec not in lower]
    placeholders = _PLACEHOLDER_RE.findall(markdown)
    gherkin = validate_gherkin(markdown)
    return {
        "valid": len(missing) == 0 and gherkin["valid"],
        "missing_sections": missing,
        "placeholder_count": len(placeholders),
        "gherkin": gherkin,
    }


def score_eng_readiness(markdown: str) -> dict[str, Any]:
    """Compute engineering readiness score and verdict."""
    audit = audit_feature_spec(markdown)
    score = 100
    score -= len(audit["missing_sections"]) * 14
    score -= min(20, audit["placeholder_count"] * 5)
    score -= audit["gherkin"]["error_count"] * 15
    score -= audit["gherkin"]["warning_count"] * 5
    score = max(0, min(100, score))
    grade = "A" if score >= 90 else ("B" if score >= 75 else ("C" if score >= 60 else "D"))
    verdict = "ready_for_build" if score >= 85 and audit["valid"] and audit["placeholder_count"] == 0 else (
        "needs_clarification" if score >= 60 else "draft"
    )
    actions: list[str] = []
    if audit["missing_sections"]:
        actions.append(f"Add sections: {', '.join(audit['missing_sections'])}.")
    if audit["placeholder_count"]:
        actions.append(f"Resolve {audit['placeholder_count']} TBD/TODO placeholder(s).")
    if not audit["gherkin"]["valid"]:
        actions.append("Fix incomplete Gherkin Given/When/Then scenarios.")
    return {
        "score": score,
        "grade": grade,
        "verdict": verdict,
        "actions": actions,
        "audit": audit,
    }


def render_acceptance_matrix(text: str) -> dict[str, Any]:
    """Render a Markdown QA traceability matrix from Gherkin scenarios."""
    gh = validate_gherkin(text)
    lines = [
        "| # | Scenario | Given | When | Then | Status |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for idx, sc in enumerate(gh["scenarios"], start=1):
        lines.append(
            f"| {idx} | {sc['name']} | {'; '.join(sc['given']) or '—'} | "
            f"{'; '.join(sc['when']) or '—'} | {'; '.join(sc['then']) or '—'} | pending |"
        )
    return {
        "scenario_count": gh["scenario_count"],
        "valid": gh["valid"],
        "markdown": "\n".join(lines) + "\n",
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool invocation and return the standard SuperAI envelope."""
    payload = args or {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "create_feature_spec":
            result = create_feature_spec(
                title=payload["title"],
                owner=str(payload.get("owner", "@product-owner")),
                problem=str(payload.get("problem", "")),
                goals=payload.get("goals"),
                non_goals=payload.get("non_goals"),
                scenarios=payload.get("scenarios"),
                metrics=payload.get("metrics"),
                rollout=str(payload.get("rollout", "")),
            )
        elif name == "validate_gherkin":
            result = validate_gherkin(payload["text"])
        elif name == "audit_feature_spec":
            result = audit_feature_spec(payload["markdown"])
        elif name == "score_eng_readiness":
            result = score_eng_readiness(payload["markdown"])
        elif name == "render_acceptance_matrix":
            result = render_acceptance_matrix(payload["text"])
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Feature spec and Gherkin acceptance skill")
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
