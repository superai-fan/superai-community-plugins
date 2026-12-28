"""Pure-Python broadcast caption line-break formatter, pyramid balancer, and QA auditor."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-srt-prof-format"

_ORPHAN_WORDS = {
    "a", "an", "the", "to", "of", "in", "on", "at", "by", "for",
    "with", "and", "or", "but", "from", "into", "that", "as",
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_caption_formatting",
        "description": "Audit SRT/WebVTT captions for line limits (42 Latin / 16 CJK), max lines, orphan prepositions, and spacing.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "subtitle": {"type": "string"},
                "max_latin_chars": {"type": "integer", "default": 42},
                "max_cjk_chars": {"type": "integer", "default": 16},
                "max_lines": {"type": "integer", "default": 2},
            },
            "required": ["subtitle"],
        },
    },
    {
        "name": "reformat_captions",
        "description": "Reformat SRT/WebVTT subtitles into balanced bottom-heavy broadcast captions avoiding orphan words.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "subtitle": {"type": "string"},
                "max_latin_chars": {"type": "integer", "default": 42},
                "max_cjk_chars": {"type": "integer", "default": 16},
                "prefer_bottom_heavy": {"type": "boolean", "default": True},
            },
            "required": ["subtitle"],
        },
    },
    {
        "name": "balance_caption_text",
        "description": "Break a single English or CJK caption string into balanced broadcast lines.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "max_latin_chars": {"type": "integer", "default": 42},
                "max_cjk_chars": {"type": "integer", "default": 16},
                "prefer_bottom_heavy": {"type": "boolean", "default": True},
            },
            "required": ["text"],
        },
    },
    {
        "name": "clean_caption_punctuation",
        "description": "Clean duplicate spaces, stray spaces before punctuation, and inconsistent ellipses in captions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "subtitle": {"type": "string"},
            },
            "required": ["subtitle"],
        },
    },
]


def _is_cjk_dominant(text: str) -> bool:
    cjk = len(re.findall(r"[\u4e00-\u9fff]", text))
    latin = len(re.findall(r"[A-Za-z]", text))
    return cjk > 0 and cjk >= latin * 0.4


def _clean_text_line(text: str) -> str:
    s = re.sub(r"[ \t]+", " ", text).strip()
    s = re.sub(r"\.{4,}", "...", s)
    s = re.sub(r"\s+([,.;:!?，。；：！？])", r"\1", s)
    return s


def _parse_cues(subtitle: str) -> tuple[bool, list[dict[str, Any]]]:
    if not isinstance(subtitle, str):
        raise ValueError("subtitle must be a string.")
    text = subtitle.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    is_vtt = text.lstrip().startswith("WEBVTT")
    blocks = re.split(r"\n\s*\n", text.strip()) if text.strip() else []
    cues: list[dict[str, Any]] = []
    for block in blocks:
        lines = block.split("\n")
        if lines[0].strip().startswith(("WEBVTT", "NOTE", "STYLE", "REGION")):
            continue
        t_idx = -1
        for i, ln in enumerate(lines[:2]):
            if "-->" in ln:
                t_idx = i
                break
        if t_idx < 0:
            continue
        cue_id = lines[0].strip() if t_idx == 1 else ""
        timing = lines[t_idx].strip()
        body_lines = lines[t_idx + 1 :]
        cues.append({"index": len(cues) + 1, "cue_id": cue_id, "timing": timing, "body_lines": body_lines})
    return is_vtt, cues


def _render_cues(cues: list[dict[str, Any]], is_vtt: bool) -> str:
    blocks: list[str] = ["WEBVTT"] if is_vtt else []
    for cue in cues:
        lines: list[str] = []
        if cue["cue_id"]:
            lines.append(cue["cue_id"])
        lines.append(cue["timing"])
        lines.extend(cue["body_lines"])
        blocks.append("\n".join(lines))
    return ("\n\n".join(blocks) + "\n") if blocks else ""


def _split_cjk_balanced(flat: str, max_cjk: int, prefer_bottom_heavy: bool) -> list[str]:
    if len(flat) <= max_cjk:
        return [flat]
    best_pos = max(1, len(flat) // 2)
    best_cost = 1e9
    for pos in range(1, len(flat)):
        left = flat[:pos].strip()
        right = flat[pos:].strip()
        if not left or not right:
            continue
        lw, rw = len(left), len(right)
        cost = abs(lw - rw) * 1.2
        if prefer_bottom_heavy and lw > rw:
            cost += 3.0
        if left[-1] in "，。；：、！？,.;:!?":
            cost -= 10.0
        if right[0] in "，。；：、！？,.;:!?":
            cost += 20.0
        if lw > max_cjk:
            cost += (lw - max_cjk) * 6.0
        if rw > max_cjk:
            cost += (rw - max_cjk) * 6.0
        if cost < best_cost:
            best_cost = cost
            best_pos = pos
    return [flat[:best_pos].strip(), flat[best_pos:].strip()]


def _split_latin_balanced(flat: str, max_latin: int, prefer_bottom_heavy: bool) -> list[str]:
    if len(flat) <= max_latin:
        return [flat]
    words = flat.split(" ")
    if len(words) < 2:
        return [flat]
    best_idx = 1
    best_cost = 1e9
    for idx in range(1, len(words)):
        left = " ".join(words[:idx])
        right = " ".join(words[idx:])
        lw, rw = len(left), len(right)
        cost = abs(lw - rw) * 1.0
        if prefer_bottom_heavy and lw > rw:
            cost += 3.0
        last_word = words[idx - 1]
        if last_word[-1] in ",.;:!?":
            cost -= 8.0
        clean_last = re.sub(r"[^A-Za-z]", "", last_word).lower()
        if clean_last in _ORPHAN_WORDS:
            cost += 12.0
        if lw > max_latin:
            cost += (lw - max_latin) * 6.0
        if rw > max_latin:
            cost += (rw - max_latin) * 6.0
        if cost < best_cost:
            best_cost = cost
            best_idx = idx
    return [" ".join(words[:best_idx]), " ".join(words[best_idx:])]


def balance_caption_text(
    text: str,
    max_latin_chars: int = 42,
    max_cjk_chars: int = 16,
    prefer_bottom_heavy: bool = True,
) -> dict[str, Any]:
    """Reflow a single English or CJK caption string into balanced broadcast lines."""
    if not isinstance(text, str):
        raise ValueError("text must be a string.")
    flat = _clean_text_line(re.sub(r"\s+", " ", text))
    if not flat:
        return {"language": "latin", "line_count": 0, "lines": [], "formatted": ""}
    is_cjk = _is_cjk_dominant(flat)
    if is_cjk:
        lines = _split_cjk_balanced(flat.replace(" ", ""), int(max_cjk_chars), prefer_bottom_heavy)
    else:
        lines = _split_latin_balanced(flat, int(max_latin_chars), prefer_bottom_heavy)
    return {
        "language": "cjk" if is_cjk else "latin",
        "line_count": len(lines),
        "line_lengths": [len(ln) for ln in lines],
        "lines": lines,
        "formatted": "\n".join(lines),
    }


def audit_caption_formatting(
    subtitle: str,
    max_latin_chars: int = 42,
    max_cjk_chars: int = 16,
    max_lines: int = 2,
) -> dict[str, Any]:
    """Audit SRT/WebVTT captions against broadcast line-width, orphan, and spacing rules."""
    is_vtt, cues = _parse_cues(subtitle)
    issues: list[dict[str, Any]] = []
    for cue in cues:
        idx = cue["index"]
        lines = cue["body_lines"]
        if len(lines) > int(max_lines):
            issues.append({"index": idx, "severity": "error", "code": "too_many_lines", "detail": f"lines={len(lines)} > {max_lines}"})
        for ln in lines:
            cjk = _is_cjk_dominant(ln)
            limit = int(max_cjk_chars) if cjk else int(max_latin_chars)
            if len(ln) > limit:
                issues.append({"index": idx, "severity": "error", "code": "line_too_long", "detail": f"len={len(ln)} > {limit}"})
            if "  " in ln:
                issues.append({"index": idx, "severity": "warning", "code": "double_space", "detail": ln})
            if re.search(r"\s+[,.;:!?]", ln):
                issues.append({"index": idx, "severity": "warning", "code": "space_before_punct", "detail": ln})
        if len(lines) == 2:
            first_last = re.sub(r"[^A-Za-z]", "", lines[0].split(" ")[-1]).lower() if lines[0].strip() else ""
            if not _is_cjk_dominant(lines[0]) and first_last in _ORPHAN_WORDS:
                issues.append({"index": idx, "severity": "warning", "code": "orphan_word_break", "detail": f"trailing '{first_last}'"})
            if len(lines[0]) > len(lines[1]) + 10:
                issues.append({"index": idx, "severity": "info", "code": "top_heavy_balance", "detail": f"{len(lines[0])}/{len(lines[1])}"})

    err_count = sum(1 for i in issues if i["severity"] == "error")
    warn_count = sum(1 for i in issues if i["severity"] == "warning")
    return {
        "format": "vtt" if is_vtt else "srt",
        "cue_count": len(cues),
        "error_count": err_count,
        "warning_count": warn_count,
        "passed": err_count == 0 and warn_count == 0,
        "issues": issues,
    }


def reformat_captions(
    subtitle: str,
    max_latin_chars: int = 42,
    max_cjk_chars: int = 16,
    prefer_bottom_heavy: bool = True,
) -> dict[str, Any]:
    """Reformat SRT/WebVTT cues into balanced bottom-heavy broadcast captions."""
    is_vtt, cues = _parse_cues(subtitle)
    reformatted = 0
    out_cues: list[dict[str, Any]] = []
    for cue in cues:
        joined = " ".join(cue["body_lines"])
        balanced = balance_caption_text(joined, max_latin_chars, max_cjk_chars, prefer_bottom_heavy)
        if balanced["lines"] != cue["body_lines"]:
            reformatted += 1
        out_cues.append({**cue, "body_lines": balanced["lines"]})
    return {
        "format": "vtt" if is_vtt else "srt",
        "cue_count": len(out_cues),
        "reformatted_count": reformatted,
        "content": _render_cues(out_cues, is_vtt),
    }


def clean_caption_punctuation(subtitle: str) -> dict[str, Any]:
    """Clean duplicate spaces, stray punctuation spaces, and long ellipses."""
    is_vtt, cues = _parse_cues(subtitle)
    cleaned_count = 0
    out_cues: list[dict[str, Any]] = []
    for cue in cues:
        new_lines = [_clean_text_line(ln) for ln in cue["body_lines"]]
        if new_lines != cue["body_lines"]:
            cleaned_count += 1
        out_cues.append({**cue, "body_lines": new_lines})
    return {
        "format": "vtt" if is_vtt else "srt",
        "cue_count": len(out_cues),
        "cleaned_count": cleaned_count,
        "content": _render_cues(out_cues, is_vtt),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object.")
    if name == "audit_caption_formatting":
        return audit_caption_formatting(**args)
    if name == "reformat_captions":
        return reformat_captions(**args)
    if name == "balance_caption_text":
        return balance_caption_text(**args)
    if name == "clean_caption_punctuation":
        return clean_caption_punctuation(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Broadcast Caption Line-Break & Styling QA CLI")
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
