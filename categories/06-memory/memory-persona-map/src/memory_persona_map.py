"""Pure-stdlib user-preference and persona attribute reconciler."""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections import defaultdict
from typing import Any

PLUGIN_ID = "superai-memory-persona-map"

_ORIGIN_WEIGHT: dict[str, float] = {
    "pinned": 1.6,
    "explicit": 1.25,
    "inferred": 0.80,
    "default": 0.50,
}

_OPPOSING_VALUES: tuple[tuple[str, str], ...] = (
    ("concise", "verbose"),
    ("brief", "detailed"),
    ("formal", "casual"),
    ("dark", "light"),
    ("enabled", "disabled"),
    ("yes", "no"),
    ("true", "false"),
    ("allow", "deny"),
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "reconcile_traits",
        "description": "Reconcile explicit, inferred, and pinned traits with confidence decay into a canonical persona profile.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "traits": {"type": "array", "items": {"type": "object"}},
                "half_life_days": {"type": "number"},
                "min_score": {"type": "number"},
            },
            "required": ["traits"],
        },
    },
    {
        "name": "detect_contradictions",
        "description": "Detect conflicting trait values and opposite-polarity preferences.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "traits": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["traits"],
        },
    },
    {
        "name": "render_profile",
        "description": "Render a compact persona profile summary block within a token budget.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "traits": {"type": "array", "items": {"type": "object"}},
                "max_tokens": {"type": "integer"},
                "format": {"type": "string", "enum": ["markdown", "kv"]},
                "half_life_days": {"type": "number"},
                "min_score": {"type": "number"},
            },
            "required": ["traits"],
        },
    },
    {
        "name": "diff_profiles",
        "description": "Compare two reconciled profile dicts into added, removed, and changed traits.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "baseline": {"type": "object"},
                "updated": {"type": "object"},
            },
            "required": ["baseline", "updated"],
        },
    },
    {
        "name": "explain_trait",
        "description": "Explain candidate scores and winner selection for a single persona trait key.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "traits": {"type": "array", "items": {"type": "object"}},
                "key": {"type": "string"},
                "half_life_days": {"type": "number"},
            },
            "required": ["traits", "key"],
        },
    },
]


def _normalize_traits(traits: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(traits, list):
        raise ValueError("traits must be a list")
    out: list[dict[str, Any]] = []
    for idx, raw in enumerate(traits):
        if not isinstance(raw, dict):
            raise ValueError(f"Trait at index {idx} must be an object")
        key = str(raw.get("key", "")).strip().lower()
        val = raw.get("value")
        if not key or val is None or str(val).strip() == "":
            raise ValueError(f"Trait at index {idx} requires non-empty key and value")
        origin = str(raw.get("origin", "inferred") or "inferred").strip().lower()
        if origin not in _ORIGIN_WEIGHT:
            raise ValueError(f"Unsupported trait origin: {origin!r}")
        pinned = bool(raw.get("pinned", False)) or origin == "pinned"
        conf = max(0.0, min(1.0, float(raw.get("confidence", 0.7))))
        age_days = max(0.0, float(raw.get("age_days", 0.0)))
        out.append({
            "id": str(raw.get("id", f"tr-{idx + 1}")),
            "key": key,
            "value": str(val).strip(),
            "value_norm": str(val).strip().lower(),
            "origin": "pinned" if pinned else origin,
            "pinned": pinned,
            "confidence": conf,
            "age_days": age_days,
            "category": str(raw.get("category", "general") or "general").strip().lower(),
        })
    return out


def _effective_score(trait: dict[str, Any], half_life_days: float) -> tuple[float, float]:
    """Return (effective_score, decay_multiplier) for a normalized trait."""
    if trait["pinned"]:
        return 1.0 + trait["confidence"], 1.0
    if trait["origin"] == "explicit":
        hl = half_life_days * 3.0
    elif trait["origin"] == "default":
        hl = half_life_days * 10.0
    else:
        hl = half_life_days
    decay = math.exp(-math.log(2.0) * trait["age_days"] / max(1.0, hl))
    score = trait["confidence"] * _ORIGIN_WEIGHT[trait["origin"]] * decay
    return round(score, 5), round(decay, 5)


def reconcile_traits(
    traits: list[dict[str, Any]],
    half_life_days: float = 60.0,
    min_score: float = 0.15,
) -> dict[str, Any]:
    """Merge explicit, inferred, and pinned traits into a canonical persona profile."""
    if half_life_days <= 0:
        raise ValueError("half_life_days must be positive")
    norm = _normalize_traits(traits)
    by_key: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for t in norm:
        by_key[t["key"]].append(t)

    profile: dict[str, dict[str, Any]] = {}
    dropped: list[dict[str, Any]] = []
    conflicts_resolved = 0
    for key, group in sorted(by_key.items()):
        scored = []
        for t in group:
            sc, dec = _effective_score(t, half_life_days)
            scored.append({**t, "effective_score": sc, "decay": dec})
        scored.sort(key=lambda r: (not r["pinned"], -r["effective_score"], r["age_days"], r["id"]))
        distinct_vals = {r["value_norm"] for r in scored}
        if len(distinct_vals) > 1:
            conflicts_resolved += 1
        winner = scored[0]
        if not winner["pinned"] and winner["effective_score"] < min_score:
            dropped.append({"key": key, "value": winner["value"], "effective_score": winner["effective_score"]})
            continue
        profile[key] = {
            "key": key,
            "value": winner["value"],
            "origin": winner["origin"],
            "pinned": winner["pinned"],
            "confidence": round(winner["confidence"], 4),
            "effective_score": winner["effective_score"],
            "decay": winner["decay"],
            "category": winner["category"],
            "candidate_count": len(scored),
            "had_conflict": len(distinct_vals) > 1,
        }

    return {
        "input_count": len(norm),
        "attribute_count": len(profile),
        "dropped_count": len(dropped),
        "conflicts_resolved": conflicts_resolved,
        "dropped": dropped,
        "profile": profile,
    }


def detect_contradictions(traits: list[dict[str, Any]]) -> dict[str, Any]:
    """Detect conflicting values and opposing-polarity preferences."""
    norm = _normalize_traits(traits)
    by_key: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for t in norm:
        by_key[t["key"]].append(t)
    opp_lookup = {frozenset((a, b)) for a, b in _OPPOSING_VALUES}
    contradictions = []
    for key, group in sorted(by_key.items()):
        vals = sorted({t["value_norm"] for t in group})
        if len(vals) <= 1:
            continue
        polarity_clash = any(
            frozenset((vals[i], vals[j])) in opp_lookup
            for i in range(len(vals))
            for j in range(i + 1, len(vals))
        )
        origins = sorted({t["origin"] for t in group})
        contradictions.append({
            "key": key,
            "values": vals,
            "origins": origins,
            "has_pinned_override": any(t["pinned"] for t in group),
            "polarity_clash": polarity_clash,
            "severity": "high" if polarity_clash else "medium",
        })
    return {
        "total_keys": len(by_key),
        "contradiction_count": len(contradictions),
        "contradictions": contradictions,
    }


def _est_tokens(text: str) -> int:
    return max(1, math.ceil(len(text.encode("utf-8")) / 4))


def render_profile(
    traits: list[dict[str, Any]],
    max_tokens: int = 120,
    fmt: str = "markdown",
    half_life_days: float = 60.0,
    min_score: float = 0.15,
) -> dict[str, Any]:
    """Render a compact persona profile summary capped by max_tokens."""
    if max_tokens < 8:
        raise ValueError("max_tokens must be >= 8")
    if fmt not in ("markdown", "kv"):
        raise ValueError("format must be 'markdown' or 'kv'")
    rec = reconcile_traits(traits, half_life_days=half_life_days, min_score=min_score)
    items = sorted(
        rec["profile"].values(),
        key=lambda r: (not r["pinned"], -r["effective_score"], r["key"]),
    )
    lines: list[str] = []
    used = 0
    included = 0
    for item in items:
        prefix = "*" if item["pinned"] else "-"
        line = (
            f"{prefix} {item['key']}: {item['value']} ({item['origin']})"
            if fmt == "markdown"
            else f"{item['key']}={item['value']}"
        )
        cost = _est_tokens(line + "\n")
        if used + cost > max_tokens and included > 0:
            break
        lines.append(line)
        used += cost
        included += 1

    return {
        "format": fmt,
        "max_tokens": max_tokens,
        "estimated_tokens": used,
        "included_count": included,
        "omitted_count": len(items) - included,
        "text": "\n".join(lines),
    }


def diff_profiles(baseline: dict[str, Any], updated: dict[str, Any]) -> dict[str, Any]:
    """Compare two profile mappings into added, removed, and changed traits."""
    if not isinstance(baseline, dict) or not isinstance(updated, dict):
        raise ValueError("baseline and updated must be objects")

    def extract_val(entry: Any) -> str:
        return str(entry.get("value", "")) if isinstance(entry, dict) else str(entry)

    all_keys = sorted(set(baseline).union(updated))
    added = []
    removed = []
    changed = []
    for k in all_keys:
        if k not in baseline:
            added.append({"key": k, "value": extract_val(updated[k])})
        elif k not in updated:
            removed.append({"key": k, "value": extract_val(baseline[k])})
        else:
            bv, uv = extract_val(baseline[k]), extract_val(updated[k])
            if bv != uv:
                changed.append({"key": k, "old_value": bv, "new_value": uv})
    return {
        "added_count": len(added),
        "removed_count": len(removed),
        "changed_count": len(changed),
        "added": added,
        "removed": removed,
        "changed": changed,
    }


def explain_trait(
    traits: list[dict[str, Any]],
    key: str,
    half_life_days: float = 60.0,
) -> dict[str, Any]:
    """Return full candidate scoring breakdown for one persona trait key."""
    target_key = str(key).strip().lower()
    norm = [t for t in _normalize_traits(traits) if t["key"] == target_key]
    if not norm:
        raise ValueError(f"No traits found for key: {target_key}")
    rows = []
    for t in norm:
        sc, dec = _effective_score(t, half_life_days)
        rows.append({
            "id": t["id"],
            "value": t["value"],
            "origin": t["origin"],
            "pinned": t["pinned"],
            "confidence": t["confidence"],
            "age_days": t["age_days"],
            "decay": dec,
            "effective_score": sc,
        })
    rows.sort(key=lambda r: (not r["pinned"], -r["effective_score"], r["age_days"], r["id"]))
    return {"key": target_key, "winner": rows[0], "candidates": rows}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "reconcile_traits":
            result = reconcile_traits(
                args["traits"],
                half_life_days=float(args.get("half_life_days", 60.0)),
                min_score=float(args.get("min_score", 0.15)),
            )
        elif tool_name == "detect_contradictions":
            result = detect_contradictions(args["traits"])
        elif tool_name == "render_profile":
            result = render_profile(
                args["traits"],
                max_tokens=int(args.get("max_tokens", 120)),
                fmt=str(args.get("format", "markdown")),
                half_life_days=float(args.get("half_life_days", 60.0)),
                min_score=float(args.get("min_score", 0.15)),
            )
        elif tool_name == "diff_profiles":
            result = diff_profiles(args["baseline"], args["updated"])
        elif tool_name == "explain_trait":
            result = explain_trait(
                args["traits"],
                args["key"],
                half_life_days=float(args.get("half_life_days", 60.0)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="User persona attribute reconciler")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for the tool")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        payload = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(parsed.tool, payload)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
