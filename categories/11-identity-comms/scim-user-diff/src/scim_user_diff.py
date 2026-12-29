"""Pure-stdlib SCIM 2.0 user/group validator, sync differ, and PatchOp builder."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-scim-user-diff"

SCIM_USER_SCHEMA = "urn:ietf:params:scim:schemas:core:2.0:User"
SCIM_GROUP_SCHEMA = "urn:ietf:params:scim:schemas:core:2.0:Group"
SCIM_ENTERPRISE_SCHEMA = "urn:ietf:params:scim:schemas:extension:enterprise:2.0:User"
SCIM_PATCH_SCHEMA = "urn:ietf:params:scim:api:messages:2.0:PatchOp"

_EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,63}$")
_MUTABLE_USER_FIELDS = ("displayName", "active", "title", "nickName", "preferredLanguage", "locale", "timezone", "name", "emails")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "validate_scim_user",
        "description": "Validate a SCIM 2.0 Core and optional Enterprise User resource.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "user": {"type": "object"},
            },
            "required": ["user"],
        },
    },
    {
        "name": "validate_scim_group",
        "description": "Validate a SCIM 2.0 Core Group resource and member integrity.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "group": {"type": "object"},
            },
            "required": ["group"],
        },
    },
    {
        "name": "compute_user_sync_diff",
        "description": "Compute create/update/suspend/deprovision sync plan with safety max-delete threshold.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source_users": {"type": "array", "items": {"type": "object"}},
                "target_users": {"type": "array", "items": {"type": "object"}},
                "match_key": {"type": "string"},
                "max_delete_pct": {"type": "number"},
            },
            "required": ["source_users", "target_users"],
        },
    },
    {
        "name": "build_scim_patch_ops",
        "description": "Generate RFC 7644 SCIM PatchOp operations between existing and desired user objects.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "existing_user": {"type": "object"},
                "desired_user": {"type": "object"},
            },
            "required": ["existing_user", "desired_user"],
        },
    },
    {
        "name": "diff_group_memberships",
        "description": "Compute add/remove PatchOp operations to sync SCIM group memberships.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source_group": {"type": "object"},
                "target_group": {"type": "object"},
            },
            "required": ["source_group", "target_group"],
        },
    },
]


def _issue(severity: str, code: str, message: str) -> dict[str, str]:
    return {"severity": severity, "code": code, "message": message}


def validate_scim_user(user: dict[str, Any]) -> dict[str, Any]:
    """Validate a SCIM 2.0 Core + optional Enterprise User object."""
    if not isinstance(user, dict):
        raise ValueError("user must be an object")
    issues: list[dict[str, str]] = []
    schemas = user.get("schemas")
    if not isinstance(schemas, list) or SCIM_USER_SCHEMA not in schemas:
        issues.append(_issue("high", "MISSING_USER_SCHEMA", f"schemas must include '{SCIM_USER_SCHEMA}'"))

    username = user.get("userName")
    if not isinstance(username, str) or not username.strip():
        issues.append(_issue("critical", "MISSING_USERNAME", "Required attribute 'userName' is missing or empty"))

    if "active" in user and not isinstance(user["active"], bool):
        issues.append(_issue("high", "INVALID_ACTIVE", "Attribute 'active' must be a boolean"))

    if "name" in user and not isinstance(user["name"], dict):
        issues.append(_issue("medium", "INVALID_NAME", "Attribute 'name' must be an object"))

    if "emails" in user:
        emails = user["emails"]
        if not isinstance(emails, list):
            issues.append(_issue("high", "INVALID_EMAILS", "Attribute 'emails' must be an array"))
        else:
            primaries = 0
            for idx, entry in enumerate(emails):
                if not isinstance(entry, dict) or not isinstance(entry.get("value"), str):
                    issues.append(_issue("high", "INVALID_EMAIL_ENTRY", f"emails[{idx}] must be an object with string 'value'"))
                    continue
                if not _EMAIL_RE.match(entry["value"].strip()):
                    issues.append(_issue("medium", "MALFORMED_EMAIL", f"emails[{idx}].value is not a valid email: {entry['value']!r}"))
                if entry.get("primary") is True:
                    primaries += 1
            if primaries > 1:
                issues.append(_issue("medium", "MULTIPLE_PRIMARY_EMAILS", f"Found {primaries} primary email entries"))

    if isinstance(schemas, list) and SCIM_ENTERPRISE_SCHEMA in schemas:
        ext = user.get(SCIM_ENTERPRISE_SCHEMA)
        if not isinstance(ext, dict):
            issues.append(_issue("high", "MISSING_ENTERPRISE_EXT", f"Declared enterprise schema '{SCIM_ENTERPRISE_SCHEMA}' object is missing"))
        elif "manager" in ext and not isinstance(ext["manager"], dict):
            issues.append(_issue("medium", "INVALID_MANAGER", "Enterprise extension 'manager' must be an object"))

    has_error = any(i["severity"] in ("critical", "high") for i in issues)
    return {"valid": not has_error, "userName": username, "issues": issues}


def validate_scim_group(group: dict[str, Any]) -> dict[str, Any]:
    """Validate a SCIM 2.0 Core Group object and its members."""
    if not isinstance(group, dict):
        raise ValueError("group must be an object")
    issues: list[dict[str, str]] = []
    schemas = group.get("schemas")
    if not isinstance(schemas, list) or SCIM_GROUP_SCHEMA not in schemas:
        issues.append(_issue("high", "MISSING_GROUP_SCHEMA", f"schemas must include '{SCIM_GROUP_SCHEMA}'"))

    display_name = group.get("displayName")
    if not isinstance(display_name, str) or not display_name.strip():
        issues.append(_issue("critical", "MISSING_DISPLAY_NAME", "Required attribute 'displayName' is missing or empty"))

    seen_ids: set[str] = set()
    members = group.get("members", [])
    if not isinstance(members, list):
        issues.append(_issue("high", "INVALID_MEMBERS", "Attribute 'members' must be an array"))
    else:
        for idx, member in enumerate(members):
            if not isinstance(member, dict) or not str(member.get("value", "")).strip():
                issues.append(_issue("high", "INVALID_MEMBER_ENTRY", f"members[{idx}] requires non-empty 'value'"))
                continue
            mid = str(member["value"]).strip()
            if mid in seen_ids:
                issues.append(_issue("medium", "DUPLICATE_MEMBER", f"Duplicate member value '{mid}' in group"))
            seen_ids.add(mid)

    has_error = any(i["severity"] in ("critical", "high") for i in issues)
    return {"valid": not has_error, "displayName": display_name, "member_count": len(seen_ids), "issues": issues}


def build_scim_patch_ops(existing_user: dict[str, Any], desired_user: dict[str, Any]) -> dict[str, Any]:
    """Build RFC 7644 PatchOp operations to reconcile existing_user -> desired_user."""
    if not isinstance(existing_user, dict) or not isinstance(desired_user, dict):
        raise ValueError("existing_user and desired_user must be objects")
    ops: list[dict[str, Any]] = []

    for field in _MUTABLE_USER_FIELDS:
        if field in desired_user:
            if field not in existing_user:
                ops.append({"op": "add", "path": field, "value": desired_user[field]})
            elif existing_user[field] != desired_user[field]:
                ops.append({"op": "replace", "path": field, "value": desired_user[field]})

    ext_old = existing_user.get(SCIM_ENTERPRISE_SCHEMA, {})
    ext_new = desired_user.get(SCIM_ENTERPRISE_SCHEMA, {})
    if isinstance(ext_old, dict) and isinstance(ext_new, dict):
        for ek, ev in ext_new.items():
            path = f"{SCIM_ENTERPRISE_SCHEMA}:{ek}"
            if ek not in ext_old:
                ops.append({"op": "add", "path": path, "value": ev})
            elif ext_old[ek] != ev:
                ops.append({"op": "replace", "path": path, "value": ev})

    return {
        "schemas": [SCIM_PATCH_SCHEMA],
        "Operations": ops,
        "op_count": len(ops),
    }


def compute_user_sync_diff(
    source_users: list[dict[str, Any]],
    target_users: list[dict[str, Any]],
    match_key: str = "userName",
    max_delete_pct: float = 20.0,
) -> dict[str, Any]:
    """Compute create/update/suspend/reactivate/deprovision sync plan with delete safety gate."""
    if not isinstance(source_users, list) or not isinstance(target_users, list):
        raise ValueError("source_users and target_users must be lists")
    if not (0.0 <= float(max_delete_pct) <= 100.0):
        raise ValueError("max_delete_pct must be between 0 and 100")

    def _index(items: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
        out: dict[str, dict[str, Any]] = {}
        for u in items:
            if isinstance(u, dict) and u.get(match_key) is not None:
                key = str(u[match_key]).strip().lower()
                if key:
                    out[key] = u
        return out

    src_map = _index(source_users)
    tgt_map = _index(target_users)

    creates: list[dict[str, Any]] = []
    updates: list[dict[str, Any]] = []
    suspends: list[str] = []
    reactivates: list[str] = []
    deprovisions: list[str] = []

    for key, s_user in sorted(src_map.items()):
        if key not in tgt_map:
            creates.append({"key": key, "user": s_user})
            continue
        t_user = tgt_map[key]
        s_active = bool(s_user.get("active", True))
        t_active = bool(t_user.get("active", True))
        patch = build_scim_patch_ops(t_user, s_user)
        if t_active and not s_active:
            suspends.append(key)
        elif not t_active and s_active:
            reactivates.append(key)
        if patch["op_count"] > 0:
            updates.append({"key": key, "patch": patch})

    for key in sorted(tgt_map):
        if key not in src_map:
            deprovisions.append(key)

    tgt_total = len(tgt_map)
    delete_pct = round((len(deprovisions) / tgt_total) * 100.0, 2) if tgt_total > 0 else 0.0
    circuit_breaker = bool(deprovisions) and delete_pct > float(max_delete_pct)

    return {
        "match_key": match_key,
        "counts": {
            "create": len(creates),
            "update": len(updates),
            "suspend": len(suspends),
            "reactivate": len(reactivates),
            "deprovision": len(deprovisions),
        },
        "delete_pct": delete_pct,
        "max_delete_pct": float(max_delete_pct),
        "circuit_breaker_triggered": circuit_breaker,
        "safe_to_apply": not circuit_breaker,
        "creates": creates,
        "updates": updates,
        "suspends": suspends,
        "reactivates": reactivates,
        "deprovisions": deprovisions,
    }


def diff_group_memberships(source_group: dict[str, Any], target_group: dict[str, Any]) -> dict[str, Any]:
    """Compute add/remove membership patch operations between source and target SCIM groups."""
    if not isinstance(source_group, dict) or not isinstance(target_group, dict):
        raise ValueError("source_group and target_group must be objects")
    src_members = {
        str(m["value"]).strip(): m
        for m in (source_group.get("members") or [])
        if isinstance(m, dict) and str(m.get("value", "")).strip()
    }
    tgt_members = {
        str(m["value"]).strip(): m
        for m in (target_group.get("members") or [])
        if isinstance(m, dict) and str(m.get("value", "")).strip()
    }

    to_add = [src_members[k] for k in sorted(set(src_members) - set(tgt_members))]
    to_remove = sorted(set(tgt_members) - set(src_members))
    ops: list[dict[str, Any]] = []
    if to_add:
        ops.append({"op": "add", "path": "members", "value": to_add})
    for mid in to_remove:
        ops.append({"op": "remove", "path": f'members[value eq "{mid}"]'})

    return {
        "group": source_group.get("displayName") or target_group.get("displayName"),
        "added_ids": [str(m["value"]) for m in to_add],
        "removed_ids": to_remove,
        "patch": {"schemas": [SCIM_PATCH_SCHEMA], "Operations": ops},
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": "arguments must be an object"}
    try:
        if tool_name == "validate_scim_user":
            res = validate_scim_user(args["user"])
        elif tool_name == "validate_scim_group":
            res = validate_scim_group(args["group"])
        elif tool_name == "compute_user_sync_diff":
            res = compute_user_sync_diff(
                args["source_users"],
                args["target_users"],
                str(args.get("match_key", "userName")),
                float(args.get("max_delete_pct", 20.0)),
            )
        elif tool_name == "build_scim_patch_ops":
            res = build_scim_patch_ops(args["existing_user"], args["desired_user"])
        elif tool_name == "diff_group_memberships":
            res = diff_group_memberships(args["source_group"], args["target_group"])
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="SCIM 2.0 provisioning validator and differ")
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
