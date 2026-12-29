"""Pure-stdlib multi-turn conversation drift and goal-anchoring monitor."""

from __future__ import annotations

import argparse
import collections
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-topic-drift-watch"

_STOP_EN = {
    "the", "a", "an", "to", "of", "in", "on", "for", "and", "or", "is", "are", "was",
    "were", "be", "with", "at", "by", "from", "that", "this", "it", "we", "you", "i",
    "our", "your", "can", "will", "should", "let", "lets", "about", "need", "have",
}
_CJK_RE = re.compile(r"[\u4e00-\u9fff]+")
_LATIN_RE = re.compile(r"[a-z0-9]+")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "monitor_topic_drift",
        "description": "Compute rolling bilingual TF-IDF similarity against the original objective and detect off-topic excursions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "objective": {"type": "string"},
                "turns": {"type": "array", "items": {"type": "object"}},
                "anchor_keywords": {"type": "array", "items": {"type": "string"}},
                "drift_threshold": {"type": "number"},
                "window_size": {"type": "integer"},
            },
            "required": ["objective", "turns"],
        },
    },
    {
        "name": "detect_excursions",
        "description": "Identify contiguous off-topic turn spans and dominant detour keywords.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "objective": {"type": "string"},
                "turns": {"type": "array", "items": {"type": "object"}},
                "drift_threshold": {"type": "number"},
            },
            "required": ["objective", "turns"],
        },
    },
    {
        "name": "suggest_refocus_prompt",
        "description": "Generate a concise EN or ZH prompt to bring a drifting conversation back to the goal.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "objective": {"type": "string"},
                "excursion_keywords": {"type": "array", "items": {"type": "string"}},
                "language": {"type": "string", "enum": ["en", "zh"]},
            },
            "required": ["objective"],
        },
    },
    {
        "name": "compare_window_coherence",
        "description": "Compare drift and coherence metrics across two segments or runs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "objective": {"type": "string"},
                "baseline_turns": {"type": "array", "items": {"type": "object"}},
                "candidate_turns": {"type": "array", "items": {"type": "object"}},
                "drift_threshold": {"type": "number"},
            },
            "required": ["objective", "baseline_turns", "candidate_turns"],
        },
    },
    {
        "name": "render_drift_report",
        "description": "Render a drift monitoring result as Markdown or JSON.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "report": {"type": "object"},
                "fmt": {"type": "string", "enum": ["markdown", "json"]},
                "title": {"type": "string"},
            },
            "required": ["report"],
        },
    },
]


def _tokens(text: str) -> list[str]:
    out: list[str] = []
    for w in _LATIN_RE.findall(text.lower()):
        if len(w) >= 2 and w not in _STOP_EN:
            out.append(w)
    for run in _CJK_RE.findall(text):
        if len(run) == 1:
            out.append(run)
        else:
            for i in range(len(run) - 1):
                out.append(run[i : i + 2])
    return out


def _tfidf_vectors(docs: list[str]) -> tuple[list[dict[str, float]], list[list[str]]]:
    toks_list = [_tokens(d) for d in docs]
    df: collections.Counter[str] = collections.Counter()
    for t in toks_list:
        for tok in set(t):
            df[tok] += 1
    n = max(1, len(docs))
    vecs: list[dict[str, float]] = []
    for t in toks_list:
        tf = collections.Counter(t)
        total = max(1, len(t))
        vecs.append({k: (v / total) * (math.log((1 + n) / (1 + df[k])) + 1.0) for k, v in tf.items()})
    return vecs, toks_list


def _cosine(a: dict[str, float], b: dict[str, float]) -> float:
    common = set(a.keys()) & set(b.keys())
    if not common:
        return 0.0
    dot = sum(a[k] * b[k] for k in common)
    na = math.sqrt(sum(v * v for v in a.values()))
    nb = math.sqrt(sum(v * v for v in b.values()))
    return dot / (na * nb) if na and nb else 0.0


def _normalize_turns(turns: Any) -> list[dict[str, Any]]:
    if not isinstance(turns, list) or not turns:
        raise ValueError("turns must be a non-empty list")
    out: list[dict[str, Any]] = []
    for idx, t in enumerate(turns):
        if isinstance(t, str) and t.strip():
            out.append({"index": idx, "speaker": "Unknown", "content": t.strip()})
        elif isinstance(t, dict) and str(t.get("content", "")).strip():
            out.append({
                "index": int(t.get("index", idx)),
                "speaker": str(t.get("speaker") or t.get("role") or "Unknown").strip(),
                "content": str(t["content"]).strip(),
            })
    if not out:
        raise ValueError("turns contained no non-empty content")
    return out


def monitor_topic_drift(
    objective: str,
    turns: list[dict[str, Any]],
    anchor_keywords: list[str] | None = None,
    drift_threshold: float = 0.16,
    window_size: int = 2,
) -> dict[str, Any]:
    """Monitor turn-level and rolling similarity against objective and detect drift spans."""
    if not isinstance(objective, str) or not objective.strip():
        raise ValueError("objective must be a non-empty string")
    if not (0.0 <= drift_threshold <= 1.0):
        raise ValueError("drift_threshold must be between 0.0 and 1.0")
    if window_size < 1 or window_size > 6:
        raise ValueError("window_size must be between 1 and 6")

    norm_turns = _normalize_turns(turns)
    anchor_text = objective.strip()
    if anchor_keywords:
        anchor_text += " " + " ".join(str(k) for k in anchor_keywords)
    docs = [anchor_text] + [t["content"] for t in norm_turns]
    vecs, toks_list = _tfidf_vectors(docs)
    anchor_vec = vecs[0]
    anchor_toks = set(toks_list[0])
    turn_vecs = vecs[1:]
    turn_toks = toks_list[1:]

    raw_sims = [_cosine(anchor_vec, v) for v in turn_vecs]
    series: list[dict[str, Any]] = []
    excursions: list[dict[str, Any]] = []
    cur_exc: list[int] = []
    drifted_count = 0
    return_events = 0
    prev_drifted = False

    for pos, turn in enumerate(norm_turns):
        start_w = max(0, pos - window_size + 1)
        rolling = sum(raw_sims[start_w : pos + 1]) / (pos - start_w + 1)
        drifted = raw_sims[pos] < drift_threshold
        if drifted:
            drifted_count += 1
            cur_exc.append(pos)
        else:
            if prev_drifted:
                return_events += 1
                excursions.append(cur_exc)
                cur_exc = []
        prev_drifted = drifted
        series.append({
            "turn_index": turn["index"],
            "speaker": turn["speaker"],
            "similarity": round(raw_sims[pos], 3),
            "rolling_similarity": round(rolling, 3),
            "off_topic": drifted,
        })
    if cur_exc:
        excursions.append(cur_exc)

    excursion_spans: list[dict[str, Any]] = []
    for span_idx, positions in enumerate(excursions, start=1):
        detour_counter: collections.Counter[str] = collections.Counter()
        for p in positions:
            for tok in turn_toks[p]:
                if tok not in anchor_toks:
                    detour_counter[tok] += 1
        excursion_spans.append({
            "excursion_id": f"DRIFT-{span_idx:02d}",
            "start_turn_index": norm_turns[positions[0]]["index"],
            "end_turn_index": norm_turns[positions[-1]]["index"],
            "length": len(positions),
            "min_similarity": round(min(raw_sims[p] for p in positions), 3),
            "detour_keywords": [k for k, _ in detour_counter.most_common(4)],
        })

    drift_ratio = drifted_count / len(norm_turns)
    avg_sim = sum(raw_sims) / len(raw_sims)
    coherence = round(max(0.0, min(100.0, (1.0 - drift_ratio) * 65.0 + min(1.0, avg_sim * 2.0) * 35.0)), 1)
    grade = "A" if coherence >= 85 else "B" if coherence >= 70 else "C" if coherence >= 55 else "D" if coherence >= 40 else "F"
    return {
        "objective": objective.strip(),
        "turn_count": len(norm_turns),
        "drift_threshold": drift_threshold,
        "off_topic_count": drifted_count,
        "drift_ratio": round(drift_ratio, 3),
        "avg_similarity": round(avg_sim, 3),
        "return_events": return_events,
        "excursion_count": len(excursion_spans),
        "coherence_score": coherence,
        "grade": grade,
        "excursions": excursion_spans,
        "series": series,
    }


def detect_excursions(
    objective: str,
    turns: list[dict[str, Any]],
    drift_threshold: float = 0.16,
) -> dict[str, Any]:
    """Return contiguous off-topic excursion spans with detour keywords."""
    mon = monitor_topic_drift(objective, turns, drift_threshold=drift_threshold)
    return {
        "objective": mon["objective"],
        "excursion_count": mon["excursion_count"],
        "off_topic_count": mon["off_topic_count"],
        "excursions": mon["excursions"],
    }


def suggest_refocus_prompt(
    objective: str,
    excursion_keywords: list[str] | None = None,
    language: str = "en",
) -> dict[str, Any]:
    """Generate a concise EN or ZH prompt to bring a drifting conversation back to goal."""
    if not isinstance(objective, str) or not objective.strip():
        raise ValueError("objective must be a non-empty string")
    if language not in ("en", "zh"):
        raise ValueError("language must be 'en' or 'zh'")
    kws = [str(k).strip() for k in (excursion_keywords or []) if str(k).strip()][:3]
    if language == "zh":
        park = f"我们先将「{'、'.join(kws)}」记入待议列表，" if kws else ""
        prompt = f"{park}先回到当前核心目标：「{objective.strip()}」。接下来我们优先确认哪一项？"
    else:
        park = f"Let's park {', '.join(kws)} for later and " if kws else "Let's "
        prompt = f"{park}refocus on our main objective: \"{objective.strip()}\". What is the next concrete step toward it?"
    return {"language": language, "objective": objective.strip(), "prompt": prompt}


def compare_window_coherence(
    objective: str,
    baseline_turns: list[dict[str, Any]],
    candidate_turns: list[dict[str, Any]],
    drift_threshold: float = 0.16,
) -> dict[str, Any]:
    """Compare topic coherence between two conversation segments."""
    base = monitor_topic_drift(objective, baseline_turns, drift_threshold=drift_threshold)
    cand = monitor_topic_drift(objective, candidate_turns, drift_threshold=drift_threshold)
    delta = round(cand["coherence_score"] - base["coherence_score"], 1)
    return {
        "baseline_coherence": base["coherence_score"],
        "candidate_coherence": cand["coherence_score"],
        "coherence_delta": delta,
        "drift_ratio_delta": round(cand["drift_ratio"] - base["drift_ratio"], 3),
        "verdict": "more_focused" if delta > 5 else "more_drifted" if delta < -5 else "similar",
    }


def render_drift_report(
    report: dict[str, Any],
    fmt: str = "markdown",
    title: str = "Topic Drift Monitor Report",
) -> dict[str, Any]:
    """Render a drift monitoring result as Markdown or JSON."""
    if not isinstance(report, dict):
        raise ValueError("report must be an object")
    if fmt not in ("markdown", "json"):
        raise ValueError("fmt must be 'markdown' or 'json'")
    if fmt == "json":
        return {"format": "json", "rendered": json.dumps({"title": title, **report}, ensure_ascii=False, indent=2)}

    lines = [
        f"# {title}",
        f"- **Objective**: {report.get('objective', '')}",
        f"- **Coherence Score**: {report.get('coherence_score', 0)}/100 (Grade **{report.get('grade', 'N/A')}**) | **Off-topic**: {report.get('off_topic_count', 0)}/{report.get('turn_count', 0)}",
    ]
    excs = report.get("excursions", [])
    lines.append("")
    lines.append("## Off-Topic Excursions")
    if not excs:
        lines.append("- _No off-topic excursions detected._")
    else:
        for e in excs:
            kws = ", ".join(e.get("detour_keywords", []))
            lines.append(f"- **{e['excursion_id']}** turns {e['start_turn_index']}–{e['end_turn_index']} (min sim {e['min_similarity']}): {kws}")
    return {"format": "markdown", "rendered": "\n".join(lines)}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    payload = {} if args is None else args
    if not isinstance(payload, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": "args must be an object"}
    try:
        if name == "monitor_topic_drift":
            result = monitor_topic_drift(
                payload["objective"],
                payload["turns"],
                payload.get("anchor_keywords"),
                float(payload.get("drift_threshold", 0.16)),
                int(payload.get("window_size", 2)),
            )
        elif name == "detect_excursions":
            result = detect_excursions(
                payload["objective"],
                payload["turns"],
                float(payload.get("drift_threshold", 0.16)),
            )
        elif name == "suggest_refocus_prompt":
            result = suggest_refocus_prompt(
                payload["objective"],
                payload.get("excursion_keywords"),
                str(payload.get("language", "en")),
            )
        elif name == "compare_window_coherence":
            result = compare_window_coherence(
                payload["objective"],
                payload["baseline_turns"],
                payload["candidate_turns"],
                float(payload.get("drift_threshold", 0.16)),
            )
        elif name == "render_drift_report":
            result = render_drift_report(
                payload["report"],
                str(payload.get("fmt", "markdown")),
                str(payload.get("title", "Topic Drift Monitor Report")),
            )
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Conversation topic drift and goal-anchoring monitor")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON argument object")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        args_obj = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(parsed.tool, args_obj)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
