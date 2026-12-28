"""Pure-stdlib negotiation thread tracker for offers, concessions, BATNA/ZOPA, and open terms."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-negotiation-batna"

_AMOUNT_RE = re.compile(r"\$?\s*(\d{1,3}(?:,\d{3})*(?:\.\d+)?|\d+(?:\.\d+)?)\s*(k|m|%|days?|months?|years?|天|个月|年|万)?", re.IGNORECASE)
_CONCESSION_RE = re.compile(r"\b(?:willing to|we can offer|come down to|move up to|concede|flexible on|drop to|lower to|raise to)\b|愿意|可以降到|可以提到|让步|妥协|放宽", re.IGNORECASE)
_TRADEOFF_RE = re.compile(r"\b(?:if you|in exchange for|provided that|in return for|as long as)\b|如果你们|前提是|作为交换|换取|只要", re.IGNORECASE)
_POSITION_RE = re.compile(r"\b(?:must have|cannot accept|non-negotiable|minimum|maximum|ceiling|floor|walk away)\b|底线|必须|不能接受|不可谈判|上限|下限", re.IGNORECASE)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "extract_negotiation_signals",
        "description": "Extract offers, numeric amounts, concessions, trade-offs, and hard positions from turns.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "turns": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["turns"],
        },
    },
    {
        "name": "track_concession_ledger",
        "description": "Compute numeric concession deltas per party and flag unreciprocated gives.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "offers": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["offers"],
        },
    },
    {
        "name": "evaluate_zopa_batna",
        "description": "Evaluate Zone of Possible Agreement (ZOPA) overlap and midpoint against buyer/seller walk-aways.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "buyer_max": {"type": "number"},
                "seller_min": {"type": "number"},
                "buyer_batna": {"type": "number"},
                "seller_batna": {"type": "number"},
            },
            "required": ["buyer_max", "seller_min"],
        },
    },
    {
        "name": "summarize_open_terms",
        "description": "Classify negotiation terms as agreed, disputed, or pending across parties.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "terms": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["terms"],
        },
    },
    {
        "name": "render_negotiation_brief",
        "description": "Render a concession ledger or open-terms summary as Markdown or JSON.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "payload": {"type": "object"},
                "fmt": {"type": "string", "enum": ["markdown", "json"]},
                "title": {"type": "string"},
            },
            "required": ["payload"],
        },
    },
]


def _parse_numeric_value(raw: str) -> float | None:
    m = _AMOUNT_RE.search(raw)
    if not m:
        return None
    val = float(m.group(1).replace(",", ""))
    unit = (m.group(2) or "").lower()
    if unit == "k":
        val *= 1000.0
    elif unit == "m":
        val *= 1_000_000.0
    elif unit == "万":
        val *= 10_000.0
    return val


def extract_negotiation_signals(turns: list[dict[str, Any]]) -> dict[str, Any]:
    """Extract offers, trade-offs, concessions, and positions from conversation turns."""
    if not isinstance(turns, list) or not turns:
        raise ValueError("turns must be a non-empty list of objects")
    signals: list[dict[str, Any]] = []
    counts: dict[str, int] = {"concession": 0, "tradeoff": 0, "position": 0, "offer": 0}

    for idx, turn in enumerate(turns):
        if not isinstance(turn, dict):
            continue
        party = str(turn.get("party") or turn.get("speaker") or turn.get("role") or "Unknown").strip()
        text = str(turn.get("content", "")).strip()
        if not text:
            continue
        amount = _parse_numeric_value(text)
        kinds: list[str] = []
        if _CONCESSION_RE.search(text):
            kinds.append("concession")
        if _TRADEOFF_RE.search(text):
            kinds.append("tradeoff")
        if _POSITION_RE.search(text):
            kinds.append("position")
        if amount is not None and (kinds or any(w in text.lower() for w in ("offer", "price", "term", "days", "month", "year", "报价"))):
            kinds.append("offer")
        for k in kinds:
            counts[k] = counts.get(k, 0) + 1
        if kinds:
            signals.append({
                "turn_index": idx,
                "party": party,
                "kinds": kinds,
                "numeric_value": amount,
                "excerpt": text[:160],
            })

    return {
        "turn_count": len(turns),
        "signal_count": len(signals),
        "counts": counts,
        "signals": signals,
    }


def track_concession_ledger(offers: list[dict[str, Any]]) -> dict[str, Any]:
    """Track numeric offer progression, concession deltas, and unreciprocated gives per term."""
    if not isinstance(offers, list) or not offers:
        raise ValueError("offers must be a non-empty list of objects")

    by_term: dict[str, list[dict[str, Any]]] = {}
    for off in offers:
        if not isinstance(off, dict):
            continue
        term = str(off.get("term", "price")).strip()
        party = str(off.get("party", "party")).strip()
        val = float(off["value"])
        by_term.setdefault(term, []).append({"party": party, "value": val, "note": str(off.get("note", ""))})

    term_summaries: dict[str, Any] = {}
    unreciprocated: list[dict[str, Any]] = []

    for term, history in by_term.items():
        party_moves: dict[str, list[float]] = {}
        concessions: list[dict[str, Any]] = []
        prev_conceder: str | None = None
        for entry in history:
            p = entry["party"]
            v = entry["value"]
            prev_vals = party_moves.setdefault(p, [])
            if prev_vals:
                delta = round(v - prev_vals[-1], 4)
                if delta != 0:
                    rec = {"term": term, "party": p, "from": prev_vals[-1], "to": v, "delta": delta}
                    concessions.append(rec)
                    if prev_conceder == p:
                        unreciprocated.append({"term": term, "party": p, "consecutive_move": rec})
                    prev_conceder = p
            prev_vals.append(v)

        latest = {p: vals[-1] for p, vals in party_moves.items()}
        gap = round(max(latest.values()) - min(latest.values()), 4) if len(latest) >= 2 else 0.0
        term_summaries[term] = {
            "latest_offers": latest,
            "current_gap": gap,
            "concession_count": len(concessions),
            "concessions": concessions,
        }

    return {
        "term_count": len(term_summaries),
        "unreciprocated_count": len(unreciprocated),
        "unreciprocated_gives": unreciprocated,
        "terms": term_summaries,
    }


def evaluate_zopa_batna(
    buyer_max: float,
    seller_min: float,
    buyer_batna: float | None = None,
    seller_batna: float | None = None,
) -> dict[str, Any]:
    """Compute Zone of Possible Agreement (ZOPA) overlap and midpoint anchor."""
    b_max = float(buyer_max)
    s_min = float(seller_min)
    zopa_exists = b_max >= s_min
    spread = round(b_max - s_min, 2)
    midpoint = round((b_max + s_min) / 2.0, 2) if zopa_exists else None

    if zopa_exists:
        advice = f"ZOPA open between {s_min:,.2f} and {b_max:,.2f}; anchor near {midpoint:,.2f}."
    else:
        advice = f"No ZOPA overlap (shortfall of {abs(spread):,.2f}); expand scope or use BATNA."

    return {
        "buyer_max": b_max,
        "seller_min": s_min,
        "buyer_batna": buyer_batna,
        "seller_batna": seller_batna,
        "zopa_exists": zopa_exists,
        "zopa_width": max(0.0, spread),
        "shortfall": abs(spread) if not zopa_exists else 0.0,
        "midpoint": midpoint,
        "advice": advice,
    }


def summarize_open_terms(terms: list[dict[str, Any]]) -> dict[str, Any]:
    """Group negotiation terms into agreed, disputed, and pending buckets."""
    if not isinstance(terms, list) or not terms:
        raise ValueError("terms must be a non-empty list of objects")
    buckets: dict[str, list[dict[str, Any]]] = {"agreed": [], "disputed": [], "pending": []}
    for t in terms:
        if not isinstance(t, dict) or not t.get("name"):
            continue
        status = str(t.get("status", "pending")).strip().lower()
        if status not in buckets:
            status = "pending"
        buckets[status].append({
            "name": str(t["name"]).strip(),
            "buyer_position": t.get("buyer_position"),
            "seller_position": t.get("seller_position"),
            "agreed_value": t.get("agreed_value"),
        })
    return {
        "total_terms": sum(len(v) for v in buckets.values()),
        "agreed_count": len(buckets["agreed"]),
        "disputed_count": len(buckets["disputed"]),
        "pending_count": len(buckets["pending"]),
        "ready_to_close": len(buckets["disputed"]) == 0 and len(buckets["pending"]) == 0,
        **buckets,
    }


def render_negotiation_brief(
    payload: dict[str, Any],
    fmt: str = "markdown",
    title: str = "Negotiation Brief",
) -> dict[str, Any]:
    """Render a negotiation ledger, ZOPA check, or open-terms summary as Markdown or JSON."""
    if not isinstance(payload, dict):
        raise ValueError("payload must be an object")
    if fmt not in ("markdown", "json"):
        raise ValueError("fmt must be 'markdown' or 'json'")
    if fmt == "json":
        return {"format": "json", "rendered": json.dumps({"title": title, **payload}, ensure_ascii=False, indent=2)}

    lines = [f"# {title}", ""]
    if "zopa_exists" in payload:
        lines.append(f"- **ZOPA Exists**: {payload['zopa_exists']} | **Midpoint**: {payload.get('midpoint')}")
        lines.append(f"- **Advice**: {payload.get('advice', '')}")
    elif "terms" in payload:
        lines.append(f"- **Terms**: {payload.get('term_count', 0)} | **Unreciprocated Gives**: {payload.get('unreciprocated_count', 0)}")
        for term, info in payload["terms"].items():
            lines.append(f"- **{term}**: gap `{info['current_gap']}`, concessions `{info['concession_count']}`, latest `{info['latest_offers']}`")
    else:
        lines.append(f"- **Agreed**: {payload.get('agreed_count', 0)} | **Disputed**: {payload.get('disputed_count', 0)} | **Pending**: {payload.get('pending_count', 0)}")
    return {"format": "markdown", "rendered": "\n".join(lines)}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    payload = {} if args is None else args
    if not isinstance(payload, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": "args must be an object"}
    try:
        if name == "extract_negotiation_signals":
            result = extract_negotiation_signals(payload["turns"])
        elif name == "track_concession_ledger":
            result = track_concession_ledger(payload["offers"])
        elif name == "evaluate_zopa_batna":
            result = evaluate_zopa_batna(
                float(payload["buyer_max"]),
                float(payload["seller_min"]),
                float(payload["buyer_batna"]) if payload.get("buyer_batna") is not None else None,
                float(payload["seller_batna"]) if payload.get("seller_batna") is not None else None,
            )
        elif name == "summarize_open_terms":
            result = summarize_open_terms(payload["terms"])
        elif name == "render_negotiation_brief":
            result = render_negotiation_brief(
                payload["payload"],
                str(payload.get("fmt", "markdown")),
                str(payload.get("title", "Negotiation Brief")),
            )
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Negotiation offer, concession, and BATNA/ZOPA tracker")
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
