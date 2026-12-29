"""Engineering Design Doc & RFC Quality Scorer (技术方案与设计文档完整度评分器).

Pure Python 3.12 standard-library plugin providing:
- 8-dimension weighted rubric scoring for engineering design docs and RFCs
- Substantive depth checks (diagrams, trade-offs, rollback, alerts)
- Revision comparison showing score deltas and closed/regressed gaps
- Tailored bilingual Markdown spec template generation and review scorecards
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-tech-spec-scorer"

_RUBRIC: list[dict[str, Any]] = [
    {"key": "context", "label": "Context & Problem", "weight": 10, "aliases": ("context", "background", "problem", "motivation", "背景", "问题")},
    {"key": "goals", "label": "Goals & Success Metrics", "weight": 12, "aliases": ("goals", "objectives", "success metrics", "目标", "指标")},
    {"key": "non_goals", "label": "Non-Goals / Out of Scope", "weight": 8, "aliases": ("non-goals", "non goals", "out of scope", "非目标", "范围外")},
    {"key": "architecture", "label": "Proposed Architecture / Design", "weight": 20, "aliases": ("architecture", "design", "proposal", "solution", "架构", "设计方案", "详细设计")},
    {"key": "alternatives", "label": "Alternatives Considered", "weight": 14, "aliases": ("alternatives", "trade-offs", "options considered", "备选方案", "权衡")},
    {"key": "security", "label": "Security & Privacy", "weight": 12, "aliases": ("security", "privacy", "auth", "threat", "安全", "隐私", "权限")},
    {"key": "rollout_rollback", "label": "Rollout & Rollback Plan", "weight": 12, "aliases": ("rollout", "rollback", "migration", "deployment", "灰度", "发布", "回滚")},
    {"key": "observability", "label": "Observability & Testing", "weight": 12, "aliases": ("observability", "monitoring", "alerting", "telemetry", "testing", "可观测", "监控", "告警", "测试")},
]

_PROFILES: dict[str, list[str]] = {
    "standard": [r["key"] for r in _RUBRIC],
    "lightweight": ["context", "goals", "non_goals", "architecture", "rollout_rollback"],
    "security_critical": [r["key"] for r in _RUBRIC],
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "score_tech_spec",
        "description": "Score an engineering design doc or RFC across weighted completeness dimensions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
                "profile": {"type": "string", "enum": ["standard", "lightweight", "security_critical"], "default": "standard"},
            },
            "required": ["markdown"],
        },
    },
    {
        "name": "compare_spec_revisions",
        "description": "Diff scores and gaps between baseline and revised design doc drafts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "old_markdown": {"type": "string"},
                "new_markdown": {"type": "string"},
                "profile": {"type": "string", "enum": ["standard", "lightweight", "security_critical"], "default": "standard"},
            },
            "required": ["old_markdown", "new_markdown"],
        },
    },
    {
        "name": "generate_spec_template",
        "description": "Generate a ready-to-fill Markdown design-doc template for a given profile.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "default": "Technical Design Spec"},
                "profile": {"type": "string", "enum": ["standard", "lightweight", "security_critical"], "default": "standard"},
            },
        },
    },
    {
        "name": "render_scorecard_markdown",
        "description": "Render the spec evaluation scorecard and action items as Markdown.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
                "title": {"type": "string", "default": "Tech Spec Review Scorecard"},
                "profile": {"type": "string", "enum": ["standard", "lightweight", "security_critical"], "default": "standard"},
            },
            "required": ["markdown"],
        },
    },
]


def _parse_sections(markdown: str) -> list[dict[str, Any]]:
    sections: list[dict[str, Any]] = []
    cur: dict[str, Any] | None = None
    buf: list[str] = []
    in_fence = False

    def _flush() -> None:
        nonlocal cur, buf
        if cur is not None:
            cur["content"] = "\n".join(buf).strip()
            sections.append(cur)
            buf = []

    for line in markdown.replace("\r\n", "\n").splitlines():
        s = line.strip()
        if s.startswith("```") or s.startswith("~~~"):
            in_fence = not in_fence
            if cur is not None:
                buf.append(line)
            continue
        if not in_fence:
            m = re.match(r"^(#{1,4})\s+(.+?)\s*$", s)
            if m:
                _flush()
                cur = {"level": len(m.group(1)), "title": m.group(2).strip(), "content": ""}
                continue
        if cur is not None:
            buf.append(line)
    _flush()
    return sections


def _count_units(text: str) -> int:
    zh = len(re.findall(r"[\u4e00-\u9fff]", text))
    en = len(re.findall(r"[A-Za-z0-9]+", re.sub(r"[\u4e00-\u9fff]", " ", text)))
    return zh + en


def score_tech_spec(markdown: str, profile: str = "standard") -> dict[str, Any]:
    """Score an engineering design doc or RFC against a weighted rubric."""
    if not isinstance(markdown, str):
        raise ValueError("markdown must be a string")
    if profile not in _PROFILES:
        raise ValueError(f"Unsupported profile: {profile}")

    active_keys = set(_PROFILES[profile])
    active_items = [r for r in _RUBRIC if r["key"] in active_keys]
    total_possible = sum(int(r["weight"]) for r in active_items)
    if profile == "security_critical":
        total_possible += 8  # bonus weight requirement for security depth

    sections = _parse_sections(markdown)
    dimensions: list[dict[str, Any]] = []
    gaps: list[str] = []
    earned = 0.0

    for item in active_items:
        weight = float(item["weight"])
        if profile == "security_critical" and item["key"] == "security":
            weight += 8.0

        matched = None
        for prefer_sub in (True, False):
            for sec in sections:
                if prefer_sub and sec["level"] < 2:
                    continue
                tl = sec["title"].lower()
                if item["key"] == "goals" and ("non-goal" in tl or "non goal" in tl or "非目标" in tl):
                    continue
                if any(a in tl for a in item["aliases"]):
                    matched = sec
                    break
            if matched is not None:
                break

        if matched is None:
            status = "missing"
            dim_score = 0.0
            gaps.append(f"Add section: {item['label']}")
            units = 0
        else:
            units = _count_units(matched["content"])
            if units >= 15:
                status = "strong"
                dim_score = weight
            elif units >= 6:
                status = "partial"
                dim_score = weight * 0.65
                gaps.append(f"Expand '{matched['title']}' with concrete details.")
            else:
                status = "stub"
                dim_score = weight * 0.25
                gaps.append(f"Section '{matched['title']}' is a placeholder stub.")

        earned += dim_score
        dimensions.append(
            {
                "key": item["key"],
                "label": item["label"],
                "status": status,
                "heading": matched["title"] if matched else "",
                "word_units": units,
                "earned": round(dim_score, 1),
                "max": round(weight, 1),
            }
        )

    has_diagram = bool(re.search(r"```(?:mermaid|plantuml|dot|ascii)\b|!\[", markdown, re.IGNORECASE))
    if not has_diagram:
        gaps.append("Include at least one architecture/flow diagram (Mermaid or image).")

    score = round(min(100.0, (earned / total_possible) * 100.0), 1) if total_possible else 0.0
    if score >= 85:
        grade, verdict = "A", "ready"
    elif score >= 70:
        grade, verdict = "B", "revise"
    elif score >= 50:
        grade, verdict = "C", "revise"
    else:
        grade, verdict = "D", "incomplete"

    return {
        "profile": profile,
        "score": score,
        "grade": grade,
        "verdict": verdict,
        "has_diagram": has_diagram,
        "missing_count": sum(1 for d in dimensions if d["status"] == "missing"),
        "gap_count": len(gaps),
        "gaps": gaps,
        "dimensions": dimensions,
    }


def compare_spec_revisions(
    old_markdown: str,
    new_markdown: str,
    profile: str = "standard",
) -> dict[str, Any]:
    """Compare baseline and revised design doc evaluations."""
    old_res = score_tech_spec(old_markdown, profile=profile)
    new_res = score_tech_spec(new_markdown, profile=profile)

    old_dims = {d["key"]: d for d in old_res["dimensions"]}
    improved: list[str] = []
    regressed: list[str] = []
    for d in new_res["dimensions"]:
        prev = old_dims.get(d["key"])
        if not prev:
            continue
        if d["earned"] > prev["earned"]:
            improved.append(f"{d['label']} ({prev['status']} -> {d['status']})")
        elif d["earned"] < prev["earned"]:
            regressed.append(f"{d['label']} ({prev['status']} -> {d['status']})")

    return {
        "old_score": old_res["score"],
        "new_score": new_res["score"],
        "delta": round(new_res["score"] - old_res["score"], 1),
        "improved": improved,
        "regressed": regressed,
        "remaining_gaps": new_res["gaps"],
    }


def generate_spec_template(title: str = "Technical Design Spec", profile: str = "standard") -> dict[str, Any]:
    """Generate a tailored bilingual Markdown engineering design-doc template."""
    if profile not in _PROFILES:
        raise ValueError(f"Unsupported profile: {profile}")
    active_keys = set(_PROFILES[profile])
    lines = [f"# {title}", "", "> Status: Draft | Profile: `" + profile + "` | Owners: TBD", ""]
    hints = {
        "context": "Describe the problem, current limitations, and why solving it matters now.",
        "goals": "- List measurable outcomes, target SLAs, and KPIs.",
        "non_goals": "- Explicitly state what this design will NOT solve in this phase.",
        "architecture": "Include component boundaries, data flow, and a Mermaid diagram.",
        "alternatives": "- Option A vs Option B: summarize trade-offs and rejection rationale.",
        "security": "- AuthN/AuthZ model, data protection, input validation, and abuse risks.",
        "rollout_rollback": "- Canary stages, feature flags, migration order, and exact rollback steps.",
        "observability": "- Key metrics, structured logs, alerts, and unit/integration test strategy.",
    }
    for item in _RUBRIC:
        if item["key"] in active_keys:
            lines.extend([f"## {item['label']}", hints[item["key"]], ""])
    return {"profile": profile, "section_count": len(active_keys), "markdown": "\n".join(lines).strip()}


def render_scorecard_markdown(
    markdown: str,
    title: str = "Tech Spec Review Scorecard",
    profile: str = "standard",
) -> dict[str, Any]:
    """Render the rubric evaluation scorecard as concise Markdown."""
    res = score_tech_spec(markdown, profile=profile)
    lines = [
        f"# {title}",
        "",
        f"- **Score:** `{res['score']}/100` (Grade **{res['grade']}** · Verdict: `{res['verdict'].upper()}`)",
        f"- **Profile:** `{res['profile']}` | **Diagram present:** {'Yes' if res['has_diagram'] else 'No'}",
        "",
        "| Dimension | Status | Score | Heading |",
        "| --- | --- | ---: | --- |",
    ]
    for d in res["dimensions"]:
        lines.append(f"| {d['label']} | `{d['status'].upper()}` | {d['earned']}/{d['max']} | {d['heading'] or '-'} |")
    if res["gaps"]:
        lines.extend(["", "## Action Items", ""])
        for g in res["gaps"]:
            lines.append(f"- [ ] {g}")
    return {"score": res["score"], "grade": res["grade"], "verdict": res["verdict"], "markdown": "\n".join(lines)}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations by name."""
    args = arguments or {}
    if name == "score_tech_spec":
        return score_tech_spec(markdown=args.get("markdown", ""), profile=args.get("profile", "standard"))
    if name == "compare_spec_revisions":
        return compare_spec_revisions(
            old_markdown=args.get("old_markdown", ""),
            new_markdown=args.get("new_markdown", ""),
            profile=args.get("profile", "standard"),
        )
    if name == "generate_spec_template":
        return generate_spec_template(title=args.get("title", "Technical Design Spec"), profile=args.get("profile", "standard"))
    if name == "render_scorecard_markdown":
        return render_scorecard_markdown(
            markdown=args.get("markdown", ""),
            title=args.get("title", "Tech Spec Review Scorecard"),
            profile=args.get("profile", "standard"),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="Engineering Design Doc & RFC Quality Scorer CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string.")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if parsed.tool:
        payload = json.loads(parsed.args)
        result = handle_tool_call(parsed.tool, payload)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    parser.print_help(sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
