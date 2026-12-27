"""Chat Entity Track: multi-turn entity extraction, alias resolution, timelines, and attribute drift."""

from __future__ import annotations

import argparse
from collections import defaultdict
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-chat-entity-track"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "extract_turn_entities",
        "description": "Extract people, versions, dates, projects/orgs, and ticket IDs from multi-turn EN/ZH messages.",
        "parameters": {
            "type": "object",
            "properties": {"turns": {"type": "array", "description": "List of turn dicts (role, text) or strings."}},
            "required": ["turns"],
        },
    },
    {
        "name": "resolve_entity_aliases",
        "description": "Resolve entity names and abbreviations into canonical IDs using an alias mapping.",
        "parameters": {
            "type": "object",
            "properties": {
                "mentions": {"type": "array", "description": "List of raw mention strings."},
                "aliases": {"type": "object", "description": "Map of canonical_name -> list of alias strings."},
            },
            "required": ["mentions", "aliases"],
        },
    },
    {
        "name": "build_mention_timeline",
        "description": "Build per-entity first-seen, last-seen, turn index list, and frequency across turns.",
        "parameters": {
            "type": "object",
            "properties": {
                "turns": {"type": "array", "description": "Conversation turns."},
                "aliases": {"type": "object", "description": "Optional canonical -> alias list mapping."},
            },
            "required": ["turns"],
        },
    },
    {
        "name": "detect_attribute_drift",
        "description": "Audit entity attribute assignments across turns and flag value mutations/conflicts.",
        "parameters": {
            "type": "object",
            "properties": {
                "updates": {"type": "array", "description": "List of {turn, entity, attribute, value} records."},
                "aliases": {"type": "object", "description": "Optional canonical -> alias list mapping."},
            },
            "required": ["updates"],
        },
    },
    {
        "name": "render_entity_ledger",
        "description": "Render combined Markdown or JSON entity state ledger with timeline and optional drift alerts.",
        "parameters": {
            "type": "object",
            "properties": {
                "turns": {"type": "array", "description": "Conversation turns."},
                "aliases": {"type": "object", "description": "Optional alias map."},
                "updates": {"type": "array", "description": "Optional attribute update list."},
                "format": {"type": "string", "enum": ["markdown", "json"], "description": "Output format."},
            },
            "required": ["turns"],
        },
    },
]

_MENTION_RE = re.compile(r"@([A-Za-z][A-Za-z0-9_.-]{1,30})")
_VERSION_RE = re.compile(r"\bv\d+\.\d+(?:\.\d+)?(?:-[A-Za-z0-9]+)?\b", re.IGNORECASE)
_DATE_RE = re.compile(r"\b20\d{2}-\d{2}-\d{2}\b|\b\d{4}/\d{1,2}/\d{1,2}\b")
_TICKET_RE = re.compile(r"\b(?:PR|JIRA|ISSUE|INC|SEC|DOC)[-#]\d+\b", re.IGNORECASE)
_PROJECT_RE = re.compile(r"\b(?:Project|Service|Platform|Team|Org)\s+([A-Z][A-Za-z0-9_-]{2,24})|(?:项目|服务|团队)\s*[:：]?\s*([\u4e00-\u9fffA-Za-z0-9_-]{2,16})")
_PERSON_TITLE_RE = re.compile(r"\b([A-Z][a-z]{2,16})\s+(?:said|confirmed|approved|owns|scheduled|assigned|updated)\b")
_NOT_PERSON = {"This", "That", "They", "Team", "Please", "System", "Server", "Service", "Project"}


def _build_alias_lookup(aliases: dict[str, Any] | None) -> dict[str, str]:
    lookup: dict[str, str] = {}
    if not isinstance(aliases, dict):
        return lookup
    for canon, alias_list in aliases.items():
        c_str = str(canon).strip()
        if not c_str:
            continue
        lookup[c_str.lower()] = c_str
        if isinstance(alias_list, list):
            for al in alias_list:
                a_str = str(al).strip().lower()
                if a_str:
                    lookup[a_str] = c_str
    return lookup


def _canon(name: str, lookup: dict[str, str]) -> str:
    clean = name.strip().lstrip("@")
    return lookup.get(clean.lower(), clean)


def _turn_text(entry: Any) -> tuple[str, str]:
    if isinstance(entry, dict):
        return str(entry.get("role") or entry.get("speaker") or "unknown").strip(), str(entry.get("text") or entry.get("content") or "")
    return "unknown", str(entry)


def extract_turn_entities(turns: list[Any]) -> dict[str, Any]:
    if not isinstance(turns, list) or not turns:
        raise ValueError("turns must be a non-empty list.")
    per_turn: list[dict[str, Any]] = []
    totals: dict[str, set[str]] = defaultdict(set)

    for idx, entry in enumerate(turns, start=1):
        role, text = _turn_text(entry)
        found: list[dict[str, str]] = []
        seen_turn: set[tuple[str, str]] = set()

        def add(kind: str, val: str) -> None:
            v = val.strip()
            if not v or (kind, v.lower()) in seen_turn:
                return
            seen_turn.add((kind, v.lower()))
            found.append({"kind": kind, "value": v})
            totals[kind].add(v)

        for m in _MENTION_RE.findall(text):
            add("person", m)
        for p in _PERSON_TITLE_RE.findall(text):
            if p not in _NOT_PERSON:
                add("person", p)
        for v in _VERSION_RE.findall(text):
            add("version", v.lower())
        for d in _DATE_RE.findall(text):
            add("date", d)
        for tk in _TICKET_RE.findall(text):
            add("ticket", tk.upper())
        for g1, g2 in _PROJECT_RE.findall(text):
            add("project", g1 or g2)

        per_turn.append({"turn": idx, "role": role, "entities": found})

    summary = {kind: sorted(vals) for kind, vals in sorted(totals.items())}
    return {
        "turn_count": len(per_turn),
        "entity_type_count": len(summary),
        "total_unique_entities": sum(len(v) for v in summary.values()),
        "entities_by_type": summary,
        "turns": per_turn,
    }


def resolve_entity_aliases(mentions: list[Any], aliases: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(mentions, list) or not mentions:
        raise ValueError("mentions must be a non-empty list.")
    if not isinstance(aliases, dict):
        raise ValueError("aliases must be an object.")
    lookup = _build_alias_lookup(aliases)
    resolved: list[dict[str, Any]] = []
    collapsed = 0
    for raw in mentions:
        m_str = str(raw).strip()
        target = _canon(m_str, lookup)
        was_alias = target.lower() != m_str.lstrip("@").lower()
        if was_alias:
            collapsed += 1
        resolved.append({"raw": m_str, "canonical": target, "was_alias": was_alias})
    unique_canon = sorted({r["canonical"] for r in resolved})
    return {
        "mention_count": len(resolved),
        "canonical_count": len(unique_canon),
        "aliases_resolved": collapsed,
        "canonical_entities": unique_canon,
        "resolved": resolved,
    }


def build_mention_timeline(turns: list[Any], aliases: dict[str, Any] | None = None) -> dict[str, Any]:
    extracted = extract_turn_entities(turns)
    lookup = _build_alias_lookup(aliases)
    timeline: dict[str, dict[str, Any]] = {}

    for tinfo in extracted["turns"]:
        tnum = tinfo["turn"]
        for ent in tinfo["entities"]:
            cname = _canon(ent["value"], lookup)
            key = (ent["kind"], cname)
            rec = timeline.setdefault(
                f"{ent['kind']}:{cname}",
                {"entity": cname, "kind": ent["kind"], "first_turn": tnum, "last_turn": tnum, "turns": [], "mention_count": 0},
            )
            if tnum not in rec["turns"]:
                rec["turns"].append(tnum)
            rec["last_turn"] = max(rec["last_turn"], tnum)
            rec["mention_count"] += 1
            _ = key

    entries = sorted(timeline.values(), key=lambda r: (-r["mention_count"], r["first_turn"], r["entity"]))
    return {"entity_count": len(entries), "timeline": entries}


def detect_attribute_drift(updates: list[dict[str, Any]], aliases: dict[str, Any] | None = None) -> dict[str, Any]:
    if not isinstance(updates, list) or not updates:
        raise ValueError("updates must be a non-empty list.")
    lookup = _build_alias_lookup(aliases)
    history: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)

    for idx, raw in enumerate(updates, start=1):
        if not isinstance(raw, dict):
            raise ValueError(f"updates[{idx - 1}] must be an object.")
        ent = _canon(str(raw.get("entity") or "").strip(), lookup)
        attr = str(raw.get("attribute") or "").strip().lower()
        val = str(raw.get("value") if raw.get("value") is not None else "").strip()
        turn = int(raw.get("turn") or idx)
        if not ent or not attr:
            continue
        history[(ent, attr)].append({"turn": turn, "value": val})

    drifts: list[dict[str, Any]] = []
    final_state: dict[str, dict[str, str]] = defaultdict(dict)
    for (ent, attr), seq in sorted(history.items()):
        seq.sort(key=lambda r: r["turn"])
        final_state[ent][attr] = seq[-1]["value"]
        distinct_vals = list(dict.fromkeys(r["value"] for r in seq))
        if len(distinct_vals) > 1:
            drifts.append({
                "entity": ent,
                "attribute": attr,
                "initial_value": seq[0]["value"],
                "latest_value": seq[-1]["value"],
                "change_count": len(distinct_vals) - 1,
                "history": seq,
            })

    return {
        "tracked_entities": len(final_state),
        "drift_count": len(drifts),
        "has_drift": bool(drifts),
        "final_state": dict(final_state),
        "drifts": drifts,
    }


def render_entity_ledger(
    turns: list[Any],
    aliases: dict[str, Any] | None = None,
    updates: list[dict[str, Any]] | None = None,
    output_format: str = "markdown",
) -> dict[str, Any]:
    fmt = str(output_format or "markdown").strip().lower()
    if fmt not in {"markdown", "json"}:
        raise ValueError("format must be 'markdown' or 'json'.")
    timeline = build_mention_timeline(turns, aliases=aliases)
    drift = detect_attribute_drift(updates, aliases=aliases) if updates else None
    payload = {"timeline": timeline, "drift": drift}
    if fmt == "json":
        return {"format": "json", "report": payload}
    lines = [
        "# Conversation Entity State Ledger",
        "",
        f"- **Tracked Entities**: {timeline['entity_count']}",
    ]
    if drift:
        lines.append(f"- **Attribute Drifts**: {drift['drift_count']}")
    lines.extend(["", "| Entity | Kind | First | Last | Mentions |", "| --- | --- | --- | --- | --- |"])
    for r in timeline["timeline"]:
        lines.append(f"| {r['entity']} | {r['kind']} | T{r['first_turn']} | T{r['last_turn']} | {r['mention_count']} |")
    if drift and drift["drifts"]:
        lines.extend(["", "## Attribute Drift Alerts", ""])
        for d in drift["drifts"]:
            lines.append(f"- **{d['entity']}.{d['attribute']}**: `{d['initial_value']}` -> `{d['latest_value']}`")
    return {"format": "markdown", "markdown": "\n".join(lines), "summary": payload}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    params = args or {}
    if not isinstance(params, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": "args must be a JSON object."}
    try:
        if name == "extract_turn_entities":
            res = extract_turn_entities(params.get("turns", []))
        elif name == "resolve_entity_aliases":
            res = resolve_entity_aliases(params.get("mentions", []), params.get("aliases", {}))
        elif name == "build_mention_timeline":
            res = build_mention_timeline(params.get("turns", []), params.get("aliases"))
        elif name == "detect_attribute_drift":
            res = detect_attribute_drift(params.get("updates", []), params.get("aliases"))
        elif name == "render_entity_ledger":
            res = render_entity_ledger(params.get("turns", []), params.get("aliases"), params.get("updates"), params.get("format", "markdown"))
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (ValueError, TypeError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Chat Entity Track CLI")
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
