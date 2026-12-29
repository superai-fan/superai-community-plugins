"""Pure-stdlib bitemporal event and fact ledger."""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any

PLUGIN_ID = "superai-temporal-fact-log"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "validate_ledger",
        "description": "Validate and normalize bitemporal fact entries (valid_from, valid_to, recorded_at).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "entries": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["entries"],
        },
    },
    {
        "name": "query_as_of",
        "description": "Retrieve facts valid at valid_as_of (and optionally recorded on or before recorded_as_of).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "entries": {"type": "array", "items": {"type": "object"}},
                "valid_as_of": {"type": "string"},
                "recorded_as_of": {"type": "string"},
                "subject": {"type": "string"},
                "predicate": {"type": "string"},
            },
            "required": ["entries", "valid_as_of"],
        },
    },
    {
        "name": "detect_anomalies",
        "description": "Detect overlapping validity ranges and coverage gaps per (subject, predicate) slot.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "entries": {"type": "array", "items": {"type": "object"}},
                "recorded_as_of": {"type": "string"},
                "allow_same_value_overlap": {"type": "boolean"},
            },
            "required": ["entries"],
        },
    },
    {
        "name": "diff_snapshots",
        "description": "Compare active facts between from_date and to_date into added, removed, and changed items.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "entries": {"type": "array", "items": {"type": "object"}},
                "from_date": {"type": "string"},
                "to_date": {"type": "string"},
                "recorded_as_of": {"type": "string"},
            },
            "required": ["entries", "from_date", "to_date"],
        },
    },
    {
        "name": "slot_timeline",
        "description": "Return the chronological bitemporal timeline for a specific (subject, predicate) pair.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "entries": {"type": "array", "items": {"type": "object"}},
                "subject": {"type": "string"},
                "predicate": {"type": "string"},
            },
            "required": ["entries", "subject", "predicate"],
        },
    },
]


def _parse_dt(value: Any, field: str, required: bool = False) -> datetime | None:
    """Parse an ISO date or datetime string into a UTC datetime."""
    if value is None or value == "":
        if required:
            raise ValueError(f"Missing required timestamp field: {field}")
        return None
    if isinstance(value, str):
        raw = value.strip()
        if not raw:
            if required:
                raise ValueError(f"Empty timestamp field: {field}")
            return None
        if len(raw) == 10 and "T" not in raw and " " not in raw:
            raw = raw + "T00:00:00+00:00"
        elif raw.endswith("Z"):
            raw = raw[:-1] + "+00:00"
        dt = datetime.fromisoformat(raw)
        if dt.tzinfo is None:
            return dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    raise ValueError(f"Invalid timestamp for {field}: {value!r}")


def _fmt(dt: datetime | None) -> str | None:
    """Format a UTC datetime consistently as ISO-8601."""
    return dt.isoformat() if dt is not None else None


def _normalize_entries(entries: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Normalize bitemporal entries and collect interval validation errors."""
    if not isinstance(entries, list):
        raise ValueError("entries must be a list")
    normed: list[dict[str, Any]] = []
    errors: list[dict[str, Any]] = []
    seen_ids: set[str] = set()

    for idx, raw in enumerate(entries):
        if not isinstance(raw, dict):
            errors.append({"index": idx, "error": "Entry must be an object"})
            continue
        eid = str(raw.get("id", f"evt-{idx + 1}")).strip()
        if not eid:
            errors.append({"index": idx, "error": "Empty entry id"})
            continue
        if eid in seen_ids:
            errors.append({"index": idx, "id": eid, "error": f"Duplicate entry id: {eid}"})
            continue
        seen_ids.add(eid)

        subj = str(raw.get("subject", "")).strip()
        pred = str(raw.get("predicate", "")).strip()
        val = raw.get("value", raw.get("object"))
        if not subj or not pred or val is None or str(val).strip() == "":
            errors.append({"index": idx, "id": eid, "error": "subject, predicate, and value are required"})
            continue

        try:
            vf = _parse_dt(raw.get("valid_from"), "valid_from", required=True)
            vt = _parse_dt(raw.get("valid_to"), "valid_to", required=False)
            rec = _parse_dt(raw.get("recorded_at"), "recorded_at", required=False) or vf
        except ValueError as exc:
            errors.append({"index": idx, "id": eid, "error": str(exc)})
            continue

        assert vf is not None and rec is not None
        if vt is not None and vt <= vf:
            errors.append({"index": idx, "id": eid, "error": "valid_to must be strictly after valid_from"})
            continue

        normed.append({
            "id": eid,
            "subject": subj,
            "predicate": pred,
            "subject_key": subj.lower(),
            "predicate_key": pred.lower(),
            "value": str(val).strip(),
            "valid_from": _fmt(vf),
            "valid_to": _fmt(vt),
            "recorded_at": _fmt(rec),
            "source": str(raw.get("source", "unknown") or "unknown").strip().lower(),
            "retracted": bool(raw.get("retracted", False)),
            "_vf": vf,
            "_vt": vt,
            "_rec": rec,
        })

    return normed, errors


def _public(entry: dict[str, Any]) -> dict[str, Any]:
    """Return a JSON-ready view without private datetime helper keys."""
    return {k: v for k, v in entry.items() if not k.startswith("_")}


def _is_active_at(entry: dict[str, Any], valid_dt: datetime, rec_dt: datetime | None) -> bool:
    """Check half-open interval [valid_from, valid_to) and optional recorded_as_of."""
    if entry["retracted"]:
        return False
    if rec_dt is not None and entry["_rec"] > rec_dt:
        return False
    if entry["_vf"] > valid_dt:
        return False
    if entry["_vt"] is not None and valid_dt >= entry["_vt"]:
        return False
    return True


def _resolve_slot_winners(active: list[dict[str, Any]]) -> dict[tuple[str, str], dict[str, Any]]:
    """For each (subject_key, predicate_key), pick the latest-recorded active entry."""
    by_slot: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for e in active:
        by_slot[(e["subject_key"], e["predicate_key"])].append(e)
    winners: dict[tuple[str, str], dict[str, Any]] = {}
    for slot, group in by_slot.items():
        group.sort(key=lambda e: (e["_rec"], e["_vf"], e["id"]), reverse=True)
        winners[slot] = group[0]
    return winners


def validate_ledger(entries: list[dict[str, Any]]) -> dict[str, Any]:
    """Validate bitemporal entries and summarize ledger coverage."""
    normed, errors = _normalize_entries(entries)
    slots = {(e["subject_key"], e["predicate_key"]) for e in normed}
    open_ended = sum(1 for e in normed if e["_vt"] is None and not e["retracted"])
    return {
        "valid": len(errors) == 0,
        "input_count": len(entries),
        "accepted_count": len(normed),
        "error_count": len(errors),
        "unique_slots": len(slots),
        "open_ended_count": open_ended,
        "errors": errors,
        "entries": [_public(e) for e in normed],
    }


def query_as_of(
    entries: list[dict[str, Any]],
    valid_as_of: str,
    recorded_as_of: str | None = None,
    subject: str | None = None,
    predicate: str | None = None,
) -> dict[str, Any]:
    """Query active facts valid at valid_as_of and known by recorded_as_of."""
    normed, errors = _normalize_entries(entries)
    if errors:
        raise ValueError(f"Ledger contains invalid entries: {errors[0]['error']}")
    v_dt = _parse_dt(valid_as_of, "valid_as_of", required=True)
    r_dt = _parse_dt(recorded_as_of, "recorded_as_of", required=False)
    assert v_dt is not None

    subj_f = subject.strip().lower() if subject else None
    pred_f = predicate.strip().lower() if predicate else None
    active = [
        e for e in normed
        if _is_active_at(e, v_dt, r_dt)
        and (subj_f is None or e["subject_key"] == subj_f)
        and (pred_f is None or e["predicate_key"] == pred_f)
    ]
    winners = _resolve_slot_winners(active)
    results = [_public(w) for _, w in sorted(winners.items())]
    return {
        "valid_as_of": _fmt(v_dt),
        "recorded_as_of": _fmt(r_dt),
        "fact_count": len(results),
        "overlapping_active_records": max(0, len(active) - len(results)),
        "facts": results,
    }


def detect_anomalies(
    entries: list[dict[str, Any]],
    recorded_as_of: str | None = None,
    allow_same_value_overlap: bool = False,
) -> dict[str, Any]:
    """Detect overlapping validity intervals and coverage gaps per slot."""
    normed, errors = _normalize_entries(entries)
    if errors:
        raise ValueError(f"Ledger contains invalid entries: {errors[0]['error']}")
    r_dt = _parse_dt(recorded_as_of, "recorded_as_of", required=False)
    usable = [
        e for e in normed
        if not e["retracted"] and (r_dt is None or e["_rec"] <= r_dt)
    ]
    by_slot: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for e in usable:
        by_slot[(e["subject_key"], e["predicate_key"])].append(e)

    overlaps: list[dict[str, Any]] = []
    gaps: list[dict[str, Any]] = []
    for (sk, pk), group in sorted(by_slot.items()):
        group.sort(key=lambda e: (e["_vf"], e["id"]))
        for i in range(len(group)):
            a = group[i]
            for j in range(i + 1, len(group)):
                b = group[j]
                a_end = a["_vt"]
                if a_end is None or b["_vf"] < a_end:
                    if allow_same_value_overlap and a["value"].lower() == b["value"].lower():
                        continue
                    overlaps.append({
                        "subject": a["subject"],
                        "predicate": a["predicate"],
                        "entry_ids": [a["id"], b["id"]],
                        "values": [a["value"], b["value"]],
                        "overlap_start": _fmt(b["_vf"]),
                        "overlap_end": _fmt(min(a_end, b["_vt"]) if (a_end and b["_vt"]) else (a_end or b["_vt"])),
                    })

        # Track furthest covered end to spot genuine coverage gaps.
        open_reached = False
        cur_end: datetime | None = group[0]["_vt"]
        if cur_end is None:
            open_reached = True
        for nxt in group[1:]:
            if open_reached:
                break
            assert cur_end is not None
            if nxt["_vf"] > cur_end:
                gap_days = (nxt["_vf"] - cur_end).total_seconds() / 86400.0
                gaps.append({
                    "subject": nxt["subject"],
                    "predicate": nxt["predicate"],
                    "gap_start": _fmt(cur_end),
                    "gap_end": _fmt(nxt["_vf"]),
                    "gap_days": round(gap_days, 2),
                })
            if nxt["_vt"] is None:
                open_reached = True
            elif nxt["_vt"] > cur_end:
                cur_end = nxt["_vt"]

    return {
        "slot_count": len(by_slot),
        "overlap_count": len(overlaps),
        "gap_count": len(gaps),
        "overlaps": overlaps,
        "gaps": gaps,
    }


def diff_snapshots(
    entries: list[dict[str, Any]],
    from_date: str,
    to_date: str,
    recorded_as_of: str | None = None,
) -> dict[str, Any]:
    """Compare active knowledge snapshots between two dates."""
    s1 = query_as_of(entries, valid_as_of=from_date, recorded_as_of=recorded_as_of)
    s2 = query_as_of(entries, valid_as_of=to_date, recorded_as_of=recorded_as_of)
    map1 = {(f["subject_key"], f["predicate_key"]): f for f in s1["facts"]}
    map2 = {(f["subject_key"], f["predicate_key"]): f for f in s2["facts"]}
    all_slots = sorted(set(map1).union(map2))

    added: list[dict[str, Any]] = []
    removed: list[dict[str, Any]] = []
    changed: list[dict[str, Any]] = []
    unchanged_count = 0

    for slot in all_slots:
        f1 = map1.get(slot)
        f2 = map2.get(slot)
        if f1 is None and f2 is not None:
            added.append(f2)
        elif f1 is not None and f2 is None:
            removed.append(f1)
        elif f1 is not None and f2 is not None:
            if f1["value"] != f2["value"]:
                changed.append({
                    "subject": f2["subject"],
                    "predicate": f2["predicate"],
                    "old_value": f1["value"],
                    "new_value": f2["value"],
                    "old_entry_id": f1["id"],
                    "new_entry_id": f2["id"],
                })
            else:
                unchanged_count += 1

    return {
        "from_date": s1["valid_as_of"],
        "to_date": s2["valid_as_of"],
        "recorded_as_of": s1["recorded_as_of"],
        "added_count": len(added),
        "removed_count": len(removed),
        "changed_count": len(changed),
        "unchanged_count": unchanged_count,
        "added": added,
        "removed": removed,
        "changed": changed,
    }


def slot_timeline(
    entries: list[dict[str, Any]],
    subject: str,
    predicate: str,
) -> dict[str, Any]:
    """Return chronological revision timeline for one (subject, predicate) slot."""
    normed, errors = _normalize_entries(entries)
    if errors:
        raise ValueError(f"Ledger contains invalid entries: {errors[0]['error']}")
    sk = subject.strip().lower()
    pk = predicate.strip().lower()
    if not sk or not pk:
        raise ValueError("subject and predicate must be non-empty strings")
    matched = [e for e in normed if e["subject_key"] == sk and e["predicate_key"] == pk]
    matched.sort(key=lambda e: (e["_vf"], e["_rec"], e["id"]))
    return {
        "subject": subject,
        "predicate": predicate,
        "event_count": len(matched),
        "timeline": [_public(e) for e in matched],
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "validate_ledger":
            result = validate_ledger(args["entries"])
        elif tool_name == "query_as_of":
            result = query_as_of(
                args["entries"],
                args["valid_as_of"],
                recorded_as_of=args.get("recorded_as_of"),
                subject=args.get("subject"),
                predicate=args.get("predicate"),
            )
        elif tool_name == "detect_anomalies":
            result = detect_anomalies(
                args["entries"],
                recorded_as_of=args.get("recorded_as_of"),
                allow_same_value_overlap=bool(args.get("allow_same_value_overlap", False)),
            )
        elif tool_name == "diff_snapshots":
            result = diff_snapshots(
                args["entries"],
                args["from_date"],
                args["to_date"],
                recorded_as_of=args.get("recorded_as_of"),
            )
        elif tool_name == "slot_timeline":
            result = slot_timeline(args["entries"], args["subject"], args["predicate"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Bitemporal fact ledger")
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
