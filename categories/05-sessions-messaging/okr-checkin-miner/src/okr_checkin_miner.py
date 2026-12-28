"""OKR Check-in Miner: extract confidence, KR progress deltas, blockers, asks, and RAG rollups."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-okr-checkin-miner"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_checkin_entries",
        "description": "Parse KR identifiers, progress %, deltas, 0-1 confidence scores, blockers, and asks from check-in updates.",
        "parameters": {
            "type": "object",
            "properties": {"updates": {"type": "array", "description": "List of update strings or objects (owner, kr_id, text)."}},
            "required": ["updates"],
        },
    },
    {
        "name": "extract_blockers_and_asks",
        "description": "Extract explicit blockers and help asks across OKR check-in messages.",
        "parameters": {
            "type": "object",
            "properties": {"updates": {"type": "array", "description": "List of check-in update strings or objects."}},
            "required": ["updates"],
        },
    },
    {
        "name": "compute_checkin_deltas",
        "description": "Compare previous vs current KR check-ins to surface progress velocity and confidence drops.",
        "parameters": {
            "type": "object",
            "properties": {
                "previous": {"type": "array", "description": "Previous round check-ins."},
                "current": {"type": "array", "description": "Current round check-ins."},
            },
            "required": ["previous", "current"],
        },
    },
    {
        "name": "rollup_rag_health",
        "description": "Roll up Red/Yellow/Green health status across KRs using confidence, progress, and blocker signals.",
        "parameters": {
            "type": "object",
            "properties": {
                "updates": {"type": "array", "description": "Current check-in updates."},
                "green_confidence": {"type": "number", "description": "Min confidence for green (default 0.7)."},
                "red_confidence": {"type": "number", "description": "Max confidence for red (default 0.4)."},
            },
            "required": ["updates"],
        },
    },
    {
        "name": "render_okr_report",
        "description": "Render combined Markdown or JSON weekly OKR check-in rollup report.",
        "parameters": {
            "type": "object",
            "properties": {
                "updates": {"type": "array", "description": "Check-in updates."},
                "previous": {"type": "array", "description": "Optional previous round updates for deltas."},
                "format": {"type": "string", "enum": ["markdown", "json"], "description": "Output format."},
            },
            "required": ["updates"],
        },
    },
]

_KR_RE = re.compile(r"\b(O\d+[-.]?KR\d+|KR\s*\d+)\b", re.IGNORECASE)
_CONF_DECIMAL_RE = re.compile(r"(?:confidence|conf|信心(?:指数)?)\s*[:=：]?\s*(0(?:\.\d+)?|1(?:\.0+)?)\b", re.IGNORECASE)
_CONF_FRAC_RE = re.compile(r"(?:confidence|conf|信心(?:指数)?)\s*[:=：]?\s*(\d{1,2})\s*/\s*10\b", re.IGNORECASE)
_CONF_PCT_RE = re.compile(r"(?:confidence|conf|信心(?:指数)?)\s*[:=：]?\s*(\d{1,3})\s*%", re.IGNORECASE)
_DELTA_RE = re.compile(r"([+-]\s*\d+(?:\.\d+)?)\s*%")
_PROGRESS_RE = re.compile(r"(?:progress|进度|完成(?:度)?|kr\s*\d+\s*[:：]?)?\s*(?<![+\-\d])(\d{1,3}(?:\.\d+)?)\s*%", re.IGNORECASE)
_BLOCKER_RE = re.compile(r"(?:\b(?:blocked\s+by|blocker|waiting\s+on|stuck\s+on|risk\s*:|at\s+risk)\b|阻塞|卡点|卡在|依赖未就绪|风险\s*[:：])", re.IGNORECASE)
_NO_BLOCKER_RE = re.compile(r"(?:\bno\s+blockers?\b|none\s+blocked|无阻塞|暂无阻塞)", re.IGNORECASE)
_ASK_RE = re.compile(r"(?:\b(?:ask\s*:|need\s+(?:help|review|sign[\s-]?off|support)|could\s+@[a-z0-9_]+|help\s+needed)\b|求助|需要协助|请.{1,8}协助|支持需求)", re.IGNORECASE)


def _norm_kr(raw: str, idx: int) -> str:
    clean = re.sub(r"\s+", "", raw.upper())
    return clean if clean else f"KR{idx}"


def _extract_confidence(text: str) -> float | None:
    m_frac = _CONF_FRAC_RE.search(text)
    if m_frac:
        return round(max(0.0, min(1.0, float(m_frac.group(1)) / 10.0)), 2)
    m_pct = _CONF_PCT_RE.search(text)
    if m_pct:
        return round(max(0.0, min(1.0, float(m_pct.group(1)) / 100.0)), 2)
    m_dec = _CONF_DECIMAL_RE.search(text)
    if m_dec:
        return round(max(0.0, min(1.0, float(m_dec.group(1)))), 2)
    return None


def _extract_progress_and_delta(text: str) -> tuple[float | None, float | None]:
    delta_m = _DELTA_RE.search(text)
    delta = float(re.sub(r"\s+", "", delta_m.group(1))) if delta_m else None
    # Remove confidence percentage spans so they are not mistaken for KR progress
    cleaned = _CONF_PCT_RE.sub(" ", text)
    cleaned = _DELTA_RE.sub(" ", cleaned)
    prog_m = _PROGRESS_RE.search(cleaned)
    progress = max(0.0, min(100.0, float(prog_m.group(1)))) if prog_m else None
    return progress, delta


def parse_checkin_entries(updates: list[Any]) -> dict[str, Any]:
    if not isinstance(updates, list) or not updates:
        raise ValueError("updates must be a non-empty list.")
    entries: list[dict[str, Any]] = []
    for idx, raw in enumerate(updates, start=1):
        if isinstance(raw, dict):
            owner = str(raw.get("owner") or raw.get("speaker") or f"Owner{idx}").strip()
            text = str(raw.get("text") or raw.get("content") or "").strip()
            kr_hint = str(raw.get("kr_id") or "").strip()
            conf_override = raw.get("confidence")
            prog_override = raw.get("progress_pct")
        else:
            owner = f"Owner{idx}"
            text = str(raw).strip()
            kr_hint = ""
            conf_override = None
            prog_override = None
        if not text and conf_override is None and prog_override is None:
            continue

        kr_m = _KR_RE.search(text)
        kr_id = _norm_kr(kr_hint or (kr_m.group(1) if kr_m else f"KR{idx}"), idx)
        conf = float(conf_override) if isinstance(conf_override, (int, float)) and not isinstance(conf_override, bool) else _extract_confidence(text)
        if conf is not None:
            conf = round(max(0.0, min(1.0, conf)), 2)
        prog, delta = _extract_progress_and_delta(text)
        if isinstance(prog_override, (int, float)) and not isinstance(prog_override, bool):
            prog = round(max(0.0, min(100.0, float(prog_override))), 1)

        clauses = [c.strip() for c in re.split(r"[.;。；\n]+", text) if c.strip()]
        blockers = [c for c in clauses if _BLOCKER_RE.search(c) and not _NO_BLOCKER_RE.search(c)]
        asks = [c for c in clauses if _ASK_RE.search(c)]
        entries.append({
            "kr_id": kr_id,
            "owner": owner,
            "progress_pct": prog,
            "progress_delta_pct": delta,
            "confidence": conf,
            "blocker_count": len(blockers),
            "ask_count": len(asks),
            "blockers": blockers,
            "asks": asks,
            "text_preview": text[:120],
        })
    return {"entry_count": len(entries), "entries": entries}


def extract_blockers_and_asks(updates: list[Any]) -> dict[str, Any]:
    parsed = parse_checkin_entries(updates)
    blockers: list[dict[str, str]] = []
    asks: list[dict[str, str]] = []
    for e in parsed["entries"]:
        for b in e["blockers"]:
            blockers.append({"kr_id": e["kr_id"], "owner": e["owner"], "detail": b})
        for a in e["asks"]:
            asks.append({"kr_id": e["kr_id"], "owner": e["owner"], "detail": a})
    return {
        "blocker_count": len(blockers),
        "ask_count": len(asks),
        "blockers": blockers,
        "asks": asks,
    }


def compute_checkin_deltas(previous: list[Any], current: list[Any]) -> dict[str, Any]:
    prev_map = {e["kr_id"]: e for e in parse_checkin_entries(previous)["entries"]}
    curr_list = parse_checkin_entries(current)["entries"]
    deltas: list[dict[str, Any]] = []
    slipped = 0
    for c in curr_list:
        p = prev_map.get(c["kr_id"])
        if not p:
            deltas.append({
                "kr_id": c["kr_id"], "owner": c["owner"], "status": "new",
                "progress_change": None, "confidence_change": None,
            })
            continue
        p_chg = round(c["progress_pct"] - p["progress_pct"], 1) if (c["progress_pct"] is not None and p["progress_pct"] is not None) else None
        c_chg = round(c["confidence"] - p["confidence"], 2) if (c["confidence"] is not None and p["confidence"] is not None) else None
        if (c_chg is not None and c_chg <= -0.15) or (p_chg is not None and p_chg <= 0.0 and (c["progress_pct"] or 0.0) < 100.0):
            status = "slipping"
            slipped += 1
        elif (c_chg is not None and c_chg >= 0.1) or (p_chg is not None and p_chg >= 10.0):
            status = "accelerating"
        else:
            status = "steady"
        deltas.append({
            "kr_id": c["kr_id"], "owner": c["owner"], "status": status,
            "progress_change": p_chg, "confidence_change": c_chg,
        })
    return {"compared_count": len(deltas), "slipping_count": slipped, "deltas": deltas}


def rollup_rag_health(
    updates: list[Any],
    green_confidence: float = 0.70,
    red_confidence: float = 0.40,
) -> dict[str, Any]:
    parsed = parse_checkin_entries(updates)
    counts = {"green": 0, "yellow": 0, "red": 0}
    items: list[dict[str, Any]] = []
    conf_vals: list[float] = []

    for e in parsed["entries"]:
        conf = e["confidence"]
        if conf is not None:
            conf_vals.append(conf)
        if conf is not None and conf <= red_confidence:
            rag = "red"
        elif e["blocker_count"] > 0 and (conf is None or conf < green_confidence):
            rag = "red" if (conf is not None and conf < 0.55) else "yellow"
        elif conf is not None and conf >= green_confidence and e["blocker_count"] == 0:
            rag = "green"
        else:
            rag = "yellow"
        counts[rag] += 1
        items.append({**e, "rag": rag})

    avg_conf = round(sum(conf_vals) / len(conf_vals), 2) if conf_vals else None
    if counts["red"] > 0 and counts["red"] >= len(items) * 0.3:
        overall = "red"
    elif counts["red"] > 0 or counts["yellow"] > counts["green"]:
        overall = "yellow"
    else:
        overall = "green"
    return {
        "kr_count": len(items),
        "avg_confidence": avg_conf,
        "overall_rag": overall,
        "rag_counts": counts,
        "at_risk_krs": [i["kr_id"] for i in items if i["rag"] == "red"],
        "items": items,
    }


def render_okr_report(
    updates: list[Any],
    previous: list[Any] | None = None,
    output_format: str = "markdown",
) -> dict[str, Any]:
    fmt = str(output_format or "markdown").strip().lower()
    if fmt not in {"markdown", "json"}:
        raise ValueError("format must be 'markdown' or 'json'.")
    rollup = rollup_rag_health(updates)
    ba = extract_blockers_and_asks(updates)
    deltas = compute_checkin_deltas(previous, updates) if previous else None
    payload = {"rollup": rollup, "blockers_and_asks": ba, "deltas": deltas}
    if fmt == "json":
        return {"format": "json", "report": payload}

    lines = [
        "# Weekly OKR Check-in Rollup",
        "",
        f"- **Overall RAG**: `{rollup['overall_rag'].upper()}` (avg confidence {rollup['avg_confidence']})",
        f"- **Health Breakdown**: Green {rollup['rag_counts']['green']} | Yellow {rollup['rag_counts']['yellow']} | Red {rollup['rag_counts']['red']}",
        f"- **Blockers / Asks**: {ba['blocker_count']} blockers, {ba['ask_count']} asks",
        "",
        "| KR | Owner | Progress | Delta | Conf | RAG |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for it in rollup["items"]:
        prog_s = f"{it['progress_pct']}%" if it["progress_pct"] is not None else "-"
        d_s = f"{it['progress_delta_pct']:+.1f}%" if it["progress_delta_pct"] is not None else "-"
        c_s = f"{it['confidence']:.2f}" if it["confidence"] is not None else "-"
        lines.append(f"| {it['kr_id']} | {it['owner']} | {prog_s} | {d_s} | {c_s} | `{it['rag'].upper()}` |")
    if ba["blockers"]:
        lines.extend(["", "## Blockers", ""])
        for b in ba["blockers"]:
            lines.append(f"- **{b['kr_id']}** ({b['owner']}): {b['detail']}")
    return {"format": "markdown", "markdown": "\n".join(lines), "summary": payload}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    params = args or {}
    if not isinstance(params, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": "args must be a JSON object."}
    try:
        if name == "parse_checkin_entries":
            res = parse_checkin_entries(params.get("updates", []))
        elif name == "extract_blockers_and_asks":
            res = extract_blockers_and_asks(params.get("updates", []))
        elif name == "compute_checkin_deltas":
            res = compute_checkin_deltas(params.get("previous", []), params.get("current", []))
        elif name == "rollup_rag_health":
            res = rollup_rag_health(params.get("updates", []), float(params.get("green_confidence", 0.70)), float(params.get("red_confidence", 0.40)))
        elif name == "render_okr_report":
            res = render_okr_report(params.get("updates", []), params.get("previous"), params.get("format", "markdown"))
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (ValueError, TypeError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="OKR Check-in Miner CLI")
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
