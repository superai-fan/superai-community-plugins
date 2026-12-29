"""Executive Presentation Storyline & Arc QA (高管汇报 PPT 逻辑主线与页数质检器).

Pure Python 3.12 standard-library plugin providing:
- SCQA and Pyramid-principle narrative arc auditing
- Action-title vs vague-label detection
- Bullet density and executive ask/next-steps checks
- Slide pacing budget validation and preset outline generation
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-slides-outline-qa"

_VAGUE_TITLES = {
    "overview", "summary", "agenda", "metrics", "data", "results", "update",
    "background", "context", "details", "discussion", "appendix", "status",
    "概述", "背景", "数据", "指标", "进展", "总结", "讨论", "目录",
}

_PRESETS: dict[str, list[dict[str, Any]]] = {
    "board_update": [
        {"role": "executive_summary", "title": "Q4 ARR grew 24% while churn fell below 3%", "bullets": ["Key highlight 1", "Key highlight 2", "Decision ask"]},
        {"role": "situation", "title": "Enterprise adoption expanded across three core verticals", "bullets": ["Metric trend", "Retention driver"]},
        {"role": "complication", "title": "Inference compute costs rose faster than margin target", "bullets": ["Unit cost gap", "Peak-hour bottleneck"]},
        {"role": "answer", "title": "Tiered caching and batching restore 72% gross margin", "bullets": ["Cache plan", "Rollout phasing"]},
        {"role": "ask", "title": "Approve Q1 infra budget reallocation and hire two SREs", "bullets": ["Budget delta", "90-day milestones"]},
    ],
    "product_pitch": [
        {"role": "situation", "title": "Teams spend 6 hours weekly reconciling scattered docs", "bullets": ["Workflow pain", "Customer quote"]},
        {"role": "complication", "title": "Manual checks miss drift and delay launches", "bullets": ["Error cost", "Review latency"]},
        {"role": "answer", "title": "Automated validation cuts review time by 70%", "bullets": ["Live workflow", "Early pilot KPIs"]},
        {"role": "ask", "title": "Launch 30-day pilot with two engineering squads", "bullets": ["Success criteria", "Timeline"]},
    ],
    "incident_review": [
        {"role": "executive_summary", "title": "42-minute checkout outage caused by pool exhaustion", "bullets": ["Impact scope", "Root cause summary"]},
        {"role": "situation", "title": "Detection fired in 4 minutes via synthetic probes", "bullets": ["T+0..T+15 timeline", "Mitigation actions"]},
        {"role": "complication", "title": "Retry storm amplified recovery time after primary fix", "bullets": ["Contributing factor", "Alert blind spot"]},
        {"role": "answer", "title": "Bounded retries and circuit breakers prevent recurrence", "bullets": ["Fix owners", "Target dates"]},
    ],
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_slide_outline",
        "description": "Audit a slide outline against SCQA/Pyramid principles, action titles, and density.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "slides": {"type": "array", "items": {"type": "object"}},
                "max_bullets_per_slide": {"type": "integer", "default": 5},
                "max_slides": {"type": "integer", "default": 15},
            },
            "required": ["slides"],
        },
    },
    {
        "name": "check_pacing_budget",
        "description": "Validate per-slide time allocations against total talk budget.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "slides": {"type": "array", "items": {"type": "object"}},
                "target_minutes": {"type": "number", "default": 15.0},
            },
            "required": ["slides"],
        },
    },
    {
        "name": "generate_scqa_outline",
        "description": "Generate an executive SCQA presentation outline preset.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "preset": {"type": "string", "enum": list(_PRESETS.keys()), "default": "board_update"},
                "target_minutes": {"type": "number", "default": 15.0},
            },
        },
    },
    {
        "name": "render_outline_review_markdown",
        "description": "Render the outline QA scorecard and pacing review as Markdown.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "slides": {"type": "array", "items": {"type": "object"}},
                "target_minutes": {"type": "number", "default": 15.0},
                "title": {"type": "string", "default": "Executive Deck Storyline QA"},
            },
            "required": ["slides"],
        },
    },
]


def _is_action_title(title: str) -> bool:
    clean = title.strip()
    if not clean:
        return False
    low = re.sub(r"[^a-z0-9\u4e00-\u9fff\s]+", "", clean.lower()).strip()
    if low in _VAGUE_TITLES:
        return False
    zh_len = len(re.findall(r"[\u4e00-\u9fff]", clean))
    en_words = len(re.findall(r"[A-Za-z0-9]+", re.sub(r"[\u4e00-\u9fff]", " ", clean)))
    return (en_words >= 4) or (zh_len >= 8)


def _infer_roles(slides: list[dict[str, Any]]) -> set[str]:
    roles: set[str] = set()
    for s in slides:
        explicit = str(s.get("role", "")).strip().lower()
        if explicit:
            roles.add(explicit)
        title_low = str(s.get("title", "")).lower()
        if any(k in title_low for k in ("summary", "tldr", "executive", "结论先行", "核心结论")):
            roles.add("executive_summary")
        if any(k in title_low for k in ("ask", "next step", "decision", "approve", "建议", "决策", "下一步")):
            roles.add("ask")
        if any(k in title_low for k in ("problem", "risk", "gap", "cost", "rose", "outage", "问题", "挑战", "风险")):
            roles.add("complication")
    return roles


def audit_slide_outline(
    slides: list[dict[str, Any]],
    max_bullets_per_slide: int = 5,
    max_slides: int = 15,
) -> dict[str, Any]:
    """Audit executive presentation outline for SCQA arc, action titles, and density."""
    if not isinstance(slides, list) or not slides:
        raise ValueError("slides must be a non-empty list")

    findings: list[dict[str, Any]] = []
    penalty = 0
    vague_title_slides: list[int] = []
    overloaded_slides: list[int] = []

    for idx, sl in enumerate(slides, start=1):
        title = str(sl.get("title", "")).strip()
        bullets = sl.get("bullets") or []
        if not title:
            findings.append({"slide": idx, "severity": "error", "code": "MISSING_TITLE", "message": "Slide has no headline."})
            penalty += 12
        elif not _is_action_title(title):
            vague_title_slides.append(idx)
            findings.append({"slide": idx, "severity": "warning", "code": "VAGUE_TITLE", "message": f"Title '{title}' lacks a clear takeaway conclusion."})
            penalty += 7

        if len(bullets) > max_bullets_per_slide:
            overloaded_slides.append(idx)
            findings.append({"slide": idx, "severity": "warning", "code": "BULLET_OVERLOAD", "message": f"Slide has {len(bullets)} bullets (limit {max_bullets_per_slide})."})
            penalty += 6

    if len(slides) > max_slides:
        findings.append({"slide": 0, "severity": "warning", "code": "TOO_MANY_SLIDES", "message": f"Deck has {len(slides)} slides (recommended <= {max_slides} for exec review)."})
        penalty += 8

    roles = _infer_roles(slides)
    missing_arc: list[str] = []
    if "executive_summary" not in roles and "answer" not in roles:
        missing_arc.append("executive_summary/answer")
        findings.append({"slide": 1, "severity": "warning", "code": "MISSING_TOP_ANSWER", "message": "Lead with an executive summary or clear answer slide (Pyramid Principle)."})
        penalty += 10
    if "complication" not in roles:
        missing_arc.append("complication")
        findings.append({"slide": 0, "severity": "info", "code": "MISSING_COMPLICATION", "message": "Clarify the tension/complication motivating this proposal."})
        penalty += 4
    if "ask" not in roles:
        missing_arc.append("ask/next_steps")
        findings.append({"slide": len(slides), "severity": "warning", "code": "MISSING_ASK", "message": "End with an explicit decision ask or next steps."})
        penalty += 8

    score = max(0, min(100, 100 - penalty))
    grade = "A" if score >= 90 else ("B" if score >= 75 else ("C" if score >= 60 else "D"))
    return {
        "score": score,
        "grade": grade,
        "slide_count": len(slides),
        "roles_detected": sorted(roles),
        "missing_arc": missing_arc,
        "vague_title_slides": vague_title_slides,
        "overloaded_slides": overloaded_slides,
        "finding_count": len(findings),
        "findings": findings,
    }


def check_pacing_budget(
    slides: list[dict[str, Any]],
    target_minutes: float = 15.0,
) -> dict[str, Any]:
    """Evaluate per-slide speaking time against total presentation budget."""
    if not isinstance(slides, list) or not slides:
        raise ValueError("slides must be a non-empty list")
    if target_minutes <= 0:
        raise ValueError("target_minutes must be positive")

    default_each = target_minutes / len(slides)
    allocations: list[dict[str, Any]] = []
    total_alloc = 0.0
    warnings: list[str] = []

    for idx, sl in enumerate(slides, start=1):
        mins = float(sl.get("minutes", default_each))
        if mins <= 0:
            raise ValueError(f"Slide {idx} minutes must be positive")
        total_alloc += mins
        flag = "ok"
        if mins < 0.5:
            flag = "too_fast"
            warnings.append(f"Slide {idx} ({mins:.1f}m) may feel rushed.")
        elif mins > 4.0:
            flag = "too_long"
            warnings.append(f"Slide {idx} ({mins:.1f}m) exceeds 4m; consider splitting.")
        allocations.append({"slide": idx, "title": str(sl.get("title", "")), "minutes": round(mins, 2), "status": flag})

    delta = round(total_alloc - target_minutes, 2)
    pace_status = "on_budget" if abs(delta) <= target_minutes * 0.1 else ("over_budget" if delta > 0 else "under_budget")
    return {
        "target_minutes": target_minutes,
        "total_minutes": round(total_alloc, 2),
        "delta_minutes": delta,
        "pace_status": pace_status,
        "recommended_avg_minutes": round(default_each, 2),
        "warnings": warnings,
        "slides": allocations,
    }


def generate_scqa_outline(
    preset: str = "board_update",
    target_minutes: float = 15.0,
) -> dict[str, Any]:
    """Generate a structured SCQA executive deck outline preset."""
    if preset not in _PRESETS:
        raise ValueError(f"Unsupported preset: {preset}")
    if target_minutes <= 0:
        raise ValueError("target_minutes must be positive")
    raw_slides = _PRESETS[preset]
    per_slide = round(target_minutes / len(raw_slides), 1)
    slides = [dict(s, minutes=per_slide) for s in raw_slides]
    return {"preset": preset, "slide_count": len(slides), "target_minutes": target_minutes, "slides": slides}


def render_outline_review_markdown(
    slides: list[dict[str, Any]],
    target_minutes: float = 15.0,
    title: str = "Executive Deck Storyline QA",
) -> dict[str, Any]:
    """Render the storyline QA scorecard and pacing review as Markdown."""
    audit = audit_slide_outline(slides)
    pacing = check_pacing_budget(slides, target_minutes=target_minutes)
    lines = [
        f"# {title}",
        "",
        f"- **Score:** `{audit['score']}/100` (Grade **{audit['grade']}**)",
        f"- **Pacing:** `{pacing['total_minutes']}m / {pacing['target_minutes']}m` (`{pacing['pace_status']}`)",
        "",
        "| # | Title | Minutes | Status |",
        "| ---: | --- | ---: | --- |",
    ]
    for sl in pacing["slides"]:
        lines.append(f"| {sl['slide']} | {sl['title'].replace('|', '/')} | {sl['minutes']:.1f}m | `{sl['status']}` |")
    if audit["findings"]:
        lines.extend(["", "## Findings", ""])
        for f in audit["findings"]:
            lines.append(f"- **[{f['severity'].upper()}]** Slide {f['slide']} `{f['code']}`: {f['message']}")
    return {"score": audit["score"], "grade": audit["grade"], "markdown": "\n".join(lines)}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations by name."""
    args = arguments or {}
    if name == "audit_slide_outline":
        return audit_slide_outline(
            slides=args.get("slides", []),
            max_bullets_per_slide=int(args.get("max_bullets_per_slide", 5)),
            max_slides=int(args.get("max_slides", 15)),
        )
    if name == "check_pacing_budget":
        return check_pacing_budget(slides=args.get("slides", []), target_minutes=float(args.get("target_minutes", 15.0)))
    if name == "generate_scqa_outline":
        return generate_scqa_outline(preset=args.get("preset", "board_update"), target_minutes=float(args.get("target_minutes", 15.0)))
    if name == "render_outline_review_markdown":
        return render_outline_review_markdown(
            slides=args.get("slides", []),
            target_minutes=float(args.get("target_minutes", 15.0)),
            title=args.get("title", "Executive Deck Storyline QA"),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="Executive Presentation Storyline & Arc QA CLI")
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
