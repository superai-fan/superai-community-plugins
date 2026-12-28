"""Press Copy Lint: buzzwords, unsupported superlatives, passive voice, and claim-citation gaps."""

from __future__ import annotations

import argparse
from collections import Counter
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-press-copy-lint"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_buzzwords_and_hype",
        "description": "Detect corporate buzzwords and calculate hype density percentage in release copy.",
        "parameters": {
            "type": "object",
            "properties": {"text": {"type": "string", "description": "Release announcement or PR copy."}},
            "required": ["text"],
        },
    },
    {
        "name": "flag_unsupported_superlatives",
        "description": "Flag superlative phrases (fastest, best-in-class, #1) that lack nearby evidence/citation cues.",
        "parameters": {
            "type": "object",
            "properties": {"text": {"type": "string", "description": "Copy text."}},
            "required": ["text"],
        },
    },
    {
        "name": "check_passive_voice",
        "description": "Detect English passive-voice sentences and compute passive sentence ratio.",
        "parameters": {
            "type": "object",
            "properties": {"text": {"type": "string", "description": "Copy text."}},
            "required": ["text"],
        },
    },
    {
        "name": "check_claim_citations",
        "description": "Verify that numeric improvement claims include benchmark, source, or footnote citation cues.",
        "parameters": {
            "type": "object",
            "properties": {"text": {"type": "string", "description": "Copy text."}},
            "required": ["text"],
        },
    },
    {
        "name": "render_copy_lint_report",
        "description": "Render combined Markdown or JSON editorial clarity and credibility scorecard.",
        "parameters": {
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "Copy text."},
                "format": {"type": "string", "enum": ["markdown", "json"], "description": "Output format."},
            },
            "required": ["text"],
        },
    },
]

_BUZZWORD_RE = re.compile(
    r"(?:\b(?:game[\s-]?chang(?:er|ing)|revolutionary|disruptive|synerg(?:y|istic)|paradigm\s+shift|world[\s-]?class|next[\s-]?gen(?:eration)?|cutting[\s-]?edge|bleeding[\s-]?edge|best[\s-]?in[\s-]?class|turnkey|holistic|seamless(?:ly)?|unleash|unlock\s+value|hyper[\s-]?scale)\b|颠覆性|革命性|行业领先|全球领先|赋能|闭环|抓手|生态级|史无前例)",
    re.IGNORECASE,
)
_SUPERLATIVE_RE = re.compile(
    r"(?:(?<!\w)#1(?!\w)|\b(?:fastest|largest|biggest|most\s+advanced|most\s+powerful|only\s+platform|number\s+one|unmatched|unrivaled|100%\s+secure|zero\s+downtime\s+forever)\b|最快|最大|最强|唯一|第一|无可匹敌|绝对安全)",
    re.IGNORECASE,
)
_CITATION_CUE_RE = re.compile(
    r"(?:\[\d+\]|\(source:|\bbenchmark(?:ed|s)?\b|\baccording\s+to\b|\bmeasured\s+(?:on|in|across)\b|\binternal\s+test\b|\bstudy\b|\breport\b|基于实测|基准测试|来源|脚注|报告显示)",
    re.IGNORECASE,
)
_CLAIM_NUM_RE = re.compile(r"(?:\b\d+(?:\.\d+)?%\s*(?:faster|slower|lower|higher|less|more|reduction|increase|improvement)\b|\b\d+(?:\.\d+)?x\s*(?:faster|better|cheaper|more)\b|(?:提升|降低|缩短|快了)\s*\d+(?:\.\d+)?[%倍])", re.IGNORECASE)
_PASSIVE_RE = re.compile(r"\b(?:is|are|was|were|been|being)\s+[a-z]{3,}(?:ed|en|wn|pt|lt)\b", re.IGNORECASE)
_WORD_RE = re.compile(r"[A-Za-z0-9]+|[\u4e00-\u9fff]")


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?。！？\n])\s*", text) if len(s.strip()) >= 5]


def _word_count(text: str) -> int:
    return len(_WORD_RE.findall(text))


def audit_buzzwords_and_hype(text: str) -> dict[str, Any]:
    if not isinstance(text, str) or not text.strip():
        raise ValueError("text must be a non-empty string.")
    matches = [m.group(0).lower() for m in _BUZZWORD_RE.finditer(text)]
    wc = max(1, _word_count(text))
    density = round((len(matches) / wc) * 100.0, 2)
    counts = dict(Counter(matches).most_common(12))
    status = "clean" if len(matches) == 0 else ("moderate" if density <= 4.0 else "hype_heavy")
    return {
        "word_count": wc,
        "buzzword_count": len(matches),
        "hype_density_pct": density,
        "status": status,
        "counts": counts,
    }


def flag_unsupported_superlatives(text: str) -> dict[str, Any]:
    if not isinstance(text, str) or not text.strip():
        raise ValueError("text must be a non-empty string.")
    flagged: list[dict[str, str]] = []
    supported = 0
    for sent in _sentences(text):
        m = _SUPERLATIVE_RE.search(sent)
        if not m:
            continue
        if _CITATION_CUE_RE.search(sent):
            supported += 1
        else:
            flagged.append({"term": m.group(0), "sentence": sent[:160]})
    return {
        "total_superlatives": supported + len(flagged),
        "supported_count": supported,
        "unsupported_count": len(flagged),
        "unsupported": flagged,
    }


def check_passive_voice(text: str) -> dict[str, Any]:
    if not isinstance(text, str) or not text.strip():
        raise ValueError("text must be a non-empty string.")
    sents = _sentences(text)
    passive_sents: list[dict[str, str]] = []
    for sent in sents:
        m = _PASSIVE_RE.search(sent)
        if m:
            passive_sents.append({"phrase": m.group(0), "sentence": sent[:140]})
    ratio = round(len(passive_sents) / max(1, len(sents)), 3)
    return {
        "sentence_count": len(sents),
        "passive_count": len(passive_sents),
        "passive_ratio": ratio,
        "status": "active" if ratio <= 0.25 else "passive_heavy",
        "hits": passive_sents,
    }


def check_claim_citations(text: str) -> dict[str, Any]:
    if not isinstance(text, str) or not text.strip():
        raise ValueError("text must be a non-empty string.")
    uncited: list[dict[str, str]] = []
    cited = 0
    for sent in _sentences(text):
        m = _CLAIM_NUM_RE.search(sent)
        if not m:
            continue
        if _CITATION_CUE_RE.search(sent):
            cited += 1
        else:
            uncited.append({"claim": m.group(0), "sentence": sent[:160]})
    return {
        "numeric_claim_count": cited + len(uncited),
        "cited_count": cited,
        "uncited_count": len(uncited),
        "uncited": uncited,
    }


def render_copy_lint_report(text: str, output_format: str = "markdown") -> dict[str, Any]:
    fmt = str(output_format or "markdown").strip().lower()
    if fmt not in {"markdown", "json"}:
        raise ValueError("format must be 'markdown' or 'json'.")
    buzz = audit_buzzwords_and_hype(text)
    sup = flag_unsupported_superlatives(text)
    passive = check_passive_voice(text)
    claims = check_claim_citations(text)

    penalty = (
        buzz["buzzword_count"] * 7.0
        + sup["unsupported_count"] * 18.0
        + claims["uncited_count"] * 14.0
        + (12.0 if passive["status"] == "passive_heavy" else 0.0)
    )
    score = round(max(0.0, min(100.0, 100.0 - penalty)), 1)
    grade = "A" if score >= 90 else ("B" if score >= 80 else ("C" if score >= 65 else ("D" if score >= 50 else "F")))
    suggestions: list[str] = []
    if buzz["buzzword_count"] > 0:
        sample = ", ".join(list(buzz["counts"].keys())[:4])
        suggestions.append(f"Replace vague buzzwords ({sample}) with concrete product capabilities.")
    if sup["unsupported_count"] > 0:
        suggestions.append("Qualify superlative claims or attach verifiable benchmark/source footnotes.")
    if claims["uncited_count"] > 0:
        suggestions.append("Add measurement context (workload, baseline, citation) next to numeric gains.")
    if passive["status"] == "passive_heavy":
        suggestions.append("Rewrite passive sentences in active voice to tighten release copy.")

    payload = {
        "credibility_score": score,
        "grade": grade,
        "buzzwords": buzz,
        "superlatives": sup,
        "passive_voice": passive,
        "citations": claims,
        "suggestions": suggestions,
    }
    if fmt == "json":
        return {"format": "json", "report": payload}
    lines = [
        "# Press Copy Editorial Lint Report",
        "",
        f"- **Credibility Score**: {score} (`{grade}`)",
        f"- **Buzzwords**: {buzz['buzzword_count']} ({buzz['hype_density_pct']}%, `{buzz['status']}`)",
        f"- **Unsupported Superlatives**: {sup['unsupported_count']}",
        f"- **Uncited Numeric Claims**: {claims['uncited_count']}",
        f"- **Passive Voice**: {passive['passive_count']}/{passive['sentence_count']} sentences (`{passive['status']}`)",
    ]
    if suggestions:
        lines.extend(["", "## Rewrite Suggestions", ""])
        lines.extend(f"- {s}" for s in suggestions)
    return {"format": "markdown", "markdown": "\n".join(lines), "summary": payload}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    params = args or {}
    if not isinstance(params, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": "args must be a JSON object."}
    try:
        if name == "audit_buzzwords_and_hype":
            res = audit_buzzwords_and_hype(params.get("text", ""))
        elif name == "flag_unsupported_superlatives":
            res = flag_unsupported_superlatives(params.get("text", ""))
        elif name == "check_passive_voice":
            res = check_passive_voice(params.get("text", ""))
        elif name == "check_claim_citations":
            res = check_claim_citations(params.get("text", ""))
        elif name == "render_copy_lint_report":
            res = render_copy_lint_report(params.get("text", ""), params.get("format", "markdown"))
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (ValueError, TypeError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Press Copy Lint CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available tools as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.print_help(sys.stderr)
        return 2
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "plugin_id": PLUGIN_ID, "error": f"Invalid JSON args: {exc}"}))
        return 1
    out = handle_tool(ns.tool, parsed_args)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
