"""Bilingual JD Skill-Gap & Keyword Matcher (双语岗位需求与能力匹配度分析器).

Pure Python 3.12 standard-library plugin providing:
- Bilingual EN/ZH skill extraction with synonym normalization
- Weighted must-have vs nice-to-have resume-to-JD matching
- Prioritized skill-gap study checklist generation
- Concise bilingual Markdown match report rendering
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-resume-jd-matcher"

_SKILL_SYNONYMS: dict[str, tuple[str, ...]] = {
    "Python": ("python", "py3", "python3"),
    "TypeScript": ("typescript", "ts"),
    "JavaScript": ("javascript", "js", "ecmascript"),
    "Go": ("golang", "go语言"),
    "Rust": ("rust",),
    "Java": ("java",),
    "SQL": ("sql", "数据库查询"),
    "PostgreSQL": ("postgresql", "postgres", "pg"),
    "MySQL": ("mysql",),
    "Redis": ("redis", "缓存"),
    "Docker": ("docker", "容器化", "容器"),
    "Kubernetes": ("kubernetes", "k8s", "容器编排"),
    "Linux": ("linux", "unix"),
    "Git": ("git", "版本控制"),
    "CI/CD": ("ci/cd", "cicd", "持续集成", "持续交付"),
    "GraphQL": ("graphql",),
    "REST API": ("rest api", "restful", "接口设计"),
    "gRPC": ("grpc", "protobuf"),
    "React": ("react", "reactjs"),
    "Vue": ("vue", "vuejs"),
    "FastAPI": ("fastapi",),
    "Django": ("django",),
    "Observability": ("observability", "opentelemetry", "prometheus", "grafana", "可观测性", "监控"),
    "Security": ("security", "oauth", "rbac", "安全", "鉴权"),
    "System Design": ("system design", "distributed systems", "架构设计", "分布式"),
    "Machine Learning": ("machine learning", "ml", "机器学习"),
    "NLP": ("nlp", "自然语言处理"),
    "LLM": ("llm", "large language model", "大模型", "rag"),
    "Testing": ("pytest", "unit test", "testing", "单元测试", "自动化测试"),
    "Cloud Architecture": ("cloud", "serverless", "云原生", "云架构"),
    "Terraform": ("terraform", "iac", "基础设施即代码"),
    "Kafka": ("kafka", "消息队列"),
    "English": ("english", "bilingual", "英文", "英语", "双语"),
}

_SYN_TO_CANON: dict[str, str] = {}
for _canon, _syns in _SKILL_SYNONYMS.items():
    _SYN_TO_CANON[_canon.lower()] = _canon
    for _syn in _syns:
        _SYN_TO_CANON[_syn.lower()] = _canon

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "extract_skills",
        "description": "Extract canonical bilingual EN/ZH skills from freeform text.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "custom_skills": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["text"],
        },
    },
    {
        "name": "match_resume_to_jd",
        "description": "Match resume text/skills against must-have and nice-to-have JD requirements.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "resume_text": {"type": "string"},
                "must_have": {"type": "array", "items": {"type": "string"}},
                "nice_to_have": {"type": "array", "items": {"type": "string"}},
                "must_weight": {"type": "number", "default": 0.7},
            },
            "required": ["resume_text", "must_have"],
        },
    },
    {
        "name": "build_gap_study_plan",
        "description": "Generate a prioritized skill-gap study checklist for missing requirements.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "resume_text": {"type": "string"},
                "must_have": {"type": "array", "items": {"type": "string"}},
                "nice_to_have": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["resume_text", "must_have"],
        },
    },
    {
        "name": "render_match_report_markdown",
        "description": "Render a bilingual Markdown resume-to-JD matching report and study checklist.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "resume_text": {"type": "string"},
                "must_have": {"type": "array", "items": {"type": "string"}},
                "nice_to_have": {"type": "array", "items": {"type": "string"}},
                "role_title": {"type": "string", "default": "Target Role"},
            },
            "required": ["resume_text", "must_have"],
        },
    },
]


def _term_found(text_low: str, term: str) -> bool:
    t = term.strip().lower()
    if not t:
        return False
    is_ascii = all(ord(c) < 128 for c in t)
    if is_ascii and re.fullmatch(r"[a-z0-9]+", t):
        return bool(re.search(r"\b" + re.escape(t) + r"\b", text_low))
    return t in text_low


def _canonicalize(skill: str) -> str:
    s = skill.strip()
    return _SYN_TO_CANON.get(s.lower(), s)


def _skill_matches_text(text_low: str, skill: str) -> bool:
    canon = _canonicalize(skill)
    candidates = [skill, canon]
    if canon in _SKILL_SYNONYMS:
        candidates.extend(_SKILL_SYNONYMS[canon])
    return any(_term_found(text_low, cand) for cand in candidates)


def extract_skills(text: str, custom_skills: list[str] | None = None) -> dict[str, Any]:
    """Extract canonical skills from bilingual EN/ZH text."""
    if not isinstance(text, str):
        raise ValueError("text must be a string")
    text_low = text.lower()
    found: list[str] = []

    for canon, syns in _SKILL_SYNONYMS.items():
        if _term_found(text_low, canon) or any(_term_found(text_low, s) for s in syns):
            found.append(canon)
    for extra in custom_skills or []:
        name = str(extra).strip()
        if name and _term_found(text_low, name) and name not in found:
            found.append(name)

    return {"skill_count": len(found), "skills": sorted(found)}


def match_resume_to_jd(
    resume_text: str,
    must_have: list[str],
    nice_to_have: list[str] | None = None,
    must_weight: float = 0.7,
) -> dict[str, Any]:
    """Score resume skills against weighted must-have and nice-to-have JD items."""
    if not isinstance(resume_text, str):
        raise ValueError("resume_text must be a string")
    if not must_have:
        raise ValueError("must_have must be non-empty")
    if not (0.0 <= must_weight <= 1.0):
        raise ValueError("must_weight must be between 0.0 and 1.0")

    nice_list = list(nice_to_have or [])
    text_low = resume_text.lower()

    must_matched: list[str] = []
    must_missing: list[str] = []
    for req in must_have:
        if _skill_matches_text(text_low, req):
            must_matched.append(req)
        else:
            must_missing.append(req)

    nice_matched: list[str] = []
    nice_missing: list[str] = []
    for req in nice_list:
        if _skill_matches_text(text_low, req):
            nice_matched.append(req)
        else:
            nice_missing.append(req)

    must_ratio = len(must_matched) / len(must_have)
    if nice_list:
        nice_ratio = len(nice_matched) / len(nice_list)
        overall = (must_ratio * must_weight) + (nice_ratio * (1.0 - must_weight))
    else:
        nice_ratio = 1.0
        overall = must_ratio

    overall_pct = round(overall * 100.0, 1)
    must_pct = round(must_ratio * 100.0, 1)
    nice_pct = round(nice_ratio * 100.0, 1) if nice_list else 100.0

    if must_pct >= 90 and overall_pct >= 80:
        band = "strong_fit"
    elif must_pct >= 70 and overall_pct >= 65:
        band = "good_fit"
    elif must_pct >= 40:
        band = "partial_fit"
    else:
        band = "gap"

    return {
        "overall_score_pct": overall_pct,
        "must_have_pct": must_pct,
        "nice_to_have_pct": nice_pct,
        "fit_band": band,
        "must_matched": must_matched,
        "must_missing": must_missing,
        "nice_matched": nice_matched,
        "nice_missing": nice_missing,
        "extracted_skills": extract_skills(resume_text)["skills"],
    }


def build_gap_study_plan(
    resume_text: str,
    must_have: list[str],
    nice_to_have: list[str] | None = None,
) -> dict[str, Any]:
    """Generate a prioritized gap-closure study checklist for missing JD skills."""
    match = match_resume_to_jd(resume_text, must_have=must_have, nice_to_have=nice_to_have)
    tasks: list[dict[str, Any]] = []
    for skill in match["must_missing"]:
        tasks.append(
            {
                "skill": skill,
                "priority": "P0",
                "category": "must_have",
                "action": f"Build a hands-on sample project demonstrating '{skill}' and quantify outcomes in your resume.",
                "estimated_hours": 12,
            }
        )
    for skill in match["nice_missing"]:
        tasks.append(
            {
                "skill": skill,
                "priority": "P1",
                "category": "nice_to_have",
                "action": f"Review core concepts of '{skill}' and add relevant exposure or coursework notes.",
                "estimated_hours": 6,
            }
        )
    total_hours = sum(int(t["estimated_hours"]) for t in tasks)
    return {
        "overall_score_pct": match["overall_score_pct"],
        "gap_count": len(tasks),
        "estimated_total_hours": total_hours,
        "tasks": tasks,
    }


def render_match_report_markdown(
    resume_text: str,
    must_have: list[str],
    nice_to_have: list[str] | None = None,
    role_title: str = "Target Role",
) -> dict[str, Any]:
    """Render a bilingual Markdown resume-to-JD match report and gap checklist."""
    match = match_resume_to_jd(resume_text, must_have=must_have, nice_to_have=nice_to_have)
    plan = build_gap_study_plan(resume_text, must_have=must_have, nice_to_have=nice_to_have)
    lines = [
        f"# Match Report: {role_title}",
        "",
        f"- **Overall Score / 综合匹配度:** `{match['overall_score_pct']}%` (`{match['fit_band'].upper()}`)",
        f"- **Must-Have / 必备项:** `{match['must_have_pct']}%` ({len(match['must_matched'])}/{len(must_have)})",
        f"- **Nice-to-Have / 加分项:** `{match['nice_to_have_pct']}%`",
        "",
        "## Matched Skills / 已匹配技能",
        "",
        "- Must-Have: " + (", ".join(f"`{s}`" for s in match["must_matched"]) or "-"),
        "- Nice-to-Have: " + (", ".join(f"`{s}`" for s in match["nice_matched"]) or "-"),
    ]
    if plan["tasks"]:
        lines.extend(["", f"## Gap Study Plan / 技能缺口清单 (~{plan['estimated_total_hours']}h)", ""])
        for t in plan["tasks"]:
            lines.append(f"- [ ] **[{t['priority']}]** `{t['skill']}` ({t['estimated_hours']}h) — {t['action']}")
    return {
        "overall_score_pct": match["overall_score_pct"],
        "fit_band": match["fit_band"],
        "markdown": "\n".join(lines),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations by name."""
    args = arguments or {}
    if name == "extract_skills":
        return extract_skills(text=args.get("text", ""), custom_skills=args.get("custom_skills"))
    if name == "match_resume_to_jd":
        return match_resume_to_jd(
            resume_text=args.get("resume_text", ""),
            must_have=args.get("must_have", []),
            nice_to_have=args.get("nice_to_have"),
            must_weight=float(args.get("must_weight", 0.7)),
        )
    if name == "build_gap_study_plan":
        return build_gap_study_plan(
            resume_text=args.get("resume_text", ""),
            must_have=args.get("must_have", []),
            nice_to_have=args.get("nice_to_have"),
        )
    if name == "render_match_report_markdown":
        return render_match_report_markdown(
            resume_text=args.get("resume_text", ""),
            must_have=args.get("must_have", []),
            nice_to_have=args.get("nice_to_have"),
            role_title=args.get("role_title", "Target Role"),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="Bilingual JD Skill-Gap & Keyword Matcher CLI")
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
