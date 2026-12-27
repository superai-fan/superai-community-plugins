"""Exec Brief Gen: long-thread-to-1-page BLUF executive brief with metrics, asks, risks, and word caps."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-exec-brief-gen"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "extract_brief_signals",
        "description": "Extract decisions, asks, risks, and numeric metrics with appendix turn references.",
        "parameters": {
            "type": "object",
            "properties": {"turns": {"type": "array", "description": "List of turn dicts (role, text) or strings."}},
            "required": ["turns"],
        },
    },
    {
        "name": "compose_bluf_headline",
        "description": "Select the highest-signal bottom-line-up-front (BLUF) headline from conversation turns.",
        "parameters": {
            "type": "object",
            "properties": {"turns": {"type": "array", "description": "Conversation turns."}},
            "required": ["turns"],
        },
    },
    {
        "name": "enforce_word_cap",
        "description": "Trim structured brief sections to meet a strict word/equivalent-unit budget.",
        "parameters": {
            "type": "object",
            "properties": {
                "sections": {"type": "object", "description": "Dict mapping section name -> list of bullet strings."},
                "max_words": {"type": "integer", "description": "Strict word budget (default 250)."},
            },
            "required": ["sections"],
        },
    },
    {
        "name": "build_exec_brief",
        "description": "Synthesize a 1-page BLUF executive brief with metrics, decisions, asks, risks, and appendix refs.",
        "parameters": {
            "type": "object",
            "properties": {
                "turns": {"type": "array", "description": "Conversation turns."},
                "title": {"type": "string", "description": "Brief title."},
                "max_words": {"type": "integer", "description": "Strict word cap (default 250)."},
            },
            "required": ["turns"],
        },
    },
    {
        "name": "render_exec_brief_report",
        "description": "Render the 1-page BLUF executive brief as Markdown or JSON.",
        "parameters": {
            "type": "object",
            "properties": {
                "turns": {"type": "array", "description": "Conversation turns."},
                "title": {"type": "string", "description": "Optional brief title."},
                "max_words": {"type": "integer", "description": "Strict word cap (default 250)."},
                "format": {"type": "string", "enum": ["markdown", "json"], "description": "Output format."},
            },
            "required": ["turns"],
        },
    },
]

_DECISION_RE = re.compile(r"(?:\b(?:decision|decided|approved|agreed|aligned|confirmed|will\s+ship|adopted|resolved)\b|决定|决策|批准|同意|确认|敲定)", re.IGNORECASE)
_ASK_RE = re.compile(r"(?:\b(?:ask\s*:|need\s+(?:approval|budget|sign[\s-]?off|decision|headcount)|requesting|please\s+approve)\b|需要审批|请求批准|申请预算|需要决策|求助)", re.IGNORECASE)
_RISK_RE = re.compile(r"(?:\b(?:risk|blocker|slip|delay|outage|overrun|concern|caveat|exposure|dependency)\b|风险|阻塞|延期|超时|隐患|依赖)", re.IGNORECASE)
_METRIC_RE = re.compile(r"(?:\d+(?:\.\d+)?%|\$\s*\d[\d,]*(?:\.\d+)?[kKmM]?|\b\d+(?:\.\d+)?\s*(?:ms|s|min|hours?|days?|USD|users?|reqs?|x)\b|20\d{2}-\d{2}-\d{2})", re.IGNORECASE)
_LATIN_RE = re.compile(r"[A-Za-z0-9_'-]+")
_CJK_RE = re.compile(r"[\u4e00-\u9fff]")


def _count_words(text: str) -> int:
    latin = len(_LATIN_RE.findall(text))
    cjk = len(_CJK_RE.findall(text))
    return latin + int(round(cjk / 1.5))


def _norm_turn(entry: Any) -> tuple[str, str]:
    if isinstance(entry, dict):
        return str(entry.get("role") or entry.get("speaker") or "Participant").strip(), str(entry.get("text") or entry.get("content") or "").strip()
    return "Participant", str(entry).strip()


def extract_brief_signals(turns: list[Any]) -> dict[str, Any]:
    if not isinstance(turns, list) or not turns:
        raise ValueError("turns must be a non-empty list.")
    decisions: list[dict[str, Any]] = []
    asks: list[dict[str, Any]] = []
    risks: list[dict[str, Any]] = []
    metrics: list[dict[str, Any]] = []
    appendix: list[dict[str, Any]] = []

    for idx, entry in enumerate(turns, start=1):
        role, text = _norm_turn(entry)
        if not text:
            continue
        ref = f"Ref #{idx}"
        clauses = [c.strip() for c in re.split(r"[.;。；\n]+", text) if len(c.strip()) >= 8]
        cited = False
        for clause in clauses:
            if _DECISION_RE.search(clause):
                decisions.append({"text": f"{clause[:140]} [{ref}]", "raw": clause[:140], "ref": ref, "turn": idx, "role": role})
                cited = True
            if _ASK_RE.search(clause):
                asks.append({"text": f"{clause[:140]} [{ref}]", "raw": clause[:140], "ref": ref, "turn": idx, "role": role})
                cited = True
            if _RISK_RE.search(clause):
                risks.append({"text": f"{clause[:140]} [{ref}]", "raw": clause[:140], "ref": ref, "turn": idx, "role": role})
                cited = True
            m_hits = _METRIC_RE.findall(clause)
            if m_hits:
                metrics.append({"text": f"{clause[:120]} [{ref}]", "values": m_hits[:3], "ref": ref, "turn": idx})
                cited = True
        if cited:
            appendix.append({"ref": ref, "turn": idx, "role": role, "excerpt": text[:160]})

    return {
        "turn_count": len(turns),
        "decisions": decisions,
        "asks": asks,
        "risks": risks,
        "metrics": metrics,
        "appendix": appendix,
    }


def compose_bluf_headline(turns: list[Any]) -> dict[str, Any]:
    sigs = extract_brief_signals(turns)
    if sigs["decisions"]:
        top = sigs["decisions"][0]
        return {"headline": top["raw"], "source_ref": top["ref"], "basis": "decision"}
    if sigs["asks"]:
        top = sigs["asks"][0]
        return {"headline": top["raw"], "source_ref": top["ref"], "basis": "ask"}
    if sigs["metrics"]:
        top = sigs["metrics"][0]
        return {"headline": top["text"], "source_ref": top["ref"], "basis": "metric"}
    role, text = _norm_turn(turns[0])
    return {"headline": text[:140], "source_ref": "Ref #1", "basis": f"lead_{role.lower()}"}


def enforce_word_cap(sections: dict[str, list[str]], max_words: int = 250) -> dict[str, Any]:
    if not isinstance(sections, dict):
        raise ValueError("sections must be an object.")
    cap = max(20, int(max_words))
    kept: dict[str, list[str]] = {}
    used = 0
    dropped = 0
    priority_order = ["bluf", "decisions", "asks", "metrics", "risks"]
    keys = [k for k in priority_order if k in sections] + [k for k in sections if k not in priority_order]

    for key in keys:
        bullets = sections.get(key) or []
        out_list: list[str] = []
        for item in bullets:
            s = str(item).strip()
            if not s:
                continue
            wc = _count_words(s)
            if used + wc <= cap:
                out_list.append(s)
                used += wc
            elif not out_list and used < cap and key == "bluf":
                words = s.split()
                room = max(5, cap - used)
                clipped = " ".join(words[:room]) + "..."
                out_list.append(clipped)
                used += _count_words(clipped)
            else:
                dropped += 1
        kept[key] = out_list

    return {
        "max_words": cap,
        "word_count": used,
        "within_cap": used <= cap,
        "dropped_bullets": dropped,
        "sections": kept,
    }


def build_exec_brief(turns: list[Any], title: str = "Executive Brief", max_words: int = 250) -> dict[str, Any]:
    sigs = extract_brief_signals(turns)
    bluf_info = compose_bluf_headline(turns)
    raw_sections = {
        "bluf": [f"{bluf_info['headline']} [{bluf_info['source_ref']}]"],
        "metrics": [m["text"] for m in sigs["metrics"][:4]],
        "decisions": [d["text"] for d in sigs["decisions"][:4]],
        "asks": [a["text"] for a in sigs["asks"][:4]],
        "risks": [r["text"] for r in sigs["risks"][:4]],
    }
    capped = enforce_word_cap(raw_sections, max_words=max_words)
    return {
        "title": str(title or "Executive Brief").strip(),
        "bluf": bluf_info["headline"],
        "bluf_ref": bluf_info["source_ref"],
        "word_count": capped["word_count"],
        "max_words": capped["max_words"],
        "within_cap": capped["within_cap"],
        "dropped_bullets": capped["dropped_bullets"],
        "sections": capped["sections"],
        "appendix_refs": sigs["appendix"],
    }


def render_exec_brief_report(
    turns: list[Any],
    title: str = "Executive Brief",
    max_words: int = 250,
    output_format: str = "markdown",
) -> dict[str, Any]:
    fmt = str(output_format or "markdown").strip().lower()
    if fmt not in {"markdown", "json"}:
        raise ValueError("format must be 'markdown' or 'json'.")
    brief = build_exec_brief(turns, title=title, max_words=max_words)
    if fmt == "json":
        return {"format": "json", "report": brief}

    lines = [
        f"# {brief['title']}",
        "",
        f"**BLUF**: {brief['bluf']} (`{brief['bluf_ref']}`)",
        "",
        f"*Budget: {brief['word_count']}/{brief['max_words']} words | Dropped bullets: {brief['dropped_bullets']}*",
    ]
    for sec_key, label in (("metrics", "Key Metrics"), ("decisions", "Decisions"), ("asks", "Asks"), ("risks", "Risks")):
        items = brief["sections"].get(sec_key) or []
        if items:
            lines.extend(["", f"## {label}", ""])
            lines.extend(f"- {it}" for it in items)
    if brief["appendix_refs"]:
        lines.extend(["", "## Appendix References", ""])
        for ref in brief["appendix_refs"]:
            lines.append(f"- `{ref['ref']}` ({ref['role']}, turn {ref['turn']}): {ref['excerpt']}")
    return {"format": "markdown", "markdown": "\n".join(lines), "summary": brief}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    params = args or {}
    if not isinstance(params, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": "args must be a JSON object."}
    try:
        if name == "extract_brief_signals":
            res = extract_brief_signals(params.get("turns", []))
        elif name == "compose_bluf_headline":
            res = compose_bluf_headline(params.get("turns", []))
        elif name == "enforce_word_cap":
            res = enforce_word_cap(params.get("sections", {}), int(params.get("max_words", 250)))
        elif name == "build_exec_brief":
            res = build_exec_brief(params.get("turns", []), params.get("title", "Executive Brief"), int(params.get("max_words", 250)))
        elif name == "render_exec_brief_report":
            res = render_exec_brief_report(params.get("turns", []), params.get("title", "Executive Brief"), int(params.get("max_words", 250)), params.get("format", "markdown"))
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (ValueError, TypeError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Exec Brief Gen CLI")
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
