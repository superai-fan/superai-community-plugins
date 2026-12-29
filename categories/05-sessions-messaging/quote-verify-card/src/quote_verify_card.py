"""Quote Verify Card: pull-quote extractor, exact/ellipsis span verifier, attribution & card fit QA."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-quote-verify-card"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "extract_pull_quotes",
        "description": "Extract and rank crisp pull-quotes from a speaker-tagged or plain transcript.",
        "parameters": {
            "type": "object",
            "properties": {
                "transcript": {"type": "string", "description": "Source transcript text."},
                "max_quotes": {"type": "integer", "description": "Maximum quotes to return (default 5)."},
                "max_chars": {"type": "integer", "description": "Preferred max length per quote (default 180)."},
            },
            "required": ["transcript"],
        },
    },
    {
        "name": "verify_quote_span",
        "description": "Verify that a quote (with optional ellipsis) matches an exact ordered span and speaker in the transcript.",
        "parameters": {
            "type": "object",
            "properties": {
                "transcript": {"type": "string", "description": "Full source transcript text."},
                "quote": {"type": "string", "description": "Candidate quote text (may include ... or …)."},
                "speaker": {"type": "string", "description": "Optional expected speaker attribution."},
            },
            "required": ["transcript", "quote"],
        },
    },
    {
        "name": "score_quote_card_fit",
        "description": "Score quote length fit, readability, and attribution polish for a target card preset.",
        "parameters": {
            "type": "object",
            "properties": {
                "quote": {"type": "string", "description": "Quote string."},
                "speaker": {"type": "string", "description": "Optional speaker attribution."},
                "preset": {"type": "string", "enum": ["badge", "slide", "testimonial", "post"], "description": "Target card format."},
            },
            "required": ["quote"],
        },
    },
    {
        "name": "verify_quote_batch",
        "description": "Batch-verify multiple quote/speaker cards against a source transcript.",
        "parameters": {
            "type": "object",
            "properties": {
                "transcript": {"type": "string", "description": "Source transcript text."},
                "cards": {"type": "array", "description": "List of objects with quote and optional speaker/preset."},
            },
            "required": ["transcript", "cards"],
        },
    },
    {
        "name": "render_quote_cards",
        "description": "Verify a batch of quote cards and render Markdown blockquotes or JSON card payloads.",
        "parameters": {
            "type": "object",
            "properties": {
                "transcript": {"type": "string", "description": "Source transcript text."},
                "cards": {"type": "array", "description": "Quote card objects."},
                "format": {"type": "string", "enum": ["markdown", "json"], "description": "Output format."},
            },
            "required": ["transcript", "cards"],
        },
    },
]

_PRESET_LIMITS: dict[str, tuple[int, int]] = {
    "badge": (20, 90),
    "slide": (35, 160),
    "testimonial": (45, 240),
    "post": (40, 280),
}
_LINE_SPEAKER_RE = re.compile(r"^\s*([A-Za-z\u4e00-\u9fff][A-Za-z0-9_\u4e00-\u9fff .'-]{0,28})\s*[:：]\s*(.+?)\s*$")
_ELLIPSIS_RE = re.compile(r"\s*(?:\.{3,}|…)\s*")
_INSIGHT_RE = re.compile(r"(?:\d+(?:\.\d+)?%|\d+\s*(?:ms|s|min|h|x|倍)|\b(?:cut|reduced|doubled|saved|improved|fastest|biggest|key|lesson|truth|never|always|learned|result|impact)\b|降低|提升|节省|翻倍|缩短|关键|教训|核心|结论|效果)", re.IGNORECASE)
_WS_RE = re.compile(r"\s+")


def _strip_outer_quotes(text: str) -> str:
    s = text.strip()
    pairs = [('"', '"'), ("'", "'"), ("“", "”"), ("「", "」")]
    for left, right in pairs:
        if len(s) >= 2 and s.startswith(left) and s.endswith(right):
            s = s[1:-1].strip()
    return s


def _parse_transcript_lines(transcript: str) -> list[dict[str, Any]]:
    segments: list[dict[str, Any]] = []
    offset = 0
    for raw_line in transcript.splitlines(keepends=True):
        stripped = raw_line.rstrip("\r\n")
        m = _LINE_SPEAKER_RE.match(stripped)
        if m:
            speaker = m.group(1).strip()
            body = m.group(2).strip()
            body_start = offset + m.start(2)
        else:
            speaker = ""
            body = stripped.strip()
            body_start = offset + (len(stripped) - len(stripped.lstrip()))
        if body:
            segments.append({
                "speaker": speaker,
                "text": body,
                "start": body_start,
                "end": body_start + len(body),
            })
        offset += len(raw_line)
    return segments


def _speaker_at_offset(segments: list[dict[str, Any]], pos: int) -> str:
    for seg in segments:
        if seg["start"] <= pos < seg["end"]:
            return seg["speaker"]
    return ""


def _build_norm_map(text: str) -> tuple[str, list[int]]:
    norm_chars: list[str] = []
    idx_map: list[int] = []
    in_ws = False
    for idx, ch in enumerate(text):
        if ch.isspace():
            if not in_ws and norm_chars:
                norm_chars.append(" ")
                idx_map.append(idx)
            in_ws = True
        else:
            in_ws = False
            norm_chars.append(ch)
            idx_map.append(idx)
    while norm_chars and norm_chars[-1] == " ":
        norm_chars.pop()
        idx_map.pop()
    return "".join(norm_chars), idx_map


def verify_quote_span(transcript: str, quote: str, speaker: str | None = None) -> dict[str, Any]:
    if not isinstance(transcript, str) or not isinstance(quote, str):
        raise ValueError("transcript and quote must be strings.")
    if not transcript.strip():
        raise ValueError("transcript must be non-empty.")
    clean_q = _strip_outer_quotes(quote)
    if not clean_q:
        raise ValueError("quote must be non-empty.")

    segments = _parse_transcript_lines(transcript)
    expected_speaker = (speaker or "").strip()

    # 1. Exact substring match
    exact_pos = transcript.find(clean_q)
    if exact_pos != -1:
        end_pos = exact_pos + len(clean_q)
        actual_speaker = _speaker_at_offset(segments, exact_pos)
        attr_ok = (not expected_speaker) or (actual_speaker.lower() == expected_speaker.lower())
        return {
            "verified": attr_ok,
            "match_mode": "exact",
            "span": [exact_pos, end_pos],
            "matched_segments": 1,
            "expected_speaker": expected_speaker or None,
            "actual_speaker": actual_speaker or None,
            "attribution_match": attr_ok,
            "ellipsis_used": False,
            "issues": [] if attr_ok else ["speaker_mismatch"],
        }

    # 2. Whitespace-normalized match
    norm_t, idx_map = _build_norm_map(transcript)
    norm_q = _WS_RE.sub(" ", clean_q).strip()
    norm_pos = norm_t.find(norm_q)
    if norm_pos != -1 and "..." not in clean_q and "…" not in clean_q:
        start_orig = idx_map[norm_pos]
        end_orig = idx_map[norm_pos + len(norm_q) - 1] + 1
        actual_speaker = _speaker_at_offset(segments, start_orig)
        attr_ok = (not expected_speaker) or (actual_speaker.lower() == expected_speaker.lower())
        return {
            "verified": attr_ok,
            "match_mode": "normalized_exact",
            "span": [start_orig, end_orig],
            "matched_segments": 1,
            "expected_speaker": expected_speaker or None,
            "actual_speaker": actual_speaker or None,
            "attribution_match": attr_ok,
            "ellipsis_used": False,
            "issues": [] if attr_ok else ["speaker_mismatch"],
        }

    # 3. Ordered ellipsis span match
    parts = [p.strip() for p in _ELLIPSIS_RE.split(clean_q) if p.strip()]
    if len(parts) >= 2:
        cursor = 0
        spans: list[tuple[int, int]] = []
        matched_all = True
        for part in parts:
            np = _WS_RE.sub(" ", part).strip()
            pos = norm_t.find(np, cursor)
            if pos == -1:
                matched_all = False
                break
            spans.append((idx_map[pos], idx_map[pos + len(np) - 1] + 1))
            cursor = pos + len(np)
        if matched_all:
            first_start = spans[0][0]
            last_end = spans[-1][1]
            speakers_hit = {_speaker_at_offset(segments, s[0]) for s in spans if _speaker_at_offset(segments, s[0])}
            actual_speaker = _speaker_at_offset(segments, first_start)
            cross_speaker = len(speakers_hit) > 1
            attr_ok = (not expected_speaker) or (actual_speaker.lower() == expected_speaker.lower())
            issues: list[str] = []
            if not attr_ok:
                issues.append("speaker_mismatch")
            if cross_speaker:
                issues.append("cross_speaker_ellipsis")
            return {
                "verified": attr_ok and not cross_speaker,
                "match_mode": "ellipsis_ordered",
                "span": [first_start, last_end],
                "matched_segments": len(spans),
                "expected_speaker": expected_speaker or None,
                "actual_speaker": actual_speaker or None,
                "attribution_match": attr_ok,
                "ellipsis_used": True,
                "issues": issues,
            }

    return {
        "verified": False,
        "match_mode": "not_found",
        "span": None,
        "matched_segments": 0,
        "expected_speaker": expected_speaker or None,
        "actual_speaker": None,
        "attribution_match": False,
        "ellipsis_used": ("..." in clean_q or "…" in clean_q),
        "issues": ["span_not_found_or_altered"],
    }


def extract_pull_quotes(transcript: str, max_quotes: int = 5, max_chars: int = 180) -> dict[str, Any]:
    if not isinstance(transcript, str) or not transcript.strip():
        raise ValueError("transcript must be a non-empty string.")
    candidates: list[dict[str, Any]] = []
    for seg in _parse_transcript_lines(transcript):
        sentences = re.split(r"(?<=[.!?。！？])\s*", seg["text"])
        for sent in sentences:
            s = sent.strip()
            if len(s) < 20 or len(s) > max(60, int(max_chars)):
                continue
            if s.endswith("?") or s.endswith("？"):
                continue
            insight_hits = len(_INSIGHT_RE.findall(s))
            length_bonus = 20.0 if 35 <= len(s) <= 130 else 8.0
            score = round(min(100.0, 35.0 + insight_hits * 22.0 + length_bonus + (10.0 if seg["speaker"] else 0.0)), 1)
            candidates.append({
                "quote": s,
                "speaker": seg["speaker"] or None,
                "char_len": len(s),
                "score": score,
                "span_verified": verify_quote_span(transcript, s, seg["speaker"] or None)["verified"],
            })
    candidates.sort(key=lambda c: (-c["score"], c["char_len"]))
    selected = candidates[: max(1, int(max_quotes))]
    return {"candidate_count": len(candidates), "returned_count": len(selected), "quotes": selected}


def score_quote_card_fit(quote: str, speaker: str | None = None, preset: str = "slide") -> dict[str, Any]:
    if not isinstance(quote, str) or not quote.strip():
        raise ValueError("quote must be a non-empty string.")
    key = str(preset or "slide").strip().lower()
    if key not in _PRESET_LIMITS:
        raise ValueError(f"Unknown preset '{preset}'. Use one of: {sorted(_PRESET_LIMITS)}.")
    low, high = _PRESET_LIMITS[key]
    clean = _strip_outer_quotes(quote)
    length = len(clean)
    if length > high:
        len_score = max(15.0, 100.0 - (length - high) * 1.2)
        fit_status = "too_long"
    elif length < low:
        len_score = max(45.0, 100.0 - (low - length) * 1.5)
        fit_status = "too_short"
    else:
        len_score = 100.0
        fit_status = "optimal"
    attr_score = 100.0 if (speaker and speaker.strip()) else 55.0
    polish_score = 100.0 if clean[-1] in ".!?。！？" else 80.0
    total = round(len_score * 0.65 + attr_score * 0.25 + polish_score * 0.10, 1)
    return {
        "preset": key,
        "char_len": length,
        "recommended_range": [low, high],
        "fit_status": fit_status,
        "has_attribution": bool(speaker and speaker.strip()),
        "fit_score": total,
    }


def verify_quote_batch(transcript: str, cards: list[dict[str, Any]]) -> dict[str, Any]:
    if not isinstance(cards, list) or not cards:
        raise ValueError("cards must be a non-empty list.")
    results: list[dict[str, Any]] = []
    for idx, card in enumerate(cards, start=1):
        if not isinstance(card, dict):
            raise ValueError(f"cards[{idx - 1}] must be an object.")
        q = str(card.get("quote") or "")
        spk = card.get("speaker")
        preset = str(card.get("preset") or "slide")
        ver = verify_quote_span(transcript, q, spk)
        fit = score_quote_card_fit(q, spk, preset)
        results.append({"index": idx, "quote": q, "speaker": spk, "verification": ver, "fit": fit})
    verified_count = sum(1 for r in results if r["verification"]["verified"])
    return {
        "card_count": len(results),
        "verified_count": verified_count,
        "fidelity_rate": round(verified_count / len(results), 3),
        "cards": results,
    }


def render_quote_cards(transcript: str, cards: list[dict[str, Any]], output_format: str = "markdown") -> dict[str, Any]:
    fmt = str(output_format or "markdown").strip().lower()
    if fmt not in {"markdown", "json"}:
        raise ValueError("format must be 'markdown' or 'json'.")
    batch = verify_quote_batch(transcript, cards)
    if fmt == "json":
        return {"format": "json", "report": batch}
    lines = ["# Verified Quote Cards", "", f"- **Fidelity Rate**: {batch['verified_count']}/{batch['card_count']} ({round(batch['fidelity_rate'] * 100, 1)}%)", ""]
    for item in batch["cards"]:
        badge = "VERIFIED" if item["verification"]["verified"] else "UNVERIFIED"
        mode = item["verification"]["match_mode"]
        lines.append(f"> {item['quote']}")
        lines.append(f"> — {item['speaker'] or 'Unknown'} (`{badge}`, `{mode}`, fit `{item['fit']['fit_score']}`)")
        lines.append("")
    return {"format": "markdown", "markdown": "\n".join(lines).strip(), "summary": batch}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    params = args or {}
    if not isinstance(params, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": "args must be a JSON object."}
    try:
        if name == "extract_pull_quotes":
            res = extract_pull_quotes(params.get("transcript", ""), int(params.get("max_quotes", 5)), int(params.get("max_chars", 180)))
        elif name == "verify_quote_span":
            res = verify_quote_span(params.get("transcript", ""), params.get("quote", ""), params.get("speaker"))
        elif name == "score_quote_card_fit":
            res = score_quote_card_fit(params.get("quote", ""), params.get("speaker"), params.get("preset", "slide"))
        elif name == "verify_quote_batch":
            res = verify_quote_batch(params.get("transcript", ""), params.get("cards", []))
        elif name == "render_quote_cards":
            res = render_quote_cards(params.get("transcript", ""), params.get("cards", []), params.get("format", "markdown"))
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (ValueError, TypeError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Quote Verify Card CLI")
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
