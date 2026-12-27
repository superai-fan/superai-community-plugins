"""Pure-stdlib enterprise group membership reconciler and hygiene auditor."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from typing import Any

PLUGIN_ID = "superai-group-sync-audit"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_group_hygiene",
        "description": "Detect circular nested groups, ownerless orphans, oversized groups, and stale guests.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "groups": {"type": "array", "items": {"type": "object"}},
                "users": {"type": "array", "items": {"type": "object"}},
                "max_group_size": {"type": "integer"},
                "stale_days": {"type": "integer"},
                "now_iso": {"type": "string"},
            },
            "required": ["groups"],
        },
    },
    {
        "name": "detect_nested_cycles",
        "description": "Detect circular nesting chains across group definitions.",
        "inputSchema": {
            "type": "object",
            "properties": {"groups": {"type": "array", "items": {"type": "object"}}},
            "required": ["groups"],
        },
    },
    {
        "name": "resolve_effective_members",
        "description": "Expand direct and transitive nested group members with cycle protection.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "group_id": {"type": "string"},
                "groups": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["group_id", "groups"],
        },
    },
    {
        "name": "compute_group_sync_diff",
        "description": "Compute create/delete/member-add/member-remove sync ops with safety breaker.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source_groups": {"type": "array", "items": {"type": "object"}},
                "target_groups": {"type": "array", "items": {"type": "object"}},
                "max_remove_pct": {"type": "number"},
            },
            "required": ["source_groups", "target_groups"],
        },
    },
    {
        "name": "find_stale_guests",
        "description": "Identify external/guest accounts inactive beyond stale_days.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "users": {"type": "array", "items": {"type": "object"}},
                "stale_days": {"type": "integer"},
                "now_iso": {"type": "string"},
            },
            "required": ["users"],
        },
    },
]


def _index_groups(groups: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    if not isinstance(groups, list):
        raise ValueError("groups must be a list of group objects")
    out: dict[str, dict[str, Any]] = {}
    for idx, raw in enumerate(groups):
        if not isinstance(raw, dict):
            raise ValueError(f"Group at index {idx} must be an object")
        gid = str(raw.get("id", "")).strip()
        if not gid:
            raise ValueError(f"Group at index {idx} requires non-empty 'id'")
        out[gid] = {
            "id": gid,
            "name": str(raw.get("name", gid)).strip(),
            "owners": [str(x).strip() for x in (raw.get("owners", []) or []) if str(x).strip()],
            "members": sorted({str(x).strip() for x in (raw.get("members", []) or []) if str(x).strip()}),
            "child_groups": sorted({str(x).strip() for x in (raw.get("child_groups", []) or []) if str(x).strip()}),
        }
    return out


def _parse_iso(ts: str) -> datetime:
    dt = datetime.fromisoformat(ts.strip().replace("Z", "+00:00"))
    return dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def detect_nested_cycles(groups: list[dict[str, Any]]) -> dict[str, Any]:
    """Detect circular nested group inheritance chains."""
    gmap = _index_groups(groups)
    cycles: list[list[str]] = []
    seen_keys: set[tuple[str, ...]] = set()

    def _dfs(gid: str, path: list[str]) -> None:
        if gid in path:
            cyc = path[path.index(gid):] + [gid]
            canon = tuple(cyc)
            if canon not in seen_keys:
                seen_keys.add(canon)
                cycles.append(cyc)
            return
        if gid not in gmap:
            return
        for child in gmap[gid]["child_groups"]:
            _dfs(child, path + [gid])

    for gid in sorted(gmap):
        _dfs(gid, [])

    return {"cycle_count": len(cycles), "has_cycles": bool(cycles), "cycles": cycles}


def resolve_effective_members(group_id: str, groups: list[dict[str, Any]]) -> dict[str, Any]:
    """Expand direct and transitive nested group members with cycle protection."""
    gmap = _index_groups(groups)
    root = str(group_id or "").strip()
    if root not in gmap:
        raise ValueError(f"Group '{root}' not found")

    direct = set(gmap[root]["members"])
    effective: set[str] = set()
    visited: set[str] = set()
    stack = [root]
    while stack:
        cur = stack.pop()
        if cur in visited or cur not in gmap:
            continue
        visited.add(cur)
        effective.update(gmap[cur]["members"])
        for child in gmap[cur]["child_groups"]:
            if child not in visited:
                stack.append(child)

    return {
        "group_id": root,
        "direct_count": len(direct),
        "effective_count": len(effective),
        "nested_groups_visited": sorted(visited - {root}),
        "effective_members": sorted(effective),
    }


def find_stale_guests(
    users: list[dict[str, Any]],
    stale_days: int = 90,
    now_iso: str | None = None,
) -> dict[str, Any]:
    """Identify external/guest accounts inactive beyond stale_days."""
    if not isinstance(users, list):
        raise ValueError("users must be a list of user objects")
    if int(stale_days) < 1:
        raise ValueError("stale_days must be >= 1")
    now = _parse_iso(now_iso) if now_iso else datetime.now(timezone.utc)

    stale: list[dict[str, Any]] = []
    guest_total = 0
    for u in users:
        if not isinstance(u, dict):
            continue
        is_guest = bool(u.get("is_guest", False)) or str(u.get("type", "")).lower() == "guest"
        if not is_guest:
            continue
        guest_total += 1
        uid = str(u.get("id", u.get("email", "unknown")))
        last_raw = u.get("last_login")
        if not last_raw:
            stale.append({"id": uid, "days_inactive": None, "reason": "never_logged_in"})
            continue
        try:
            last_dt = _parse_iso(str(last_raw))
            days = (now - last_dt).total_seconds() / 86400.0
            if days >= int(stale_days):
                stale.append({"id": uid, "days_inactive": round(days, 1), "reason": "inactive_over_threshold"})
        except ValueError:
            stale.append({"id": uid, "days_inactive": None, "reason": "invalid_last_login"})

    return {
        "guest_count": guest_total,
        "stale_guest_count": len(stale),
        "stale_days": int(stale_days),
        "stale_guests": stale,
    }


def audit_group_hygiene(
    groups: list[dict[str, Any]],
    users: list[dict[str, Any]] | None = None,
    max_group_size: int = 100,
    stale_days: int = 90,
    now_iso: str | None = None,
) -> dict[str, Any]:
    """Audit enterprise groups for cycles, orphans, oversize, emptiness, and stale guests."""
    gmap = _index_groups(groups)
    cyc = detect_nested_cycles(groups)
    orphan_groups: list[str] = []
    empty_groups: list[str] = []
    oversized_groups: list[dict[str, Any]] = []
    dangling_refs: list[dict[str, str]] = []

    known_users = {str(u.get("id", "")).strip() for u in (users or []) if isinstance(u, dict) and u.get("id")}
    for gid in sorted(gmap):
        g = gmap[gid]
        if not g["owners"]:
            orphan_groups.append(gid)
        eff = resolve_effective_members(gid, groups)
        if eff["effective_count"] == 0 and not g["child_groups"]:
            empty_groups.append(gid)
        if eff["effective_count"] > int(max_group_size):
            oversized_groups.append({"id": gid, "effective_count": eff["effective_count"], "limit": int(max_group_size)})
        for child in g["child_groups"]:
            if child not in gmap:
                dangling_refs.append({"group_id": gid, "missing_child_group": child})
        if known_users:
            for member in g["members"]:
                if member not in known_users:
                    dangling_refs.append({"group_id": gid, "missing_user": member})

    guest_report = find_stale_guests(users or [], stale_days=stale_days, now_iso=now_iso)
    clean = not (cyc["has_cycles"] or orphan_groups or empty_groups or oversized_groups or dangling_refs or guest_report["stale_guest_count"])
    return {
        "group_count": len(gmap),
        "cycles": cyc["cycles"],
        "orphan_groups": orphan_groups,
        "empty_groups": empty_groups,
        "oversized_groups": oversized_groups,
        "dangling_refs": dangling_refs,
        "stale_guests": guest_report["stale_guests"],
        "clean": clean,
    }


def compute_group_sync_diff(
    source_groups: list[dict[str, Any]],
    target_groups: list[dict[str, Any]],
    max_remove_pct: float = 25.0,
) -> dict[str, Any]:
    """Compute safe create/delete/member reconciliation operations."""
    if not (0.0 <= float(max_remove_pct) <= 100.0):
        raise ValueError("max_remove_pct must be between 0 and 100")
    src = _index_groups(source_groups)
    tgt = _index_groups(target_groups)

    created = sorted(set(src) - set(tgt))
    deleted = sorted(set(tgt) - set(src))
    member_diffs: list[dict[str, Any]] = []
    total_tgt_members = 0
    total_removed_members = 0

    for gid in sorted(set(src) & set(tgt)):
        sm = set(src[gid]["members"])
        tm = set(tgt[gid]["members"])
        total_tgt_members += len(tm)
        add_m = sorted(sm - tm)
        rem_m = sorted(tm - sm)
        total_removed_members += len(rem_m)
        if add_m or rem_m:
            member_diffs.append({"group_id": gid, "add_members": add_m, "remove_members": rem_m})

    remove_pct = round((total_removed_members / total_tgt_members) * 100.0, 2) if total_tgt_members > 0 else 0.0
    breaker = bool(total_removed_members) and remove_pct > float(max_remove_pct)
    return {
        "create_groups": created,
        "delete_groups": deleted,
        "member_diffs": member_diffs,
        "member_remove_pct": remove_pct,
        "circuit_breaker_triggered": breaker,
        "safe_to_apply": not breaker,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": "arguments must be an object"}
    try:
        if tool_name == "audit_group_hygiene":
            res = audit_group_hygiene(
                args["groups"],
                args.get("users"),
                int(args.get("max_group_size", 100)),
                int(args.get("stale_days", 90)),
                args.get("now_iso"),
            )
        elif tool_name == "detect_nested_cycles":
            res = detect_nested_cycles(args["groups"])
        elif tool_name == "resolve_effective_members":
            res = resolve_effective_members(args["group_id"], args["groups"])
        elif tool_name == "compute_group_sync_diff":
            res = compute_group_sync_diff(
                args["source_groups"],
                args["target_groups"],
                float(args.get("max_remove_pct", 25.0)),
            )
        elif tool_name == "find_stale_guests":
            res = find_stale_guests(args["users"], int(args.get("stale_days", 90)), args.get("now_iso"))
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Enterprise group sync auditor")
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
