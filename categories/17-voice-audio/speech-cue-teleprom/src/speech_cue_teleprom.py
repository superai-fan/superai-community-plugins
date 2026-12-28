"""Teleprompter & Cue-Sheet Timing Studio using only Python 3.12 stdlib."""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-speech-cue-teleprom"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "build_teleprompter_cues",
        "description": "Segment a script with [pause:...], [slide:...], and *emphasis* cues into timed teleprompter blocks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "script": {"type": "string"},
                "en_wpm": {"type": "number", "default": 145.0},
                "zh_cpm": {"type": "number", "default": 230.0},
                "max_words_per_cue": {"type": "integer", "default": 28},
                "max_cjk_per_cue": {"type": "integer", "default": 42},
                "default_pause_ms": {"type": "integer", "default": 350},
            },
            "required": ["script"],
        },
    },
    {
        "name": "export_teleprompter_html",
        "description": "Render a standalone zero-CDN offline HTML teleprompter with scroll, font, and mirror controls.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "script": {"type": "string"},
                "title": {"type": "string", "default": "Teleprompter Cue Sheet"},
                "en_wpm": {"type": "number", "default": 145.0},
                "zh_cpm": {"type": "number", "default": 230.0},
                "font_size_px": {"type": "integer", "default": 44},
            },
            "required": ["script"],
        },
    },
    {
        "name": "audit_script_pacing",
        "description": "Audit teleprompter script pacing for long breath spans, pause balance, and slide dwell times.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "script": {"type": "string"},
                "target_sec": {"type": "number"},
                "en_wpm": {"type": "number", "default": 145.0},
                "zh_cpm": {"type": "number", "default": 230.0},
                "max_breath_sec": {"type": "number", "default": 12.0},
                "min_slide_dwell_sec": {"type": "number", "default": 4.0},
            },
            "required": ["script"],
        },
    },
    {
        "name": "fit_script_to_duration",
        "description": "Calculate pacing multiplier and word/character budget to fit a script to a target duration.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "script": {"type": "string"},
                "target_sec": {"type": "number"},
                "en_wpm": {"type": "number", "default": 145.0},
                "zh_cpm": {"type": "number", "default": 230.0},
            },
            "required": ["script", "target_sec"],
        },
    },
]


def _format_mmss(seconds: float) -> str:
    safe = max(0, int(round(seconds)))
    mins, secs = divmod(safe, 60)
    return f"{mins:02d}:{secs:02d}"


def _parse_pause_sec(raw: str) -> float:
    text = raw.strip().lower()
    hit_ms = re.fullmatch(r"(\d+(?:\.\d+)?)ms", text)
    if hit_ms:
        return float(hit_ms.group(1)) / 1000.0
    hit_s = re.fullmatch(r"(\d+(?:\.\d+)?)s", text)
    if hit_s:
        return float(hit_s.group(1))
    try:
        return max(0.0, float(text))
    except ValueError:
        return 0.5


def _count_units(text: str) -> tuple[int, int]:
    cjk = len(re.findall(r"[\u4e00-\u9fff]", text))
    words = len(re.findall(r"[A-Za-z0-9]+(?:'[A-Za-z]+)?", text))
    return words, cjk


def _estimate_text_sec(text: str, en_wpm: float, zh_cpm: float) -> float:
    words, cjk = _count_units(text)
    punct = len(re.findall(r"[,.;:!?，。；：！？]", text)) * 0.12
    return (words / (en_wpm / 60.0)) + (cjk / (zh_cpm / 60.0)) + punct


def _strip_markers(text: str) -> str:
    cleaned = re.sub(r"\[(?:pause|slide):[^\]]+\]", " ", text, flags=re.IGNORECASE)
    cleaned = cleaned.replace("*", "")
    return re.sub(r"\s+", " ", cleaned).strip()


def _split_long_sentence(text: str, max_words: int, max_cjk: int) -> list[str]:
    words, cjk = _count_units(text)
    if words <= max_words and cjk <= max_cjk:
        return [text.strip()]
    pieces = re.split(r"(?<=[,;:，；：])\s*", text.strip())
    chunks: list[str] = []
    cur = ""
    for piece in pieces:
        candidate = f"{cur} {piece}".strip() if cur else piece
        cw, cc = _count_units(candidate)
        if cur and (cw > max_words or cc > max_cjk):
            chunks.append(cur.strip())
            cur = piece
        else:
            cur = candidate
    if cur.strip():
        chunks.append(cur.strip())
    return chunks or [text.strip()]


def build_teleprompter_cues(
    script: str,
    en_wpm: float = 145.0,
    zh_cpm: float = 230.0,
    max_words_per_cue: int = 28,
    max_cjk_per_cue: int = 42,
    default_pause_ms: int = 350,
) -> dict[str, Any]:
    """Segment a voiceover script with inline markers into timed teleprompter cues."""
    if not isinstance(script, str) or not script.strip():
        raise ValueError("script must be a non-empty string.")
    if en_wpm <= 0 or zh_cpm <= 0:
        raise ValueError("en_wpm and zh_cpm must be positive.")

    cues: list[dict[str, Any]] = []
    cursor = 0.0
    current_slide: str | None = None
    total_pause = 0.0
    total_words = 0
    total_cjk = 0
    slides_seen: list[str] = []

    raw_lines = [ln.strip() for ln in script.splitlines() if ln.strip()]
    for line in raw_lines:
        slide_match = re.search(r"\[slide:([^\]]+)\]", line, flags=re.IGNORECASE)
        if slide_match:
            current_slide = slide_match.group(1).strip()
            if current_slide not in slides_seen:
                slides_seen.append(current_slide)
        no_slide = re.sub(r"\[slide:[^\]]+\]", "", line, flags=re.IGNORECASE).strip()
        if not no_slide:
            continue

        # Handle inline pause tokens while keeping spoken clauses ordered.
        parts = re.split(r"(\[pause:[^\]]+\])", no_slide, flags=re.IGNORECASE)
        for part in parts:
            part = part.strip()
            if not part:
                continue
            pause_hit = re.fullmatch(r"\[pause:([^\]]+)\]", part, flags=re.IGNORECASE)
            if pause_hit:
                p_sec = _parse_pause_sec(pause_hit.group(1))
                total_pause += p_sec
                if cues:
                    cues[-1]["pause_after_sec"] = round(cues[-1]["pause_after_sec"] + p_sec, 3)
                    cues[-1]["end_sec"] = round(cues[-1]["end_sec"] + p_sec, 3)
                cursor += p_sec
                continue

            sentences = re.split(r"(?<=[.!?。！？])\s*", part)
            for sent in sentences:
                sent = sent.strip()
                if not sent:
                    continue
                for chunk in _split_long_sentence(sent, max_words_per_cue, max_cjk_per_cue):
                    plain = _strip_markers(chunk)
                    if not plain:
                        continue
                    emph_terms = re.findall(r"\*([^*\n]+)\*", chunk)
                    words, cjk = _count_units(plain)
                    speech_sec = max(0.6, _estimate_text_sec(plain, en_wpm, zh_cpm))
                    pause_after = default_pause_ms / 1000.0
                    start_sec = cursor
                    end_sec = start_sec + speech_sec + pause_after
                    cues.append(
                        {
                            "index": len(cues) + 1,
                            "slide": current_slide,
                            "start_sec": round(start_sec, 2),
                            "end_sec": round(end_sec, 2),
                            "start_label": _format_mmss(start_sec),
                            "speech_sec": round(speech_sec, 2),
                            "pause_after_sec": round(pause_after, 2),
                            "word_count": words,
                            "cjk_char_count": cjk,
                            "emphasis": emph_terms,
                            "raw_text": chunk,
                            "text": plain,
                        }
                    )
                    total_words += words
                    total_cjk += cjk
                    total_pause += pause_after
                    cursor = end_sec

    return {
        "cue_count": len(cues),
        "total_duration_sec": round(cursor, 2),
        "total_duration_label": _format_mmss(cursor),
        "total_pause_sec": round(total_pause, 2),
        "total_words": total_words,
        "total_cjk_chars": total_cjk,
        "slide_markers": slides_seen,
        "cues": cues,
    }


def _highlight_emphasis_html(raw_text: str) -> str:
    tokens = re.split(r"(\*[^*\n]+\*)", raw_text)
    out: list[str] = []
    for tok in tokens:
        if tok.startswith("*") and tok.endswith("*") and len(tok) > 2:
            out.append(f"<mark>{html.escape(tok[1:-1])}</mark>")
        else:
            out.append(html.escape(tok))
    return "".join(out)


def export_teleprompter_html(
    script: str,
    title: str = "Teleprompter Cue Sheet",
    en_wpm: float = 145.0,
    zh_cpm: float = 230.0,
    font_size_px: int = 44,
) -> dict[str, Any]:
    """Export a zero-CDN standalone HTML teleprompter with interactive controls."""
    plan = build_teleprompter_cues(script, en_wpm=en_wpm, zh_cpm=zh_cpm)
    blocks: list[str] = []
    for cue in plan["cues"]:
        slide_badge = (
            f'<span class="slide">SLIDE {html.escape(str(cue["slide"]))}</span>'
            if cue["slide"]
            else ""
        )
        pause_badge = (
            f'<span class="pause">PAUSE {cue["pause_after_sec"]:.1f}s</span>'
            if cue["pause_after_sec"] >= 0.8
            else ""
        )
        blocks.append(
            f'<section class="cue" data-start="{cue["start_sec"]}">'
            f'<div class="meta"><span class="ts">{cue["start_label"]}</span>{slide_badge}{pause_badge}</div>'
            f'<p>{_highlight_emphasis_html(cue["raw_text"])}</p>'
            f"</section>"
        )

    body_html = "\n".join(blocks)
    safe_title = html.escape(title)
    doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1"/>
<title>{safe_title}</title>
<style>
  :root {{ --fs: {max(18, min(96, int(font_size_px)))}px; --bg: #0f172a; --fg: #f8fafc; --muted: #94a3b8; --accent: #facc15; }}
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; background: var(--bg); color: var(--fg); font-family: system-ui, -apple-system, sans-serif; }}
  .bar {{ position: fixed; top: 0; left: 0; right: 0; display: flex; gap: 12px; align-items: center; padding: 10px 16px; background: rgba(15,23,42,0.92); border-bottom: 1px solid #334155; z-index: 10; font-size: 14px; }}
  button {{ background: #1e293b; color: var(--fg); border: 1px solid #475569; padding: 6px 12px; border-radius: 6px; cursor: pointer; }}
  main {{ max-width: 960px; margin: 0 auto; padding: 96px 32px 60vh; transition: transform 0.2s; }}
  main.mirror {{ transform: scaleX(-1); }}
  .cue {{ margin-bottom: 1.5em; padding-bottom: 0.8em; border-bottom: 1px dashed #334155; }}
  .meta {{ display: flex; gap: 10px; font-size: 14px; color: var(--muted); margin-bottom: 8px; }}
  .slide {{ background: #0284c7; color: #fff; padding: 1px 8px; border-radius: 99px; }}
  .pause {{ background: #b45309; color: #fff; padding: 1px 8px; border-radius: 99px; }}
  p {{ margin: 0; font-size: var(--fs); line-height: 1.45; }}
  mark {{ background: transparent; color: var(--accent); font-weight: 700; text-decoration: underline; }}
</style>
</head>
<body>
<div class="bar">
  <strong>{safe_title}</strong>
  <span>{plan["total_duration_label"]} ({plan["cue_count"]} cues)</span>
  <button id="toggle">Play</button>
  <label>Speed <input id="spd" type="range" min="10" max="120" value="36"/></label>
  <button id="smaller">A-</button>
  <button id="larger">A+</button>
  <button id="mirrorBtn">Mirror</button>
</div>
<main id="stage">
{body_html}
</main>
<script>
  let playing = false, timer = null, fs = {max(18, min(96, int(font_size_px)))};
  const stage = document.getElementById("stage");
  const spd = document.getElementById("spd");
  const toggle = document.getElementById("toggle");
  function setPlay(v) {{
    playing = v;
    toggle.textContent = v ? "Pause" : "Play";
    if (timer) {{ clearInterval(timer); timer = null; }}
    if (v) timer = setInterval(() => window.scrollBy(0, Number(spd.value) / 25), 40);
  }}
  toggle.onclick = () => setPlay(!playing);
  document.getElementById("mirrorBtn").onclick = () => stage.classList.toggle("mirror");
  document.getElementById("smaller").onclick = () => {{ fs = Math.max(18, fs - 4); document.documentElement.style.setProperty("--fs", fs + "px"); }};
  document.getElementById("larger").onclick = () => {{ fs = Math.min(96, fs + 4); document.documentElement.style.setProperty("--fs", fs + "px"); }};
</script>
</body>
</html>
"""
    return {
        "title": title,
        "cue_count": plan["cue_count"],
        "total_duration_sec": plan["total_duration_sec"],
        "html": doc,
    }


def audit_script_pacing(
    script: str,
    target_sec: float | None = None,
    en_wpm: float = 145.0,
    zh_cpm: float = 230.0,
    max_breath_sec: float = 12.0,
    min_slide_dwell_sec: float = 4.0,
) -> dict[str, Any]:
    """Audit teleprompter cue durations, breath spans, slide dwells, and target fit."""
    plan = build_teleprompter_cues(script, en_wpm=en_wpm, zh_cpm=zh_cpm)
    issues: list[dict[str, Any]] = []

    slide_dwell: dict[str, float] = {}
    for cue in plan["cues"]:
        if cue["speech_sec"] > max_breath_sec:
            issues.append(
                {
                    "cue": cue["index"],
                    "severity": "warning",
                    "code": "long_breath_span",
                    "detail": f"speech={cue['speech_sec']}s > {max_breath_sec}s",
                }
            )
        if cue["slide"] is not None:
            slide_dwell[cue["slide"]] = slide_dwell.get(cue["slide"], 0.0) + cue["speech_sec"] + cue["pause_after_sec"]

    for slide, dwell in slide_dwell.items():
        if dwell < min_slide_dwell_sec:
            issues.append(
                {
                    "cue": 0,
                    "severity": "warning",
                    "code": "short_slide_dwell",
                    "detail": f"slide={slide} dwell={round(dwell, 2)}s < {min_slide_dwell_sec}s",
                }
            )

    pause_ratio = (
        plan["total_pause_sec"] / plan["total_duration_sec"]
        if plan["total_duration_sec"] > 0
        else 0.0
    )
    if pause_ratio > 0.35:
        issues.append({"cue": 0, "severity": "info", "code": "high_pause_ratio", "detail": f"ratio={round(pause_ratio, 2)}"})

    if target_sec is not None and target_sec > 0:
        drift_pct = (plan["total_duration_sec"] - target_sec) / target_sec * 100.0
        if abs(drift_pct) > 15.0:
            issues.append(
                {
                    "cue": 0,
                    "severity": "warning",
                    "code": "target_duration_drift",
                    "detail": f"drift={round(drift_pct, 1)}%",
                }
            )

    return {
        "cue_count": plan["cue_count"],
        "total_duration_sec": plan["total_duration_sec"],
        "pause_ratio": round(pause_ratio, 4),
        "slide_dwell_sec": {k: round(v, 2) for k, v in slide_dwell.items()},
        "issue_count": len(issues),
        "passed": len(issues) == 0,
        "issues": issues,
    }


def fit_script_to_duration(
    script: str,
    target_sec: float,
    en_wpm: float = 145.0,
    zh_cpm: float = 230.0,
) -> dict[str, Any]:
    """Compute required pace multiplier and word/char budget to match target_sec."""
    if target_sec <= 0.0:
        raise ValueError("target_sec must be positive.")
    plan = build_teleprompter_cues(script, en_wpm=en_wpm, zh_cpm=zh_cpm)
    speech_only = max(0.1, plan["total_duration_sec"] - plan["total_pause_sec"])
    available_speech = target_sec - plan["total_pause_sec"]
    if available_speech <= 0.5:
        ratio = 0.0
        rec_en_wpm = 0.0
        rec_zh_cpm = 0.0
        verdict = "reduce_pauses"
    else:
        ratio = speech_only / available_speech
        rec_en_wpm = round(en_wpm * ratio, 1)
        rec_zh_cpm = round(zh_cpm * ratio, 1)
        if ratio > 1.25:
            verdict = "trim_script"
        elif ratio < 0.78:
            verdict = "expand_script"
        else:
            verdict = "pace_adjustable"

    delta_sec = round(target_sec - plan["total_duration_sec"], 2)
    return {
        "current_duration_sec": plan["total_duration_sec"],
        "target_duration_sec": round(float(target_sec), 2),
        "delta_sec": delta_sec,
        "pause_sec": plan["total_pause_sec"],
        "pace_multiplier": round(ratio, 3),
        "recommended_en_wpm": rec_en_wpm,
        "recommended_zh_cpm": rec_zh_cpm,
        "en_word_delta_at_base_rate": int(round(delta_sec * en_wpm / 60.0)),
        "zh_char_delta_at_base_rate": int(round(delta_sec * zh_cpm / 60.0)),
        "verdict": verdict,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for speech-cue-teleprom."""
    args = arguments or {}
    if name == "build_teleprompter_cues":
        return build_teleprompter_cues(**args)
    if name == "export_teleprompter_html":
        return export_teleprompter_html(**args)
    if name == "audit_script_pacing":
        return audit_script_pacing(**args)
    if name == "fit_script_to_duration":
        return fit_script_to_duration(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Teleprompter & Cue-Sheet Timing Studio CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print TOOL_SPEC as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments.")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>.")
    arguments = json.loads(parsed.args)
    result = handle_tool_call(parsed.tool, arguments)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
