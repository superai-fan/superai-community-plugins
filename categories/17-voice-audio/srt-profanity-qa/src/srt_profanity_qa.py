"""Pure-Python SRT/WebVTT custom term-list compliance scanner and masking engine."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-srt-profanity-qa"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "scan_subtitle_terms",
        "description": "Scan SRT or WebVTT subtitle cues against user-supplied term rules with context snippets and severity levels.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "subtitle": {"type": "string"},
                "terms": {"type": "array"},
                "allowlist": {"type": "array", "items": {"type": "string"}},
                "case_sensitive": {"type": "boolean", "default": False},
                "whole_word_latin": {"type": "boolean", "default": True},
            },
            "required": ["subtitle", "terms"],
        },
    },
    {
        "name": "mask_subtitle_terms",
        "description": "Mask or replace matched terms in SRT/WebVTT subtitles while preserving original cue timestamps.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "subtitle": {"type": "string"},
                "terms": {"type": "array"},
                "allowlist": {"type": "array", "items": {"type": "string"}},
                "mask_style": {"type": "string", "enum": ["stars", "keep_first", "bracket_tag", "custom"], "default": "stars"},
                "mask_char": {"type": "string", "default": "*"},
                "redacted_tag": {"type": "string", "default": "[REDACTED]"},
                "case_sensitive": {"type": "boolean", "default": False},
                "whole_word_latin": {"type": "boolean", "default": True},
            },
            "required": ["subtitle", "terms"],
        },
    },
    {
        "name": "summarize_term_hits",
        "description": "Aggregate compliance hit counts grouped by matched term and severity.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "subtitle": {"type": "string"},
                "terms": {"type": "array"},
                "allowlist": {"type": "array", "items": {"type": "string"}},
                "case_sensitive": {"type": "boolean", "default": False},
            },
            "required": ["subtitle", "terms"],
        },
    },
    {
        "name": "build_compliance_report",
        "description": "Generate a timestamped Markdown broadcast subtitle compliance report.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "subtitle": {"type": "string"},
                "terms": {"type": "array"},
                "allowlist": {"type": "array", "items": {"type": "string"}},
                "case_sensitive": {"type": "boolean", "default": False},
            },
            "required": ["subtitle", "terms"],
        },
    },
]


def _normalize_rules(terms: list[Any]) -> list[dict[str, str]]:
    if not isinstance(terms, list) or not terms:
        raise ValueError("terms must be a non-empty list.")
    rules: list[dict[str, str]] = []
    for idx, entry in enumerate(terms):
        if isinstance(entry, str):
            word = entry.strip()
            severity = "warning"
            replacement = ""
        elif isinstance(entry, dict):
            word = str(entry.get("term", "")).strip()
            severity = str(entry.get("severity", "warning")).strip().lower()
            if severity not in {"error", "warning", "info"}:
                severity = "warning"
            replacement = str(entry.get("replacement", ""))
        else:
            raise ValueError(f"terms[{idx}] must be a string or rule object.")
        if not word:
            continue
        rules.append({"term": word, "severity": severity, "replacement": replacement})
    if not rules:
        raise ValueError("No valid non-empty terms provided.")
    rules.sort(key=lambda r: len(r["term"]), reverse=True)
    return rules


def _build_pattern(term: str, whole_word_latin: bool) -> str:
    escaped = re.escape(term)
    is_ascii_word = bool(re.match(r"^[A-Za-z0-9_]+(?:[\s-][A-Za-z0-9_]+)*$", term))
    if whole_word_latin and is_ascii_word:
        return rf"(?<![A-Za-z0-9_]){escaped}(?![A-Za-z0-9_])"
    return escaped


def _parse_subtitle_blocks(subtitle: str) -> tuple[bool, list[dict[str, Any]]]:
    if not isinstance(subtitle, str):
        raise ValueError("subtitle must be a string.")
    text = subtitle.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    is_vtt = text.lstrip().startswith("WEBVTT")
    raw_blocks = re.split(r"\n\s*\n", text.strip()) if text.strip() else []
    cues: list[dict[str, Any]] = []
    for block in raw_blocks:
        lines = block.split("\n")
        if lines[0].strip().startswith(("WEBVTT", "NOTE", "STYLE", "REGION")):
            continue
        timing_idx = -1
        for i, ln in enumerate(lines[:2]):
            if "-->" in ln:
                timing_idx = i
                break
        if timing_idx < 0:
            continue
        cue_id = lines[0].strip() if timing_idx == 1 else ""
        timing = lines[timing_idx].strip()
        start_ts = timing.split("-->", 1)[0].strip()
        body_lines = lines[timing_idx + 1 :]
        cues.append(
            {
                "index": len(cues) + 1,
                "cue_id": cue_id,
                "timing": timing,
                "start_ts": start_ts,
                "body_lines": body_lines,
                "body_text": "\n".join(body_lines),
            }
        )
    return is_vtt, cues


def _is_inside_allowlist(text: str, start: int, end: int, allowlist: list[str], case_sensitive: bool) -> bool:
    if not allowlist:
        return False
    flags = 0 if case_sensitive else re.IGNORECASE
    for phrase in allowlist:
        p = str(phrase).strip()
        if not p:
            continue
        for m in re.finditer(re.escape(p), text, flags=flags):
            if m.start() <= start and end <= m.end():
                return True
    return False


def _mask_token(matched: str, style: str, mask_char: str, redacted_tag: str, custom_repl: str) -> str:
    mc = (mask_char or "*")[0]
    if style == "custom" and custom_repl:
        return custom_repl
    if style == "bracket_tag":
        return redacted_tag
    if style == "keep_first":
        if len(matched) <= 1:
            return mc
        return matched[0] + mc * (len(matched) - 1)
    return mc * len(matched)


def _find_cue_hits(
    text: str,
    rules: list[dict[str, str]],
    allowlist: list[str],
    case_sensitive: bool,
    whole_word_latin: bool,
) -> list[dict[str, Any]]:
    flags = 0 if case_sensitive else re.IGNORECASE
    candidates: list[dict[str, Any]] = []
    occupied: list[tuple[int, int]] = []
    for rule in rules:
        pat = _build_pattern(rule["term"], whole_word_latin)
        for m in re.finditer(pat, text, flags=flags):
            s, e = m.start(), m.end()
            if _is_inside_allowlist(text, s, e, allowlist, case_sensitive):
                continue
            if any(not (e <= os_ or s >= oe) for os_, oe in occupied):
                continue
            occupied.append((s, e))
            left = max(0, s - 16)
            right = min(len(text), e + 16)
            snippet = text[left:right].replace("\n", " ")
            candidates.append(
                {
                    "term": rule["term"],
                    "matched": m.group(0),
                    "severity": rule["severity"],
                    "replacement": rule["replacement"],
                    "start": s,
                    "end": e,
                    "context": snippet,
                }
            )
    candidates.sort(key=lambda item: item["start"])
    return candidates


def scan_subtitle_terms(
    subtitle: str,
    terms: list[Any],
    allowlist: list[str] | None = None,
    case_sensitive: bool = False,
    whole_word_latin: bool = True,
) -> dict[str, Any]:
    """Scan SRT/WebVTT subtitle cues against custom term rules."""
    rules = _normalize_rules(terms)
    safe_allow = allowlist or []
    is_vtt, cues = _parse_subtitle_blocks(subtitle)
    hits: list[dict[str, Any]] = []
    for cue in cues:
        cue_hits = _find_cue_hits(cue["body_text"], rules, safe_allow, case_sensitive, whole_word_latin)
        for h in cue_hits:
            hits.append(
                {
                    "cue_index": cue["index"],
                    "start_ts": cue["start_ts"],
                    "term": h["term"],
                    "matched": h["matched"],
                    "severity": h["severity"],
                    "context": h["context"],
                }
            )
    err_count = sum(1 for h in hits if h["severity"] == "error")
    warn_count = sum(1 for h in hits if h["severity"] == "warning")
    return {
        "format": "vtt" if is_vtt else "srt",
        "cue_count": len(cues),
        "hit_count": len(hits),
        "error_count": err_count,
        "warning_count": warn_count,
        "passed": err_count == 0 and warn_count == 0,
        "hits": hits,
    }


def mask_subtitle_terms(
    subtitle: str,
    terms: list[Any],
    allowlist: list[str] | None = None,
    mask_style: str = "stars",
    mask_char: str = "*",
    redacted_tag: str = "[REDACTED]",
    case_sensitive: bool = False,
    whole_word_latin: bool = True,
) -> dict[str, Any]:
    """Return SRT/WebVTT subtitle content with matched terms masked."""
    if mask_style not in {"stars", "keep_first", "bracket_tag", "custom"}:
        raise ValueError(f"Unsupported mask_style: {mask_style}")
    rules = _normalize_rules(terms)
    safe_allow = allowlist or []
    is_vtt, cues = _parse_subtitle_blocks(subtitle)

    total_replacements = 0
    rendered_blocks: list[str] = ["WEBVTT"] if is_vtt else []
    for cue in cues:
        body = cue["body_text"]
        hits = _find_cue_hits(body, rules, safe_allow, case_sensitive, whole_word_latin)
        if hits:
            pieces: list[str] = []
            cursor = 0
            for h in hits:
                pieces.append(body[cursor : h["start"]])
                pieces.append(_mask_token(h["matched"], mask_style, mask_char, redacted_tag, h["replacement"]))
                cursor = h["end"]
                total_replacements += 1
            pieces.append(body[cursor:])
            new_body = "".join(pieces)
        else:
            new_body = body

        lines: list[str] = []
        if cue["cue_id"]:
            lines.append(cue["cue_id"])
        lines.append(cue["timing"])
        lines.append(new_body)
        rendered_blocks.append("\n".join(lines))

    output_text = ("\n\n".join(rendered_blocks) + "\n") if rendered_blocks else ""
    return {
        "format": "vtt" if is_vtt else "srt",
        "cue_count": len(cues),
        "replacement_count": total_replacements,
        "mask_style": mask_style,
        "content": output_text,
    }


def summarize_term_hits(
    subtitle: str,
    terms: list[Any],
    allowlist: list[str] | None = None,
    case_sensitive: bool = False,
) -> dict[str, Any]:
    """Aggregate hit counts grouped by term and severity."""
    scan = scan_subtitle_terms(subtitle, terms, allowlist=allowlist, case_sensitive=case_sensitive)
    by_term: dict[str, int] = {}
    by_sev: dict[str, int] = {"error": 0, "warning": 0, "info": 0}
    for h in scan["hits"]:
        by_term[h["term"]] = by_term.get(h["term"], 0) + 1
        by_sev[h["severity"]] = by_sev.get(h["severity"], 0) + 1
    ranked = sorted(by_term.items(), key=lambda kv: (-kv[1], kv[0]))
    return {
        "cue_count": scan["cue_count"],
        "hit_count": scan["hit_count"],
        "by_severity": by_sev,
        "top_terms": [{"term": k, "count": v} for k, v in ranked],
    }


def build_compliance_report(
    subtitle: str,
    terms: list[Any],
    allowlist: list[str] | None = None,
    case_sensitive: bool = False,
) -> dict[str, Any]:
    """Render a timestamped Markdown compliance audit report."""
    scan = scan_subtitle_terms(subtitle, terms, allowlist=allowlist, case_sensitive=case_sensitive)
    status = "PASS" if scan["passed"] else "REVIEW REQUIRED"
    lines = [
        f"# Subtitle Compliance Report — {status}",
        "",
        f"- Format: {scan['format'].upper()} | Cues: {scan['cue_count']} | Hits: {scan['hit_count']}",
        f"- Errors: {scan['error_count']} | Warnings: {scan['warning_count']}",
        "",
        "| Cue | Timestamp | Severity | Term | Context |",
        "| --- | --- | --- | --- | --- |",
    ]
    for h in scan["hits"]:
        ctx = h["context"].replace("|", "/")
        lines.append(f"| {h['cue_index']} | {h['start_ts']} | {h['severity']} | {h['term']} | {ctx} |")
    if not scan["hits"]:
        lines.append("| - | - | ok | - | No restricted terms matched |")
    return {
        "passed": scan["passed"],
        "hit_count": scan["hit_count"],
        "markdown": "\n".join(lines) + "\n",
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object.")
    if name == "scan_subtitle_terms":
        return scan_subtitle_terms(**args)
    if name == "mask_subtitle_terms":
        return mask_subtitle_terms(**args)
    if name == "summarize_term_hits":
        return summarize_term_hits(**args)
    if name == "build_compliance_report":
        return build_compliance_report(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Broadcast Subtitle Compliance & Masking CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print TOOL_SPEC as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON argument object")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>.")
    try:
        arg_obj = json.loads(parsed.args)
        result = handle_tool_call(parsed.tool, arg_obj)
    except (json.JSONDecodeError, ValueError, TypeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
