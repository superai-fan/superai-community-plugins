"""JSON-Resume validator, ATS keyword-match scorer, and bilingual HTML/MD renderer.

Pure-Python 3.12 stdlib implementation for the SuperAI community plugin ecosystem.
"""

from __future__ import annotations

import argparse
from collections import Counter
import html
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-resume-ats-render"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "validate_resume",
        "description": "Validate JSON Resume structure, email/date fields, and compute completeness score (0-100).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "resume": {"type": "object", "description": "JSON Resume document."},
            },
            "required": ["resume"],
        },
    },
    {
        "name": "score_ats_match",
        "description": "Score ATS keyword match between a JSON Resume and a job description or keyword list.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "resume": {"type": "object"},
                "job_description": {"type": "string", "default": ""},
                "target_keywords": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["resume"],
        },
    },
    {
        "name": "render_resume",
        "description": "Render a JSON Resume into bilingual clean Markdown and print-ready self-contained HTML.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "resume": {"type": "object"},
                "lang": {"type": "string", "enum": ["en", "zh"], "default": "en"},
                "output_format": {"type": "string", "enum": ["both", "markdown", "html"], "default": "both"},
            },
            "required": ["resume"],
        },
    },
]

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_DATE_RE = re.compile(r"^\d{4}(?:-(?:0[1-9]|1[0-2])(?:-(?:0[1-9]|[12]\d|3[01]))?)?$")
_STOPWORDS = frozenset({
    "the", "and", "for", "with", "that", "this", "from", "are", "you", "will", "have", "has",
    "our", "your", "into", "about", "more", "than", "their", "them", "who", "all", "can",
    "not", "but", "was", "were", "been", "role", "team", "work", "experience", "years",
    "required", "preferred", "strong", "ability", "using", "build", "design",
})
_LABELS = {
    "en": {
        "summary": "Summary",
        "work": "Work Experience",
        "education": "Education",
        "skills": "Skills",
        "projects": "Projects",
        "present": "Present",
    },
    "zh": {
        "summary": "个人简介",
        "work": "工作经历",
        "education": "教育背景",
        "skills": "专业技能",
        "projects": "项目经历",
        "present": "至今",
    },
}


def _collect_text(obj: Any) -> str:
    if isinstance(obj, str):
        return obj
    if isinstance(obj, list):
        return " ".join(_collect_text(i) for i in obj)
    if isinstance(obj, dict):
        return " ".join(_collect_text(v) for v in obj.values())
    return ""


def _validate_resume(args: dict[str, Any]) -> dict[str, Any]:
    resume = args.get("resume")
    if not isinstance(resume, dict):
        raise ValueError("'resume' must be a JSON object")

    errors: list[str] = []
    warnings: list[str] = []
    score = 0

    basics = resume.get("basics")
    if not isinstance(basics, dict):
        errors.append("Missing required 'basics' object")
    else:
        if basics.get("name"):
            score += 15
        else:
            errors.append("basics.name is required")
        email = basics.get("email", "")
        if email and _EMAIL_RE.match(str(email)):
            score += 10
        elif email:
            errors.append(f"basics.email is invalid: {email!r}")
        else:
            warnings.append("basics.email is recommended for contactability")
        if basics.get("summary"):
            score += 10
        else:
            warnings.append("basics.summary is recommended")
        if basics.get("phone") or basics.get("location"):
            score += 5

    work = resume.get("work")
    if isinstance(work, list) and work:
        score += 25
        for idx, item in enumerate(work):
            if not isinstance(item, dict):
                errors.append(f"work[{idx}] must be an object")
                continue
            for df in ("startDate", "endDate"):
                dv = item.get(df)
                if dv and str(dv).lower() not in {"present", "current", "至今"} and not _DATE_RE.match(str(dv)):
                    errors.append(f"work[{idx}].{df} has invalid date format: {dv!r}")
            if not item.get("highlights"):
                warnings.append(f"work[{idx}] lacks bullet highlights")
    else:
        warnings.append("Add at least one entry in 'work'")

    edu = resume.get("education")
    if isinstance(edu, list) and edu:
        score += 15
    else:
        warnings.append("Add at least one entry in 'education'")

    skills = resume.get("skills")
    if isinstance(skills, list) and skills:
        score += 10
    else:
        warnings.append("Add 'skills' keywords for ATS parsing")

    projects = resume.get("projects")
    if isinstance(projects, list) and projects:
        score += 10

    return {
        "valid": len(errors) == 0,
        "completeness_score": min(100, score),
        "error_count": len(errors),
        "warning_count": len(warnings),
        "errors": errors,
        "warnings": warnings,
    }


def _extract_keywords(text: str) -> list[str]:
    tokens = re.findall(r"[A-Za-z][A-Za-z0-9+#.-]{1,}|[\u4e00-\u9fff]{2,}", text)
    counts = Counter(t.lower() for t in tokens if t.lower() not in _STOPWORDS and len(t) >= 2)
    return [kw for kw, _ in counts.most_common(25)]


def _score_ats_match(args: dict[str, Any]) -> dict[str, Any]:
    resume = args.get("resume")
    if not isinstance(resume, dict):
        raise ValueError("'resume' must be a JSON object")
    jd = str(args.get("job_description", "") or "")
    explicit = args.get("target_keywords")
    if explicit is not None:
        if not isinstance(explicit, list):
            raise ValueError("'target_keywords' must be a list of strings")
        keywords = [str(k).strip() for k in explicit if str(k).strip()]
    else:
        keywords = _extract_keywords(jd)

    if not keywords:
        raise ValueError("Provide either 'target_keywords' or a non-empty 'job_description'")

    full_text = _collect_text(resume).lower()
    skills_text = _collect_text(resume.get("skills", [])).lower()

    matched: list[dict[str, Any]] = []
    missing: list[str] = []
    seen_kw: set[str] = set()
    unique_keywords: list[str] = []
    for kw in keywords:
        norm = kw.lower()
        if norm not in seen_kw:
            seen_kw.add(norm)
            unique_keywords.append(kw)

    for kw in unique_keywords:
        pat = re.compile(re.escape(kw.lower()))
        cnt = len(pat.findall(full_text))
        if cnt > 0:
            matched.append({"keyword": kw, "count": cnt, "in_skills": kw.lower() in skills_text})
        else:
            missing.append(kw)

    match_rate = round(len(matched) / len(unique_keywords) * 100, 2)
    skills_bonus = min(10.0, sum(2.0 for m in matched if m["in_skills"]))
    return {
        "total_keywords": len(unique_keywords),
        "matched_count": len(matched),
        "missing_count": len(missing),
        "match_rate_pct": match_rate,
        "weighted_score": min(100.0, round(match_rate * 0.9 + skills_bonus, 2)),
        "matched": matched,
        "missing": missing,
    }


def _render_resume(args: dict[str, Any]) -> dict[str, Any]:
    resume = args.get("resume")
    if not isinstance(resume, dict):
        raise ValueError("'resume' must be a JSON object")
    lang = str(args.get("lang", "en"))
    if lang not in _LABELS:
        raise ValueError("'lang' must be 'en' or 'zh'")
    out_fmt = str(args.get("output_format", "both"))
    if out_fmt not in {"both", "markdown", "html"}:
        raise ValueError("'output_format' must be 'both', 'markdown', or 'html'")

    labels = _LABELS[lang]
    basics = resume.get("basics") or {}
    name = str(basics.get("name", "Candidate"))
    headline = str(basics.get("label", ""))
    contact_bits = [str(basics[k]) for k in ("email", "phone", "location") if basics.get(k)]

    md_lines: list[str] = [f"# {name}"]
    if headline:
        md_lines.append(f"**{headline}**")
    if contact_bits:
        md_lines.append(" | ".join(contact_bits))
    if basics.get("summary"):
        md_lines.extend(["", f"## {labels['summary']}", str(basics["summary"])])

    work = resume.get("work") or []
    if work:
        md_lines.extend(["", f"## {labels['work']}"])
        for w in work:
            role = f"{w.get('position', '')} @ {w.get('name', '')}".strip(" @")
            span = f"{w.get('startDate', '')} - {w.get('endDate') or labels['present']}"
            md_lines.append(f"### {role} ({span})")
            for hl in w.get("highlights") or []:
                md_lines.append(f"- {hl}")

    projects = resume.get("projects") or []
    if projects:
        md_lines.extend(["", f"## {labels['projects']}"])
        for p in projects:
            md_lines.append(f"### {p.get('name', 'Project')}")
            if p.get("description"):
                md_lines.append(str(p["description"]))

    edu = resume.get("education") or []
    if edu:
        md_lines.extend(["", f"## {labels['education']}"])
        for e in edu:
            deg = " - ".join(str(x) for x in (e.get("institution"), e.get("studyType"), e.get("area")) if x)
            md_lines.append(f"- **{deg}** ({e.get('startDate', '')} - {e.get('endDate', '')})")

    skills = resume.get("skills") or []
    if skills:
        md_lines.extend(["", f"## {labels['skills']}"])
        for s in skills:
            kws = ", ".join(str(k) for k in s.get("keywords") or [])
            md_lines.append(f"- **{s.get('name', 'Skills')}**: {kws}")

    md_text = "\n".join(md_lines)
    result: dict[str, Any] = {"lang": lang}
    if out_fmt in {"both", "markdown"}:
        result["markdown"] = md_text

    if out_fmt in {"both", "html"}:
        sec_html: list[str] = [
            f"<header><h1>{html.escape(name)}</h1>"
            + (f'<p class="headline">{html.escape(headline)}</p>' if headline else "")
            + (f'<p class="contact">{html.escape(" | ".join(contact_bits))}</p>' if contact_bits else "")
            + "</header>"
        ]
        if basics.get("summary"):
            sec_html.append(f"<section><h2>{html.escape(labels['summary'])}</h2><p>{html.escape(str(basics['summary']))}</p></section>")
        if work:
            items = []
            for w in work:
                role = f"{w.get('position', '')} @ {w.get('name', '')}".strip(" @")
                span = f"{w.get('startDate', '')} - {w.get('endDate') or labels['present']}"
                hls = "".join(f"<li>{html.escape(str(h))}</li>" for h in w.get("highlights") or [])
                items.append(f"<article><h3>{html.escape(role)} <span>{html.escape(span)}</span></h3><ul>{hls}</ul></article>")
            sec_html.append(f"<section><h2>{html.escape(labels['work'])}</h2>{''.join(items)}</section>")
        if projects:
            items = [
                f"<article><h3>{html.escape(str(p.get('name', 'Project')))}</h3><p>{html.escape(str(p.get('description', '')))}</p></article>"
                for p in projects
            ]
            sec_html.append(f"<section><h2>{html.escape(labels['projects'])}</h2>{''.join(items)}</section>")
        if edu:
            items = [
                f"<li><strong>{html.escape(' - '.join(str(x) for x in (e.get('institution'), e.get('studyType'), e.get('area')) if x))}</strong>"
                f" <span>({html.escape(str(e.get('startDate', '')))} - {html.escape(str(e.get('endDate', '')))})</span></li>"
                for e in edu
            ]
            sec_html.append(f"<section><h2>{html.escape(labels['education'])}</h2><ul>{''.join(items)}</ul></section>")
        if skills:
            items = [
                f"<li><strong>{html.escape(str(s.get('name', 'Skills')))}:</strong> "
                f"{html.escape(', '.join(str(k) for k in s.get('keywords') or []))}</li>"
                for s in skills
            ]
            sec_html.append(f"<section><h2>{html.escape(labels['skills'])}</h2><ul>{''.join(items)}</ul></section>")

        css = (
            "@page { size: A4; margin: 14mm; }\n"
            "body { font-family: system-ui, -apple-system, 'Segoe UI', 'PingFang SC', sans-serif; "
            "color: #111827; max-width: 780px; margin: 0 auto; padding: 20px; line-height: 1.5; }\n"
            "header { border-bottom: 2px solid #1f2937; padding-bottom: 10px; margin-bottom: 16px; }\n"
            "h1 { margin: 0; font-size: 26px; } .headline { margin: 4px 0; color: #374151; font-weight: 600; }\n"
            ".contact { margin: 4px 0 0; font-size: 13px; color: #4b5563; }\n"
            "h2 { font-size: 16px; border-bottom: 1px solid #d1d5db; padding-bottom: 3px; margin: 16px 0 8px; }\n"
            "h3 { font-size: 14px; margin: 8px 0 4px; display: flex; justify-content: space-between; }\n"
            "h3 span { font-weight: 400; color: #4b5563; font-size: 13px; }\n"
            "ul { margin: 4px 0 8px; padding-left: 18px; } li { margin-bottom: 3px; }\n"
            "@media print { body { max-width: none; padding: 0; } }"
        )
        result["self_contained"] = True
        result["html"] = (
            f'<!DOCTYPE html>\n<html lang="{lang}">\n<head>\n<meta charset="utf-8">\n'
            f"<title>{html.escape(name)}</title>\n<style>\n{css}\n</style>\n</head>\n<body>\n"
            + "\n".join(sec_html)
            + "\n</body>\n</html>\n"
        )
    return result


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call and return a structured ok/result or ok/error envelope."""
    args = arguments if isinstance(arguments, dict) else {}
    dispatch = {
        "validate_resume": _validate_resume,
        "score_ats_match": _score_ats_match,
        "render_resume": _render_resume,
    }
    handler = dispatch.get(tool_name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    try:
        return {"ok": True, "result": handler(args)}
    except (ValueError, TypeError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="SuperAI resume-ats-render plugin CLI")
    parser.add_argument("--list-tools", action="store_true")
    parser.add_argument("--tool", type=str)
    parser.add_argument("--args", type=str, default="{}")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        print(json.dumps({"ok": False, "error": "Specify --list-tools or --tool"}, ensure_ascii=False))
        return 1
    try:
        args_obj = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON for --args: {exc}"}, ensure_ascii=False))
        return 1
    response = handle_tool(parsed.tool, args_obj)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
