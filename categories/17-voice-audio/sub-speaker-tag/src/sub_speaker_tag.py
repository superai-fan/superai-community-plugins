"""Pure-Python SDH/CC subtitle speaker-label, sound-cue, italics, and turn-dash QA."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-sub-speaker-tag"

_SOUND_CUE_KEYWORDS = {
    "music", "applause", "laughter", "laughing", "sigh", "sighs", "gasp", "cough",
    "footsteps", "bell", "chime", "wind", "rain", "thunder", "silence", "pause",
    "whispering", "cheering", "door", "phone", "ringing", "beeps", "static",
    "音乐", "掌声", "笑声", "叹气", "脚步声", "铃声", "雨声", "风声", "沉默",
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_sdh_subtitles",
        "description": "Audit SDH/CC SRT or WebVTT subtitles for speaker-prefix consistency, audio cues, balanced italics, and multi-speaker turn dashes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "subtitle": {"type": "string"},
                "preferred_speaker_style": {"type": "string", "enum": ["auto", "bracket", "colon"], "default": "auto"},
                "preferred_cue_style": {"type": "string", "enum": ["auto", "square", "paren"], "default": "auto"},
            },
            "required": ["subtitle"],
        },
    },
    {
        "name": "extract_speaker_inventory",
        "description": "Extract all detected speaker labels, cue counts, and casing/style inconsistencies.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "subtitle": {"type": "string"},
            },
            "required": ["subtitle"],
        },
    },
    {
        "name": "extract_audio_cues",
        "description": "Extract non-speech audio description cues ([music], (applause)) with timestamps and bracket styles.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "subtitle": {"type": "string"},
            },
            "required": ["subtitle"],
        },
    },
    {
        "name": "normalize_speaker_labels",
        "description": "Normalize speaker prefixes and non-speech audio cues to a consistent SDH style.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "subtitle": {"type": "string"},
                "speaker_style": {"type": "string", "enum": ["bracket", "colon"], "default": "bracket"},
                "cue_style": {"type": "string", "enum": ["square", "paren"], "default": "square"},
            },
            "required": ["subtitle"],
        },
    },
]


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
        start_ts = timing.split("-->", 1)[0].strip()
        body_lines = lines[t_idx + 1 :]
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


def _is_sound_cue_text(inner: str) -> bool:
    low = inner.strip().lower()
    if not low:
        return False
    tokens = re.findall(r"[a-z]+|[\u4e00-\u9fff]+", low)
    if any(tok in _SOUND_CUE_KEYWORDS for tok in tokens):
        return True
    return low.endswith(("ing", "s")) and len(low.split()) <= 3


def _detect_speaker_on_line(line: str) -> dict[str, str] | None:
    stripped = re.sub(r"</?i>", "", line, flags=re.IGNORECASE).strip()
    stripped_no_dash = re.sub(r"^[-\u2013\u2014]\s*", "", stripped)

    m_br = re.match(r"^\[([A-Za-z0-9\u4e00-\u9fff][A-Za-z0-9\u4e00-\u9fff .'\-]{0,24})\]\s+(.+)$", stripped_no_dash)
    if m_br:
        label = m_br.group(1).strip()
        if not _is_sound_cue_text(label):
            return {"raw_label": label, "style": "bracket", "line_rest": m_br.group(2)}

    m_col = re.match(r"^([A-Za-z0-9\u4e00-\u9fff][A-Za-z0-9\u4e00-\u9fff .'\-]{0,24})[:：]\s*(.+)$", stripped_no_dash)
    if m_col:
        label = m_col.group(1).strip()
        return {"raw_label": label, "style": "colon", "line_rest": m_col.group(2)}
    return None


def extract_speaker_inventory(subtitle: str) -> dict[str, Any]:
    """Extract speaker labels, counts, and casing/style inconsistencies."""
    _, cues = _parse_cues(subtitle)
    counts: dict[str, int] = {}
    styles: dict[str, set[str]] = {}
    variants: dict[str, set[str]] = {}

    for cue in cues:
        for ln in cue["body_lines"]:
            found = _detect_speaker_on_line(ln)
            if not found:
                continue
            raw = found["raw_label"]
            key = re.sub(r"\s+", " ", raw).strip().lower()
            counts[key] = counts.get(key, 0) + 1
            styles.setdefault(key, set()).add(found["style"])
            variants.setdefault(key, set()).add(raw)

    speakers = [
        {
            "canonical": k,
            "count": counts[k],
            "variants": sorted(variants[k]),
            "styles": sorted(styles[k]),
            "consistent": len(variants[k]) == 1 and len(styles[k]) == 1,
        }
        for k in sorted(counts.keys())
    ]
    return {
        "cue_count": len(cues),
        "speaker_count": len(speakers),
        "speakers": speakers,
    }


def extract_audio_cues(subtitle: str) -> dict[str, Any]:
    """Extract bracketed and parenthesized non-speech audio cues."""
    _, cues = _parse_cues(subtitle)
    found_cues: list[dict[str, Any]] = []
    style_counts = {"square": 0, "paren": 0}

    for cue in cues:
        text = cue["body_text"]
        for m in re.finditer(r"\[([^\[\]\n]{1,40})\]", text):
            inner = m.group(1).strip()
            if _is_sound_cue_text(inner):
                style_counts["square"] += 1
                found_cues.append(
                    {"cue_index": cue["index"], "start_ts": cue["start_ts"], "text": inner, "style": "square"}
                )
        for m in re.finditer(r"\(([^()\n]{1,40})\)", text):
            inner = m.group(1).strip()
            if _is_sound_cue_text(inner):
                style_counts["paren"] += 1
                found_cues.append(
                    {"cue_index": cue["index"], "start_ts": cue["start_ts"], "text": inner, "style": "paren"}
                )

    return {
        "cue_count": len(cues),
        "audio_cue_count": len(found_cues),
        "style_counts": style_counts,
        "audio_cues": found_cues,
    }


def audit_sdh_subtitles(
    subtitle: str,
    preferred_speaker_style: str = "auto",
    preferred_cue_style: str = "auto",
) -> dict[str, Any]:
    """Audit SDH/CC accessibility formatting across SRT or WebVTT subtitles."""
    if preferred_speaker_style not in {"auto", "bracket", "colon"}:
        raise ValueError(f"Unsupported preferred_speaker_style: {preferred_speaker_style}")
    if preferred_cue_style not in {"auto", "square", "paren"}:
        raise ValueError(f"Unsupported preferred_cue_style: {preferred_cue_style}")

    _, cues = _parse_cues(subtitle)
    inv = extract_speaker_inventory(subtitle)
    audio = extract_audio_cues(subtitle)
    issues: list[dict[str, Any]] = []

    sp_style_totals = {"bracket": 0, "colon": 0}
    for sp in inv["speakers"]:
        if not sp["consistent"]:
            issues.append(
                {
                    "cue_index": 0,
                    "severity": "warning",
                    "code": "inconsistent_speaker_label",
                    "detail": f"{sp['canonical']}: variants={sp['variants']}, styles={sp['styles']}",
                }
            )
    for cue in cues:
        for ln in cue["body_lines"]:
            found = _detect_speaker_on_line(ln)
            if found:
                sp_style_totals[found["style"]] += 1

    target_sp = preferred_speaker_style
    if target_sp == "auto":
        if sp_style_totals["bracket"] > 0 and sp_style_totals["colon"] > 0:
            target_sp = "bracket" if sp_style_totals["bracket"] >= sp_style_totals["colon"] else "colon"

    target_cue = preferred_cue_style
    if target_cue == "auto":
        sq = audio["style_counts"]["square"]
        pr = audio["style_counts"]["paren"]
        if sq > 0 and pr > 0:
            target_cue = "square" if sq >= pr else "paren"

    for cue in cues:
        idx = cue["index"]
        body = cue["body_text"]
        opens = len(re.findall(r"<i>", body, flags=re.IGNORECASE))
        closes = len(re.findall(r"</i>", body, flags=re.IGNORECASE))
        if opens != closes:
            issues.append(
                {
                    "cue_index": idx,
                    "severity": "error",
                    "code": "unbalanced_italics",
                    "detail": f"<i>={opens} vs </i>={closes}",
                }
            )

        line_speakers = [_detect_speaker_on_line(ln) for ln in cue["body_lines"]]
        speaker_lines = sum(1 for item in line_speakers if item is not None)
        if speaker_lines >= 2:
            dashed = sum(1 for ln in cue["body_lines"] if re.match(r"^[-\u2013\u2014]\s*\S", ln.strip()))
            if dashed < speaker_lines:
                issues.append(
                    {
                        "cue_index": idx,
                        "severity": "warning",
                        "code": "missing_turn_dash",
                        "detail": f"Multi-speaker cue ({speaker_lines} lines) missing leading '-' turn dashes.",
                    }
                )
        if target_sp in {"bracket", "colon"}:
            for item in line_speakers:
                if item is not None and item["style"] != target_sp:
                    issues.append(
                        {
                            "cue_index": idx,
                            "severity": "warning",
                            "code": "speaker_style_mismatch",
                            "detail": f"{item['raw_label']} uses {item['style']} (expected {target_sp})",
                        }
                    )

    if target_cue in {"square", "paren"}:
        for ac in audio["audio_cues"]:
            if ac["style"] != target_cue:
                issues.append(
                    {
                        "cue_index": ac["cue_index"],
                        "severity": "info",
                        "code": "audio_cue_style_mismatch",
                        "detail": f"{ac['text']} uses {ac['style']} (expected {target_cue})",
                    }
                )

    err_count = sum(1 for i in issues if i["severity"] == "error")
    warn_count = sum(1 for i in issues if i["severity"] == "warning")
    return {
        "cue_count": len(cues),
        "speaker_count": inv["speaker_count"],
        "audio_cue_count": audio["audio_cue_count"],
        "error_count": err_count,
        "warning_count": warn_count,
        "passed": err_count == 0 and warn_count == 0,
        "issues": issues,
    }


def normalize_speaker_labels(
    subtitle: str,
    speaker_style: str = "bracket",
    cue_style: str = "square",
) -> dict[str, Any]:
    """Normalize speaker tags and non-speech audio cues to a consistent SDH format."""
    if speaker_style not in {"bracket", "colon"}:
        raise ValueError(f"Unsupported speaker_style: {speaker_style}")
    if cue_style not in {"square", "paren"}:
        raise ValueError(f"Unsupported cue_style: {cue_style}")

    is_vtt, cues = _parse_cues(subtitle)
    blocks: list[str] = ["WEBVTT"] if is_vtt else []
    changes = 0

    for cue in cues:
        new_lines: list[str] = []
        for ln in cue["body_lines"]:
            updated = ln
            dash_prefix = ""
            m_dash = re.match(r"^([-\u2013\u2014]\s*)(.*)$", updated.strip())
            core = updated.strip()
            if m_dash:
                dash_prefix = "- "
                core = m_dash.group(2)

            found = _detect_speaker_on_line(core)
            if found:
                lbl = re.sub(r"\s+", " ", found["raw_label"]).strip()
                formatted = f"[{lbl}] {found['line_rest']}" if speaker_style == "bracket" else f"{lbl.upper()}: {found['line_rest']}"
                updated = dash_prefix + formatted
                if updated != ln:
                    changes += 1

            if cue_style == "square":
                def _to_sq(m: re.Match[str]) -> str:
                    nonlocal changes
                    inner = m.group(1).strip()
                    if _is_sound_cue_text(inner):
                        changes += 1
                        return f"[{inner.lower()}]"
                    return m.group(0)
                updated = re.sub(r"\(([^()\n]{1,40})\)", _to_sq, updated)
            else:
                def _to_pr(m: re.Match[str]) -> str:
                    nonlocal changes
                    inner = m.group(1).strip()
                    if _is_sound_cue_text(inner):
                        changes += 1
                        return f"({inner.lower()})"
                    return m.group(0)
                updated = re.sub(r"\[([^\[\]\n]{1,40})\]", _to_pr, updated)

            new_lines.append(updated)

        cue_lines: list[str] = []
        if cue["cue_id"]:
            cue_lines.append(cue["cue_id"])
        cue_lines.append(cue["timing"])
        cue_lines.extend(new_lines)
        blocks.append("\n".join(cue_lines))

    return {
        "format": "vtt" if is_vtt else "srt",
        "cue_count": len(cues),
        "change_count": changes,
        "content": ("\n\n".join(blocks) + "\n") if blocks else "",
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object.")
    if name == "audit_sdh_subtitles":
        return audit_sdh_subtitles(**args)
    if name == "extract_speaker_inventory":
        return extract_speaker_inventory(**args)
    if name == "extract_audio_cues":
        return extract_audio_cues(**args)
    if name == "normalize_speaker_labels":
        return normalize_speaker_labels(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Subtitle Speaker-Label & Hearing-A11y QA CLI")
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
