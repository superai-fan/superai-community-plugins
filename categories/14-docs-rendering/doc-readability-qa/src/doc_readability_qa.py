"""Bilingual Tech-Doc Readability & Style QA (中英技术文档可读性与风格质检器).

Pure Python 3.12 standard-library plugin providing:
- English Flesch Reading Ease & Flesch-Kincaid Grade Level estimation
- CJK sentence-length mean, standard deviation, and long-sentence auditing
- Passive voice, jargon/filler density, unlabeled code fences, and heading-jump linting
- Composite 0-100 quality scoring and Markdown QA report rendering
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-doc-readability-qa"

_JARGON_FILLER = (
    "synergy", "leverage", "utilize", "paradigm", "holistic", "seamlessly",
    "basically", "actually", "literally", "simply", "obviously", "just",
    "赋能", "抓手", "闭环", "拉通", "对齐一下", "沉淀下来", "颗粒度",
)

_PASSIVE_PAT = r"\b(?:is|are|was|were|be|been|being)\s+(?:[a-z]+ly\s+)?([a-z]{3,}(?:ed|en|wn|pt|lt))\b"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_readability_metrics",
        "description": "Compute English Flesch/FK scores and CJK sentence-length variance metrics.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
            },
            "required": ["markdown"],
        },
    },
    {
        "name": "lint_tech_doc_style",
        "description": "Lint passive voice, jargon density, unlabeled code fences, and heading balance.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
                "max_en_sentence_words": {"type": "integer", "default": 28},
                "max_zh_sentence_chars": {"type": "integer", "default": 55},
                "max_paragraph_lines": {"type": "integer", "default": 6},
            },
            "required": ["markdown"],
        },
    },
    {
        "name": "score_doc_quality",
        "description": "Compute a 0-100 composite quality score, letter grade, and recommendations.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
            },
            "required": ["markdown"],
        },
    },
    {
        "name": "render_qa_report_markdown",
        "description": "Render a concise Markdown readability and style QA report.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
                "title": {"type": "string", "default": "Documentation Readability QA Report"},
            },
            "required": ["markdown"],
        },
    },
]


def _strip_code_and_frontmatter(markdown: str) -> str:
    text = markdown.replace("\r\n", "\n").lstrip("\ufeff")
    if text.startswith("---\n"):
        end = text.find("\n---", 4)
        if end != -1:
            text = text[end + 4 :]
    text = re.sub(r"```.*?```", " ", text, flags=re.DOTALL)
    text = re.sub(r"~~~.*?~~~", " ", text, flags=re.DOTALL)
    text = re.sub(r"`[^`]+`", " code ", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    return text


def _count_syllables(word: str) -> int:
    w = re.sub(r"[^a-z]", "", word.lower())
    if not w:
        return 0
    if len(w) <= 3:
        return 1
    w = re.sub(r"(?:[^laeiouy]es|ed|[^laeiouy]e)$", "", w)
    w = re.sub(r"^y", "", w)
    groups = re.findall(r"[aeiouy]{1,2}", w)
    return max(1, len(groups))


def compute_readability_metrics(markdown: str) -> dict[str, Any]:
    """Compute EN Flesch/FK readability scores and CJK sentence-length statistics."""
    if not isinstance(markdown, str):
        raise ValueError("markdown must be a string")

    prose = _strip_code_and_frontmatter(markdown)
    prose_lines = [ln.strip() for ln in prose.splitlines() if ln.strip() and not ln.strip().startswith("#")]
    prose_body = "\n".join(prose_lines)

    # English metrics
    en_only = re.sub(r"[\u4e00-\u9fff]+", " ", prose_body)
    en_words = re.findall(r"[A-Za-z]+(?:'[A-Za-z]+)?", en_only)
    en_sentences = [s.strip() for s in re.split(r"[.!?]+", en_only) if re.search(r"[A-Za-z]", s)]
    word_cnt = len(en_words)
    sent_cnt = len(en_sentences)
    syl_cnt = sum(_count_syllables(w) for w in en_words)

    if word_cnt > 0 and sent_cnt > 0:
        wps = word_cnt / sent_cnt
        spw = syl_cnt / word_cnt
        flesch_ease = round(206.835 - 1.015 * wps - 84.6 * spw, 2)
        fk_grade = round(0.39 * wps + 11.8 * spw - 15.59, 2)
    else:
        wps = 0.0
        flesch_ease = 0.0
        fk_grade = 0.0

    # CJK metrics
    zh_chars = len(re.findall(r"[\u4e00-\u9fff]", prose_body))
    zh_segments = [s.strip() for s in re.split(r"[。！？；;\n]+", prose_body) if re.search(r"[\u4e00-\u9fff]", s)]
    zh_lengths = [len(re.findall(r"[\u4e00-\u9fff]", s)) for s in zh_segments]
    if zh_lengths:
        zh_mean = sum(zh_lengths) / len(zh_lengths)
        zh_var = sum((x - zh_mean) ** 2 for x in zh_lengths) / len(zh_lengths)
        zh_std = math.sqrt(zh_var)
        zh_max = max(zh_lengths)
    else:
        zh_mean = zh_std = 0.0
        zh_max = 0

    return {
        "english": {
            "word_count": word_cnt,
            "sentence_count": sent_cnt,
            "syllable_count": syl_cnt,
            "avg_words_per_sentence": round(wps, 2),
            "flesch_reading_ease": flesch_ease,
            "flesch_kincaid_grade": fk_grade,
        },
        "chinese": {
            "char_count": zh_chars,
            "sentence_count": len(zh_lengths),
            "avg_chars_per_sentence": round(zh_mean, 2),
            "std_chars_per_sentence": round(zh_std, 2),
            "max_sentence_chars": zh_max,
        },
    }


def lint_tech_doc_style(
    markdown: str,
    max_en_sentence_words: int = 28,
    max_zh_sentence_chars: int = 55,
    max_paragraph_lines: int = 6,
) -> dict[str, Any]:
    """Audit passive voice, jargon density, unlabeled code fences, and heading balance."""
    if not isinstance(markdown, str):
        raise ValueError("markdown must be a string")

    findings: list[dict[str, Any]] = []
    lines = markdown.replace("\r\n", "\n").splitlines()
    in_fence = False
    unlabeled_fences = 0
    heading_levels: list[tuple[int, int]] = []
    prev_h = 0
    para_lines = 0
    para_start = 0

    for line_no, raw in enumerate(lines, start=1):
        s = raw.strip()
        if s.startswith("```") or s.startswith("~~~"):
            if not in_fence:
                lang = s[3:].strip()
                if not lang:
                    unlabeled_fences += 1
                    findings.append({"line": line_no, "severity": "warning", "code": "UNLABELED_CODE_FENCE", "message": "Code fence is missing a language identifier."})
                in_fence = True
            else:
                in_fence = False
            para_lines = 0
            continue
        if in_fence:
            continue

        m_h = re.match(r"^(#{1,6})\s+", s)
        if m_h:
            lv = len(m_h.group(1))
            heading_levels.append((line_no, lv))
            if prev_h and lv > prev_h + 1:
                findings.append({"line": line_no, "severity": "warning", "code": "HEADING_JUMP", "message": f"Heading jumps from H{prev_h} to H{lv}."})
            prev_h = lv
            para_lines = 0
            continue

        if not s:
            if para_lines > max_paragraph_lines:
                findings.append({"line": para_start, "severity": "info", "code": "LONG_PARAGRAPH", "message": f"Paragraph spans {para_lines} lines (limit {max_paragraph_lines})."})
            para_lines = 0
            continue

        if para_lines == 0:
            para_start = line_no
        para_lines += 1

    if para_lines > max_paragraph_lines:
        findings.append({"line": para_start, "severity": "info", "code": "LONG_PARAGRAPH", "message": f"Paragraph spans {para_lines} lines (limit {max_paragraph_lines})."})

    prose = _strip_code_and_frontmatter(markdown)
    passive_matches = re.findall(_PASSIVE_PAT, prose, re.IGNORECASE)
    if passive_matches:
        findings.append({"line": 0, "severity": "info", "code": "PASSIVE_VOICE", "message": f"Detected {len(passive_matches)} possible passive-voice construction(s)."})

    jargon_hits: list[str] = []
    prose_low = prose.lower()
    for term in _JARGON_FILLER:
        is_ascii = all(ord(c) < 128 for c in term)
        pat = (r"\b" + re.escape(term) + r"\b") if is_ascii else re.escape(term)
        cnt = len(re.findall(pat, prose_low))
        if cnt:
            jargon_hits.append(f"{term} ({cnt})")
    if jargon_hits:
        findings.append({"line": 0, "severity": "info", "code": "JARGON_FILLER", "message": "Filler/jargon terms found: " + ", ".join(jargon_hits[:8])})

    for sent in re.split(r"[.!?]+", re.sub(r"[\u4e00-\u9fff]+", " ", prose)):
        wc = len(re.findall(r"[A-Za-z]+", sent))
        if wc > max_en_sentence_words:
            findings.append({"line": 0, "severity": "warning", "code": "LONG_EN_SENTENCE", "message": f"English sentence has {wc} words (limit {max_en_sentence_words})."})

    for seg in re.split(r"[。！？；;\n]+", prose):
        zc = len(re.findall(r"[\u4e00-\u9fff]", seg))
        if zc > max_zh_sentence_chars:
            findings.append({"line": 0, "severity": "warning", "code": "LONG_ZH_SENTENCE", "message": f"Chinese sentence has {zc} chars (limit {max_zh_sentence_chars})."})

    if heading_levels and sum(1 for _, lv in heading_levels if lv == 1) > 1:
        findings.append({"line": heading_levels[0][0], "severity": "info", "code": "MULTIPLE_H1", "message": "Document contains multiple H1 headings."})

    return {
        "heading_count": len(heading_levels),
        "unlabeled_fences": unlabeled_fences,
        "passive_voice_count": len(passive_matches),
        "jargon_count": len(jargon_hits),
        "finding_count": len(findings),
        "findings": findings,
    }


def score_doc_quality(markdown: str) -> dict[str, Any]:
    """Combine readability metrics and style lints into a 0-100 score and grade."""
    metrics = compute_readability_metrics(markdown)
    style = lint_tech_doc_style(markdown)

    penalty = 0
    for f in style["findings"]:
        if f["severity"] == "warning":
            penalty += 8
        elif f["severity"] == "info":
            penalty += 3
    if metrics["english"]["word_count"] >= 25 and metrics["english"]["flesch_reading_ease"] < 40:
        penalty += 10
    if metrics["chinese"]["sentence_count"] >= 2 and metrics["chinese"]["std_chars_per_sentence"] > 22:
        penalty += 6

    score = max(0, min(100, 100 - penalty))
    if score >= 90:
        grade = "A"
    elif score >= 75:
        grade = "B"
    elif score >= 60:
        grade = "C"
    else:
        grade = "D"

    recs = [f["message"] for f in style["findings"][:5]]
    return {
        "score": score,
        "grade": grade,
        "metrics": metrics,
        "style_summary": {
            "heading_count": style["heading_count"],
            "unlabeled_fences": style["unlabeled_fences"],
            "passive_voice_count": style["passive_voice_count"],
            "jargon_count": style["jargon_count"],
            "finding_count": style["finding_count"],
        },
        "recommendations": recs,
    }


def render_qa_report_markdown(
    markdown: str,
    title: str = "Documentation Readability QA Report",
) -> dict[str, Any]:
    """Render a concise Markdown readability and style QA report."""
    report = score_doc_quality(markdown)
    en = report["metrics"]["english"]
    zh = report["metrics"]["chinese"]
    lines = [
        f"# {title}",
        "",
        f"- **Quality Score:** `{report['score']}/100` (Grade **{report['grade']}**)",
        f"- **English:** {en['word_count']} words, Flesch Ease `{en['flesch_reading_ease']}`, FK Grade `{en['flesch_kincaid_grade']}`",
        f"- **Chinese:** {zh['char_count']} chars, avg sentence `{zh['avg_chars_per_sentence']}` (std `{zh['std_chars_per_sentence']}`)",
        "",
        "## Style Summary",
        "",
        f"- Headings: {report['style_summary']['heading_count']} | Unlabeled code fences: {report['style_summary']['unlabeled_fences']}",
        f"- Passive voice hits: {report['style_summary']['passive_voice_count']} | Jargon terms: {report['style_summary']['jargon_count']}",
    ]
    if report["recommendations"]:
        lines.extend(["", "## Top Recommendations", ""])
        for rec in report["recommendations"]:
            lines.append(f"- {rec}")
    return {"score": report["score"], "grade": report["grade"], "markdown": "\n".join(lines)}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations by name."""
    args = arguments or {}
    if name == "compute_readability_metrics":
        return compute_readability_metrics(markdown=args.get("markdown", ""))
    if name == "lint_tech_doc_style":
        return lint_tech_doc_style(
            markdown=args.get("markdown", ""),
            max_en_sentence_words=int(args.get("max_en_sentence_words", 28)),
            max_zh_sentence_chars=int(args.get("max_zh_sentence_chars", 55)),
            max_paragraph_lines=int(args.get("max_paragraph_lines", 6)),
        )
    if name == "score_doc_quality":
        return score_doc_quality(markdown=args.get("markdown", ""))
    if name == "render_qa_report_markdown":
        return render_qa_report_markdown(
            markdown=args.get("markdown", ""),
            title=args.get("title", "Documentation Readability QA Report"),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="Bilingual Tech-Doc Readability & Style QA CLI")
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
