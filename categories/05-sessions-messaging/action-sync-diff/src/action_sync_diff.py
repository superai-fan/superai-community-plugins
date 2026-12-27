"""Pure-stdlib sequential meeting action-item tracker, differ, and velocity analyzer."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-action-sync-diff"

_DONE_STATUSES = {"done", "completed", "closed", "resolved", "已完成", "完成", "已关闭"}
_STOP_EN = {"the", "a", "an", "to", "of", "in", "on", "for", "and", "or", "by", "with", "at", "be"}
_CJK_RE = re.compile(r"[\u4e00-\u9fff]+")
_LATIN_RE = re.compile(r"[a-z0-9]+")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "diff_action_snapshots",
        "description": "Compare previous and current action-item snapshots to detect completed, added, reassigned, slipped, and overdue tasks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "previous": {"type": "array", "items": {"type": "object"}},
                "current": {"type": "array", "items": {"type": "object"}},
                "as_of_date": {"type": "string"},
                "similarity_threshold": {"type": "number"},
            },
            "required": ["previous", "current"],
        },
    },
    {
        "name": "detect_overdue_and_stalled",
        "description": "Detect overdue items as of a date and stalled tasks carried over across multiple snapshots.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "snapshots": {"type": "array", "items": {"type": "object"}},
                "as_of_date": {"type": "string"},
                "stalled_threshold": {"type": "integer"},
                "similarity_threshold": {"type": "number"},
            },
            "required": ["snapshots", "as_of_date"],
        },
    },
    {
        "name": "compute_completion_velocity",
        "description": "Compute completion rate, closed count, added count, and net backlog delta across sequential syncs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "snapshots": {"type": "array", "items": {"type": "object"}},
                "similarity_threshold": {"type": "number"},
            },
            "required": ["snapshots"],
        },
    },
    {
        "name": "summarize_owner_load",
        "description": "Summarize open, overdue, and completed action counts per owner.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "items": {"type": "array", "items": {"type": "object"}},
                "as_of_date": {"type": "string"},
            },
            "required": ["items"],
        },
    },
    {
        "name": "render_followup_brief",
        "description": "Render a diff_action_snapshots result as a Markdown or JSON follow-up brief.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "diff": {"type": "object"},
                "fmt": {"type": "string", "enum": ["markdown", "json"]},
                "title": {"type": "string"},
            },
            "required": ["diff"],
        },
    },
]


def _parse_date(value: Any) -> dt.date | None:
    if not value:
        return None
    try:
        return dt.date.fromisoformat(str(value).strip())
    except ValueError:
        return None


def _tokens(text: str) -> set[str]:
    out: set[str] = set()
    for w in _LATIN_RE.findall(text.lower()):
        if len(w) >= 2 and w not in _STOP_EN:
            out.add(w)
    for run in _CJK_RE.findall(text):
        if len(run) == 1:
            out.add(run)
        else:
            for i in range(len(run) - 1):
                out.add(run[i : i + 2])
    return out


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    union = len(a | b)
    return len(a & b) / union if union else 0.0


def _is_done(item: dict[str, Any]) -> bool:
    return str(item.get("status", "open")).strip().lower() in _DONE_STATUSES


def _is_overdue(item: dict[str, Any], as_of: dt.date | None) -> bool:
    if as_of is None or _is_done(item):
        return False
    due = _parse_date(item.get("due_date"))
    return due is not None and due < as_of


def _match_items(
    prev_list: list[dict[str, Any]],
    curr_list: list[dict[str, Any]],
    similarity_threshold: float,
) -> tuple[list[tuple[dict[str, Any], dict[str, Any]]], list[dict[str, Any]], list[dict[str, Any]]]:
    matched: list[tuple[dict[str, Any], dict[str, Any]]] = []
    used_prev: set[int] = set()
    used_curr: set[int] = set()

    # Pass 1: exact explicit ID match
    curr_by_id: dict[str, int] = {}
    for c_idx, c_item in enumerate(curr_list):
        cid = str(c_item.get("id", "")).strip()
        if cid:
            curr_by_id[cid] = c_idx
    for p_idx, p_item in enumerate(prev_list):
        pid = str(p_item.get("id", "")).strip()
        if pid and pid in curr_by_id:
            c_idx = curr_by_id[pid]
            used_prev.add(p_idx)
            used_curr.add(c_idx)
            matched.append((p_item, curr_list[c_idx]))

    # Pass 2: fuzzy text similarity match for remaining items
    prev_toks = [_tokens(str(p.get("text", ""))) for p in prev_list]
    curr_toks = [_tokens(str(c.get("text", ""))) for c in curr_list]
    for p_idx, p_item in enumerate(prev_list):
        if p_idx in used_prev:
            continue
        best_c = -1
        best_sim = 0.0
        for c_idx in range(len(curr_list)):
            if c_idx in used_curr:
                continue
            sim = _jaccard(prev_toks[p_idx], curr_toks[c_idx])
            if sim >= similarity_threshold and sim > best_sim:
                best_sim = sim
                best_c = c_idx
        if best_c != -1:
            used_prev.add(p_idx)
            used_curr.add(best_c)
            matched.append((p_item, curr_list[best_c]))

    unmatched_prev = [prev_list[i] for i in range(len(prev_list)) if i not in used_prev]
    unmatched_curr = [curr_list[i] for i in range(len(curr_list)) if i not in used_curr]
    return matched, unmatched_prev, unmatched_curr


def diff_action_snapshots(
    previous: list[dict[str, Any]],
    current: list[dict[str, Any]],
    as_of_date: str | None = None,
    similarity_threshold: float = 0.65,
) -> dict[str, Any]:
    """Compare two action-item snapshots and classify every task transition."""
    if not isinstance(previous, list) or not isinstance(current, list):
        raise ValueError("previous and current must be lists of objects")
    if not (0.2 <= similarity_threshold <= 1.0):
        raise ValueError("similarity_threshold must be between 0.2 and 1.0")
    as_of = _parse_date(as_of_date)
    if as_of_date and as_of is None:
        raise ValueError(f"Invalid as_of_date '{as_of_date}'; expected YYYY-MM-DD")

    matched, unmatched_prev, unmatched_curr = _match_items(previous, current, similarity_threshold)
    completed: list[dict[str, Any]] = []
    carried_over: list[dict[str, Any]] = []
    reassigned: list[dict[str, Any]] = []
    due_slipped: list[dict[str, Any]] = []
    overdue: list[dict[str, Any]] = []

    for prev_item, curr_item in matched:
        if _is_done(curr_item):
            if not _is_done(prev_item):
                completed.append(curr_item)
            continue
        carried_over.append(curr_item)
        p_owner = str(prev_item.get("owner") or "").strip()
        c_owner = str(curr_item.get("owner") or "").strip()
        if p_owner != c_owner:
            reassigned.append({"item": curr_item, "previous_owner": p_owner or None, "new_owner": c_owner or None})
        p_due = _parse_date(prev_item.get("due_date"))
        c_due = _parse_date(curr_item.get("due_date"))
        if p_due and c_due and c_due > p_due:
            due_slipped.append({"item": curr_item, "previous_due": p_due.isoformat(), "new_due": c_due.isoformat(), "slip_days": (c_due - p_due).days})
        if _is_overdue(curr_item, as_of):
            overdue.append(curr_item)

    added = [c for c in unmatched_curr if not _is_done(c)]
    for item in added:
        if _is_overdue(item, as_of):
            overdue.append(item)
    completed.extend(c for c in unmatched_curr if _is_done(c))
    dropped = [p for p in unmatched_prev if not _is_done(p)]

    open_prev = sum(1 for p in previous if not _is_done(p))
    open_curr = sum(1 for c in current if not _is_done(c))
    return {
        "as_of_date": as_of.isoformat() if as_of else None,
        "counts": {
            "completed": len(completed),
            "added": len(added),
            "dropped": len(dropped),
            "carried_over": len(carried_over),
            "reassigned": len(reassigned),
            "due_slipped": len(due_slipped),
            "overdue": len(overdue),
            "open_previous": open_prev,
            "open_current": open_curr,
            "net_backlog_delta": open_curr - open_prev,
        },
        "completed": completed,
        "added": added,
        "dropped": dropped,
        "carried_over": carried_over,
        "reassigned": reassigned,
        "due_slipped": due_slipped,
        "overdue": overdue,
    }


def detect_overdue_and_stalled(
    snapshots: list[dict[str, Any]],
    as_of_date: str,
    stalled_threshold: int = 3,
    similarity_threshold: float = 0.65,
) -> dict[str, Any]:
    """Detect overdue tasks and tasks stalled open across >= stalled_threshold consecutive snapshots."""
    if not isinstance(snapshots, list) or not snapshots:
        raise ValueError("snapshots must be a non-empty list of objects")
    if stalled_threshold < 2:
        raise ValueError("stalled_threshold must be >= 2")
    as_of = _parse_date(as_of_date)
    if as_of is None:
        raise ValueError(f"Invalid as_of_date '{as_of_date}'; expected YYYY-MM-DD")

    active_streaks: list[dict[str, Any]] = []
    for snap in snapshots:
        items = snap.get("items", []) if isinstance(snap, dict) else []
        open_items = [it for it in items if isinstance(it, dict) and not _is_done(it)]
        if not active_streaks:
            active_streaks = [{"item": it, "streak": 1} for it in open_items]
            continue
        prev_items = [s["item"] for s in active_streaks]
        matched, _un_prev, un_curr = _match_items(prev_items, open_items, similarity_threshold)
        prev_map = {id(s["item"]): s["streak"] for s in active_streaks}
        new_streaks: list[dict[str, Any]] = []
        for p_item, c_item in matched:
            new_streaks.append({"item": c_item, "streak": prev_map.get(id(p_item), 1) + 1})
        for c_item in un_curr:
            new_streaks.append({"item": c_item, "streak": 1})
        active_streaks = new_streaks

    stalled = [{"streak": s["streak"], **s["item"]} for s in active_streaks if s["streak"] >= stalled_threshold]
    overdue = [s["item"] for s in active_streaks if _is_overdue(s["item"], as_of)]
    return {
        "as_of_date": as_of.isoformat(),
        "snapshot_count": len(snapshots),
        "stalled_threshold": stalled_threshold,
        "stalled_count": len(stalled),
        "overdue_count": len(overdue),
        "stalled_items": stalled,
        "overdue_items": overdue,
    }


def compute_completion_velocity(
    snapshots: list[dict[str, Any]],
    similarity_threshold: float = 0.65,
) -> dict[str, Any]:
    """Compute completion rate, closed count, and backlog trend across sequential snapshots."""
    if not isinstance(snapshots, list) or len(snapshots) < 2:
        raise ValueError("snapshots must contain at least 2 snapshot objects")
    transitions: list[dict[str, Any]] = []
    total_completed = 0
    total_added = 0
    total_open_prev = 0

    for idx in range(1, len(snapshots)):
        prev_items = snapshots[idx - 1].get("items", [])
        curr_items = snapshots[idx].get("items", [])
        diff = diff_action_snapshots(prev_items, curr_items, similarity_threshold=similarity_threshold)
        c = diff["counts"]
        total_completed += c["completed"]
        total_added += c["added"]
        total_open_prev += c["open_previous"]
        rate = round((c["completed"] / c["open_previous"]) * 100.0, 1) if c["open_previous"] > 0 else 0.0
        transitions.append({
            "step": idx,
            "label": str(snapshots[idx].get("date") or snapshots[idx].get("label") or f"Sync {idx}"),
            "completed": c["completed"],
            "added": c["added"],
            "completion_rate_pct": rate,
            "net_backlog_delta": c["net_backlog_delta"],
        })

    avg_rate = round(sum(t["completion_rate_pct"] for t in transitions) / len(transitions), 1)
    return {
        "transition_count": len(transitions),
        "total_completed": total_completed,
        "total_added": total_added,
        "avg_completion_rate_pct": avg_rate,
        "net_backlog_delta": total_added - total_completed,
        "trend": "shrinking" if total_completed > total_added else ("growing" if total_added > total_completed else "flat"),
        "transitions": transitions,
    }


def summarize_owner_load(
    items: list[dict[str, Any]],
    as_of_date: str | None = None,
) -> dict[str, Any]:
    """Summarize open, overdue, and completed action counts per owner."""
    if not isinstance(items, list):
        raise ValueError("items must be a list of objects")
    as_of = _parse_date(as_of_date)
    owners: dict[str, dict[str, int]] = {}
    for item in items:
        if not isinstance(item, dict):
            continue
        owner = str(item.get("owner") or "Unassigned").strip() or "Unassigned"
        bucket = owners.setdefault(owner, {"open": 0, "overdue": 0, "completed": 0})
        if _is_done(item):
            bucket["completed"] += 1
        else:
            bucket["open"] += 1
            if _is_overdue(item, as_of):
                bucket["overdue"] += 1
    rows = [{"owner": k, **v} for k, v in sorted(owners.items(), key=lambda kv: (-kv[1]["open"], kv[0]))]
    return {"owner_count": len(rows), "owners": rows}


def render_followup_brief(
    diff: dict[str, Any],
    fmt: str = "markdown",
    title: str = "Action Sync Follow-Up Brief",
) -> dict[str, Any]:
    """Render a diff_action_snapshots result as Markdown or JSON."""
    if not isinstance(diff, dict):
        raise ValueError("diff must be an object")
    if fmt not in ("markdown", "json"):
        raise ValueError("fmt must be 'markdown' or 'json'")
    if fmt == "json":
        return {"format": "json", "rendered": json.dumps({"title": title, **diff}, ensure_ascii=False, indent=2)}

    c = diff.get("counts", {})
    lines = [
        f"# {title}",
        f"- **Completed**: {c.get('completed', 0)} | **Added**: {c.get('added', 0)} | **Carried Over**: {c.get('carried_over', 0)} | **Overdue**: {c.get('overdue', 0)}",
        f"- **Net Backlog Delta**: {c.get('net_backlog_delta', 0):+d} | **Reassigned**: {c.get('reassigned', 0)} | **Due Slipped**: {c.get('due_slipped', 0)}",
    ]
    for heading, key in (("Overdue", "overdue"), ("Added", "added"), ("Completed", "completed"), ("Carried Over", "carried_over")):
        entries = diff.get(key, [])
        if entries:
            lines.append("")
            lines.append(f"## {heading}")
            for it in entries:
                owner = f"@{it['owner']}" if it.get("owner") else "**Unassigned**"
                due = f" (due: {it['due_date']})" if it.get("due_date") else ""
                box = "x" if key == "completed" else " "
                lines.append(f"- [{box}] {it.get('text', '')} — {owner}{due}")
    return {"format": "markdown", "rendered": "\n".join(lines)}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    payload = {} if args is None else args
    if not isinstance(payload, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": "args must be an object"}
    try:
        if name == "diff_action_snapshots":
            result = diff_action_snapshots(
                payload["previous"],
                payload["current"],
                payload.get("as_of_date"),
                float(payload.get("similarity_threshold", 0.65)),
            )
        elif name == "detect_overdue_and_stalled":
            result = detect_overdue_and_stalled(
                payload["snapshots"],
                payload["as_of_date"],
                int(payload.get("stalled_threshold", 3)),
                float(payload.get("similarity_threshold", 0.65)),
            )
        elif name == "compute_completion_velocity":
            result = compute_completion_velocity(
                payload["snapshots"],
                float(payload.get("similarity_threshold", 0.65)),
            )
        elif name == "summarize_owner_load":
            result = summarize_owner_load(payload["items"], payload.get("as_of_date"))
        elif name == "render_followup_brief":
            result = render_followup_brief(
                payload["diff"],
                str(payload.get("fmt", "markdown")),
                str(payload.get("title", "Action Sync Follow-Up Brief")),
            )
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Sequential meeting action-item tracker and diff engine")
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
