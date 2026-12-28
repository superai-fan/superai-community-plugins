"""Pure-Python stdlib engine for the SuperAI Exam & Resume Coach Skill."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-exam-resume-skill"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "rewrite_star_bullet",
        "description": "Audit a resume bullet and structure it into STAR format with strength scoring.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "bullet": {"type": "string"},
                "situation": {"type": "string"},
                "task": {"type": "string"},
                "action": {"type": "string"},
                "result": {"type": "string"},
                "language": {"type": "string", "enum": ["en", "zh"]},
            },
            "required": ["bullet"],
        },
    },
    {
        "name": "plan_study_schedule",
        "description": "Build a balanced multi-day exam study schedule weighted by subject priority.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "subjects": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "name": {"type": "string"},
                            "weight": {"type": "number"},
                        },
                        "required": ["name", "weight"],
                    },
                },
                "days": {"type": "integer"},
                "hours_per_day": {"type": "number"},
                "include_mock": {"type": "boolean"},
            },
            "required": ["subjects"],
        },
    },
    {
        "name": "score_essay_rubric",
        "description": "Score an essay across word count, thesis, structure, evidence, and language (0-100).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "essay": {"type": "string"},
                "target_words": {"type": "integer"},
            },
            "required": ["essay"],
        },
    },
    {
        "name": "match_keywords",
        "description": "Match resume text against target job/program descriptions or explicit keyword lists.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "resume_text": {"type": "string"},
                "target_text": {"type": "string"},
                "target_keywords": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["resume_text"],
        },
    },
]

_WEAK_VERBS_EN = (
    "responsible for", "helped", "assisted with", "worked on", "participated in",
    "in charge of", "involved in", "did ", "made ",
)
_WEAK_VERBS_ZH = ("负责了", "参与了", "协助完成", "做了", "帮忙", "主要负责")
_STRONG_VERBS_EN = (
    "built", "designed", "led", "launched", "reduced", "increased", "automated",
    "engineered", "optimized", "delivered", "spearheaded", "architected", "streamlined",
)
_STRONG_VERBS_ZH = ("主导", "设计", "搭建", "优化", "降低", "提升", "落地", "重构", "推动", "实现")
_METRIC_RE = re.compile(r"\d+(?:\.\d+)?\s*(?:%|x|倍|ms|s|小时|天|万|亿|k|m|\+)?", re.IGNORECASE)
_TRANSITION_RE = re.compile(
    r"\b(?:firstly|secondly|however|therefore|moreover|consequently|finally|in summary|for example)\b"
    r"|首先|其次|此外|然而|因此|综上|例如|不仅|同时|总而言之",
    re.IGNORECASE,
)
_CJK_RE = re.compile(r"[\u4e00-\u9fff]")
_TOKEN_RE = re.compile(r"[A-Za-z][A-Za-z0-9+#.-]{1,}|[\u4e00-\u9fff]{2,}")
_STOPWORDS = frozenset({
    "the", "and", "for", "with", "that", "from", "this", "will", "have", "are",
    "been", "all", "any", "not", "can", "into", "your", "our", "must", "skills",
    "experience", "ability", "strong", "work", "team", "role", "ability",
    "具备", "负责", "能力", "工作", "熟悉", "经验", "以上", "相关", "良好", "优先",
})


def rewrite_star_bullet(
    bullet: str,
    situation: str = "",
    task: str = "",
    action: str = "",
    result: str = "",
    language: str = "en",
) -> dict[str, Any]:
    """Analyze a resume bullet and generate a structured STAR draft."""
    raw = str(bullet).strip()
    if not raw:
        raise ValueError("bullet must be a non-empty string")
    lang = str(language).strip().lower()
    if lang not in {"en", "zh"}:
        raise ValueError("language must be 'en' or 'zh'")

    lowered = raw.lower()
    weak_list = _WEAK_VERBS_ZH if lang == "zh" else _WEAK_VERBS_EN
    strong_list = _STRONG_VERBS_ZH if lang == "zh" else _STRONG_VERBS_EN

    weak_hits = [w.strip() for w in weak_list if w in lowered]
    strong_hits = [s for s in strong_list if s in lowered]
    has_metric = bool(_METRIC_RE.search(raw)) or bool(_METRIC_RE.search(result))

    score = 45
    tips: list[str] = []
    if weak_hits:
        score -= min(20, 10 * len(weak_hits))
        tips.append(f"Replace passive wording ({', '.join(weak_hits)}) with direct action verbs.")
    if strong_hits:
        score += 20
    else:
        tips.append("Start with a strong action verb (e.g., led, built, reduced / 主导, 优化, 搭建).")
    if has_metric:
        score += 25
    else:
        tips.append("Add a verified metric (%, time saved, revenue, volume, or rank).")
    if 60 <= len(raw) <= 220 or (lang == "zh" and 25 <= len(raw) <= 120):
        score += 10
    else:
        tips.append("Keep bullets concise yet specific (1–2 readable lines).")
    score = max(0, min(100, score))

    s_part = situation.strip() or ("在关键项目阶段" if lang == "zh" else "In a cross-functional initiative")
    t_part = task.strip() or ("面对明确的目标约束" if lang == "zh" else "tasked with improving core outcomes")
    a_part = action.strip() or raw
    r_part = result.strip() or (
        "实现 [X%] 的可量化提升（请替换为真实数据）。"
        if lang == "zh"
        else "delivering [X%] measurable improvement (replace with verified metric)."
    )

    if lang == "zh":
        rewritten = f"{s_part}，{t_part}；通过{a_part}，最终{r_part}"
    else:
        rewritten = f"{s_part}, {t_part}; executed {a_part}, {r_part}"

    return {
        "original": raw,
        "language": lang,
        "strength_score": score,
        "has_metric": has_metric,
        "weak_verbs_found": weak_hits,
        "strong_verbs_found": strong_hits,
        "star": {"situation": s_part, "task": t_part, "action": a_part, "result": r_part},
        "rewritten_bullet": rewritten,
        "tips": tips,
    }


def plan_study_schedule(
    subjects: list[dict[str, Any]],
    days: int = 7,
    hours_per_day: float = 4.0,
    include_mock: bool = True,
) -> dict[str, Any]:
    """Generate a balanced multi-day exam study plan weighted by subject."""
    if not isinstance(subjects, list) or not subjects:
        raise ValueError("subjects must be a non-empty list")
    n_days = int(days)
    hpd = float(hours_per_day)
    if not (1 <= n_days <= 30):
        raise ValueError("days must be between 1 and 30")
    if not (0.5 <= hpd <= 16.0):
        raise ValueError("hours_per_day must be between 0.5 and 16.0")

    cleaned: list[tuple[str, float]] = []
    for idx, item in enumerate(subjects):
        if not isinstance(item, dict):
            raise ValueError(f"subjects[{idx}] must be an object")
        name = str(item.get("name", "")).strip()
        weight = float(item.get("weight", 0))
        if not name or weight <= 0:
            raise ValueError(f"subjects[{idx}] requires non-empty name and positive weight")
        cleaned.append((name, weight))

    total_weight = sum(w for _, w in cleaned)
    total_hours = round(n_days * hpd, 2)
    allocations = [
        {"subject": name, "weight_pct": round((w / total_weight) * 100.0, 1), "total_hours": round(total_hours * (w / total_weight), 2)}
        for name, w in cleaned
    ]

    schedule: list[dict[str, Any]] = []
    for day in range(1, n_days + 1):
        blocks: list[dict[str, Any]] = []
        if include_mock and n_days >= 4 and day == n_days:
            mock_hrs = round(hpd * 0.65, 2)
            review_hrs = round(hpd - mock_hrs, 2)
            blocks.append({"focus": "Timed Mock Exam", "hours": mock_hrs, "type": "mock"})
            blocks.append({"focus": "Error Log & Weak-Spot Review", "hours": review_hrs, "type": "review"})
        else:
            remaining = hpd
            review_hrs = round(min(0.75, hpd * 0.2), 2)
            study_budget = round(remaining - review_hrs, 2)
            primary_idx = (day - 1) % len(cleaned)
            secondary_idx = day % len(cleaned) if len(cleaned) > 1 else primary_idx
            if primary_idx == secondary_idx:
                blocks.append({"focus": cleaned[primary_idx][0], "hours": study_budget, "type": "deep_study"})
            else:
                p_hrs = round(study_budget * 0.65, 2)
                s_hrs = round(study_budget - p_hrs, 2)
                blocks.append({"focus": cleaned[primary_idx][0], "hours": p_hrs, "type": "deep_study"})
                blocks.append({"focus": cleaned[secondary_idx][0], "hours": s_hrs, "type": "practice"})
            blocks.append({"focus": "Spaced Recall & Notes Review", "hours": review_hrs, "type": "review"})
        schedule.append({"day": day, "total_hours": hpd, "blocks": blocks})

    return {
        "days": n_days,
        "hours_per_day": hpd,
        "total_hours": total_hours,
        "subject_allocations": allocations,
        "schedule": schedule,
    }


def _count_units(text: str) -> int:
    cjk_chars = len(_CJK_RE.findall(text))
    non_cjk = _CJK_RE.sub(" ", text)
    en_words = len(re.findall(r"[A-Za-z0-9'-]+", non_cjk))
    return cjk_chars + en_words


def score_essay_rubric(essay: str, target_words: int = 500) -> dict[str, Any]:
    """Score an essay on a 5-dimension 0-100 rubric."""
    raw = str(essay).strip()
    if not raw:
        raise ValueError("essay must be a non-empty string")
    target = max(50, int(target_words))

    units = _count_units(raw)
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", raw) if p.strip()]
    if len(paragraphs) == 1 and "\n" in raw:
        paragraphs = [p.strip() for p in raw.splitlines() if p.strip()]
    transitions = _TRANSITION_RE.findall(raw)
    metrics = _METRIC_RE.findall(raw)
    tokens = [t.lower() for t in _TOKEN_RE.findall(raw)]
    ttr = len(set(tokens)) / len(tokens) if tokens else 0.0

    tips: list[str] = []
    # Word count (20)
    ratio = units / target
    if 0.85 <= ratio <= 1.2:
        wc_score = 20
    elif 0.6 <= ratio < 0.85 or 1.2 < ratio <= 1.4:
        wc_score = 14
        tips.append(f"Adjust length closer to target ({units} vs {target}).")
    else:
        wc_score = max(4, int(20 * min(ratio, 1.0)))
        tips.append(f"Length is far from target ({units} vs {target}); expand or tighten accordingly.")

    # Thesis & opening (20)
    opening = paragraphs[0] if paragraphs else raw
    thesis_score = 12
    if len(opening) >= 40:
        thesis_score += 4
    if re.search(r"\b(?:believe|argue|demonstrate|goal|purpose|thesis|because|should)\b|认为|应当|必须|核心在于|旨在|意义在于", opening, re.IGNORECASE):
        thesis_score += 4
    else:
        tips.append("State a clear central thesis or objective in the opening paragraph.")

    # Structure (25)
    struct_score = 8
    if 3 <= len(paragraphs) <= 7:
        struct_score += 10
    elif len(paragraphs) >= 2:
        struct_score += 5
    else:
        tips.append("Break the essay into clear introduction, body, and conclusion paragraphs.")
    struct_score += min(7, len(transitions) * 2 + (1 if transitions else 0))
    if not transitions:
        tips.append("Add transition signposts (e.g., However, Therefore / 首先, 因此).")

    # Evidence (20)
    ev_score = 6 + min(10, len(metrics) * 4)
    if re.search(r"\b(?:for example|case|survey|data|study|result)\b|例如|数据显示|案例|实践证明", raw, re.IGNORECASE):
        ev_score = min(20, ev_score + 4)
    else:
        tips.append("Ground arguments with concrete examples, case references, or data points.")

    # Language variety (15)
    if ttr >= 0.65:
        lang_score = 15
    elif ttr >= 0.45:
        lang_score = 11
    else:
        lang_score = 6
        tips.append("Reduce repeated words to improve lexical variety.")

    total = wc_score + thesis_score + struct_score + ev_score + lang_score
    tier = "A" if total >= 85 else "B" if total >= 70 else "C" if total >= 55 else "D"
    return {
        "unit_count": units,
        "target_words": target,
        "paragraph_count": len(paragraphs),
        "lexical_diversity": round(ttr, 3),
        "score": total,
        "tier": tier,
        "breakdown": {
            "word_count": wc_score,
            "thesis": thesis_score,
            "structure": struct_score,
            "evidence": ev_score,
            "language": lang_score,
        },
        "tips": tips,
    }


def match_keywords(
    resume_text: str,
    target_text: str = "",
    target_keywords: list[str] | None = None,
) -> dict[str, Any]:
    """Compare resume text against explicit keywords or extracted JD terms."""
    resume = str(resume_text).strip()
    if not resume:
        raise ValueError("resume_text must be a non-empty string")
    keywords: list[str] = []
    if isinstance(target_keywords, list) and target_keywords:
        keywords = [str(k).strip() for k in target_keywords if str(k).strip()]
    elif str(target_text).strip():
        seen: set[str] = set()
        for tok in _TOKEN_RE.findall(str(target_text)):
            norm = tok.lower()
            if norm in _STOPWORDS or norm in seen:
                continue
            seen.add(norm)
            keywords.append(tok)
            if len(keywords) >= 20:
                break
    else:
        raise ValueError("Provide either target_keywords or target_text")

    resume_lower = resume.lower()
    matched: list[str] = []
    missing: list[str] = []
    for kw in keywords:
        if kw.lower() in resume_lower:
            matched.append(kw)
        else:
            missing.append(kw)
    pct = round((len(matched) / len(keywords)) * 100.0, 2) if keywords else 0.0
    return {
        "total_keywords": len(keywords),
        "matched_count": len(matched),
        "match_pct": pct,
        "matched_keywords": matched,
        "missing_keywords": missing,
        "advice": (
            "Strong keyword alignment."
            if pct >= 80
            else "Weave genuinely applicable missing keywords into project and skill bullets."
        ),
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP/DSH tool calls with a uniform response envelope."""
    args = arguments if arguments is not None else {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be a JSON object"}
    try:
        if tool_name == "rewrite_star_bullet":
            return {
                "ok": True,
                "result": rewrite_star_bullet(
                    bullet=args["bullet"],
                    situation=args.get("situation", ""),
                    task=args.get("task", ""),
                    action=args.get("action", ""),
                    result=args.get("result", ""),
                    language=args.get("language", "en"),
                ),
            }
        if tool_name == "plan_study_schedule":
            return {
                "ok": True,
                "result": plan_study_schedule(
                    subjects=args["subjects"],
                    days=args.get("days", 7),
                    hours_per_day=args.get("hours_per_day", 4.0),
                    include_mock=args.get("include_mock", True),
                ),
            }
        if tool_name == "score_essay_rubric":
            return {
                "ok": True,
                "result": score_essay_rubric(
                    essay=args["essay"],
                    target_words=args.get("target_words", 500),
                ),
            }
        if tool_name == "match_keywords":
            return {
                "ok": True,
                "result": match_keywords(
                    resume_text=args["resume_text"],
                    target_text=args.get("target_text", ""),
                    target_keywords=args.get("target_keywords"),
                ),
            }
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except KeyError as exc:
        return {"ok": False, "error": f"Missing required argument: {exc.args[0]}"}
    except (TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="SuperAI Exam & Resume Coach Skill CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available tool schemas")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Specify --list-tools or --tool <name>")
    try:
        arguments = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON for --args: {exc}"}, ensure_ascii=False))
        return 1

    response = handle_tool(parsed.tool, arguments)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
