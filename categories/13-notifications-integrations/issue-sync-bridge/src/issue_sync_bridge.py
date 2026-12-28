#!/usr/bin/env python3
"""Issue Sync Bridge - offline cross-tracker schema mapper and idempotent sync planner."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from typing import Any

PLUGIN_ID = "superai-issue-sync-bridge"
TRACKERS = ("github", "linear", "jira")

STATUS_TO_CANONICAL: dict[str, dict[str, str]] = {
    "github": {"open": "todo", "in_progress": "in_progress", "closed": "done"},
    "linear": {"backlog": "backlog", "todo": "todo", "in progress": "in_progress", "in review": "review", "done": "done", "canceled": "canceled"},
    "jira": {"to do": "todo", "backlog": "backlog", "in progress": "in_progress", "in review": "review", "done": "done", "closed": "done", "won't do": "canceled"},
}

CANONICAL_TO_STATUS: dict[str, dict[str, str]] = {
    "github": {"backlog": "open", "todo": "open", "in_progress": "open", "review": "open", "done": "closed", "canceled": "closed"},
    "linear": {"backlog": "Backlog", "todo": "Todo", "in_progress": "In Progress", "review": "In Review", "done": "Done", "canceled": "Canceled"},
    "jira": {"backlog": "Backlog", "todo": "To Do", "in_progress": "In Progress", "review": "In Review", "done": "Done", "canceled": "Won't Do"},
}

PRIORITY_TO_CANONICAL: dict[str, str] = {
    "0": "none", "none": "none", "no priority": "none",
    "1": "urgent", "urgent": "urgent", "highest": "urgent", "p0": "urgent", "critical": "urgent",
    "2": "high", "high": "high", "p1": "high",
    "3": "medium", "medium": "medium", "normal": "medium", "p2": "medium",
    "4": "low", "low": "low", "lowest": "low", "p3": "low",
}

CANONICAL_TO_PRIORITY: dict[str, dict[str, Any]] = {
    "github": {"none": "priority:none", "urgent": "priority:urgent", "high": "priority:high", "medium": "priority:medium", "low": "priority:low"},
    "linear": {"none": 0, "urgent": 1, "high": 2, "medium": 3, "low": 4},
    "jira": {"none": "Lowest", "urgent": "Highest", "high": "High", "medium": "Medium", "low": "Low"},
}

DEFAULT_LABEL_MAP: dict[str, str] = {
    "bug": "bug",
    "type:bug": "bug",
    "defect": "bug",
    "enhancement": "feature",
    "feature": "feature",
    "story": "feature",
    "documentation": "docs",
    "docs": "docs",
    "help wanted": "help-wanted",
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "normalize_issue",
        "description": "Map a GitHub, Linear, or Jira-style issue JSON payload into the canonical issue schema.",
        "inputSchema": {
            "type": "object",
            "required": ["tracker", "issue"],
            "properties": {
                "tracker": {"type": "string", "enum": list(TRACKERS)},
                "issue": {"type": "object"},
                "label_map": {"type": "object"},
            },
        },
    },
    {
        "name": "translate_fields",
        "description": "Translate status, priority, and labels from one tracker schema to another.",
        "inputSchema": {
            "type": "object",
            "required": ["source_tracker", "target_tracker"],
            "properties": {
                "source_tracker": {"type": "string", "enum": list(TRACKERS)},
                "target_tracker": {"type": "string", "enum": list(TRACKERS)},
                "status": {"type": "string"},
                "priority": {},
                "labels": {"type": "array", "items": {"type": "string"}},
                "label_map": {"type": "object"},
                "status_map": {"type": "object"},
            },
        },
    },
    {
        "name": "plan_issue_sync",
        "description": "Diff normalized source and target issue lists and emit idempotent sync actions.",
        "inputSchema": {
            "type": "object",
            "required": ["source_issues", "target_issues"],
            "properties": {
                "source_tracker": {"type": "string", "enum": list(TRACKERS)},
                "target_tracker": {"type": "string", "enum": list(TRACKERS)},
                "source_issues": {"type": "array", "items": {"type": "object"}},
                "target_issues": {"type": "array", "items": {"type": "object"}},
                "id_field": {"type": "string"},
            },
        },
    },
]


def _validate_tracker(name: str) -> str:
    norm = str(name or "").strip().lower()
    if norm not in TRACKERS:
        raise ValueError(f"Unsupported tracker: {name!r} (expected one of {TRACKERS})")
    return norm


def _canonical_labels(raw_labels: list[Any], custom_map: dict[str, str] | None = None) -> list[str]:
    table = dict(DEFAULT_LABEL_MAP)
    if custom_map:
        for k, v in custom_map.items():
            table[str(k).strip().lower()] = str(v).strip().lower()
    result: list[str] = []
    for item in raw_labels:
        name = item.get("name", "") if isinstance(item, dict) else str(item)
        key = name.strip().lower()
        if not key:
            continue
        mapped = table.get(key, key.replace(" ", "-"))
        if mapped not in result:
            result.append(mapped)
    return sorted(result)


def _canonical_priority(raw: Any) -> str:
    if raw is None:
        return "none"
    if isinstance(raw, dict):
        raw = raw.get("name", "")
    key = str(raw).strip().lower()
    return PRIORITY_TO_CANONICAL.get(key, "medium")


def _canonical_status(tracker: str, raw: Any) -> str:
    if isinstance(raw, dict):
        raw = raw.get("name", "")
    key = str(raw or "todo").strip().lower()
    return STATUS_TO_CANONICAL[tracker].get(key, "todo")


def _fingerprint(canonical: dict[str, Any]) -> str:
    payload = {
        "title": canonical["title"],
        "description": canonical["description"],
        "status": canonical["status"],
        "priority": canonical["priority"],
        "labels": canonical["labels"],
        "assignee": canonical["assignee"],
    }
    blob = json.dumps(payload, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:16]


def normalize_issue(arguments: dict[str, Any]) -> dict[str, Any]:
    tracker = _validate_tracker(arguments.get("tracker", ""))
    issue = arguments.get("issue")
    if not isinstance(issue, dict):
        raise ValueError("issue must be an object")
    label_map = arguments.get("label_map") if isinstance(arguments.get("label_map"), dict) else None

    if tracker == "github":
        issue_id = str(issue.get("number") or issue.get("id") or "")
        title = str(issue.get("title", "")).strip()
        desc = str(issue.get("body") or "").strip()
        status = _canonical_status("github", issue.get("state", "open"))
        labels = _canonical_labels(issue.get("labels") or [], label_map)
        prio_candidates = [lbl for lbl in labels if lbl.startswith("priority:")]
        priority = _canonical_priority(prio_candidates[0].split(":", 1)[1]) if prio_candidates else _canonical_priority(issue.get("priority"))
        assignee_obj = issue.get("assignee")
        assignee = str(assignee_obj.get("login", "")) if isinstance(assignee_obj, dict) else str(assignee_obj or "")
        updated_at = str(issue.get("updated_at") or "")
    elif tracker == "linear":
        issue_id = str(issue.get("identifier") or issue.get("id") or "")
        title = str(issue.get("title", "")).strip()
        desc = str(issue.get("description") or "").strip()
        status = _canonical_status("linear", issue.get("state", "Todo"))
        labels_raw = issue.get("labels") or []
        if isinstance(labels_raw, dict):
            labels_raw = labels_raw.get("nodes") or []
        labels = _canonical_labels(labels_raw, label_map)
        priority = _canonical_priority(issue.get("priority"))
        assignee_obj = issue.get("assignee")
        assignee = str(assignee_obj.get("name") or assignee_obj.get("email") or "") if isinstance(assignee_obj, dict) else str(assignee_obj or "")
        updated_at = str(issue.get("updatedAt") or issue.get("updated_at") or "")
    else:
        fields = issue.get("fields") if isinstance(issue.get("fields"), dict) else issue
        issue_id = str(issue.get("key") or issue.get("id") or "")
        title = str(fields.get("summary") or fields.get("title") or "").strip()
        desc = str(fields.get("description") or "").strip()
        status = _canonical_status("jira", fields.get("status", "To Do"))
        labels = _canonical_labels(fields.get("labels") or [], label_map)
        priority = _canonical_priority(fields.get("priority"))
        assignee_obj = fields.get("assignee")
        assignee = str(assignee_obj.get("displayName") or assignee_obj.get("name") or "") if isinstance(assignee_obj, dict) else str(assignee_obj or "")
        updated_at = str(fields.get("updated") or fields.get("updated_at") or "")

    external_key = str(issue.get("external_key") or f"{tracker}:{issue_id}")
    canonical: dict[str, Any] = {
        "external_key": external_key,
        "source_tracker": tracker,
        "source_id": issue_id,
        "title": title,
        "description": desc,
        "status": status,
        "priority": priority,
        "labels": labels,
        "assignee": assignee,
        "updated_at": updated_at,
    }
    canonical["fingerprint"] = _fingerprint(canonical)
    return canonical


def translate_fields(arguments: dict[str, Any]) -> dict[str, Any]:
    src = _validate_tracker(arguments.get("source_tracker", ""))
    dst = _validate_tracker(arguments.get("target_tracker", ""))
    custom_status = arguments.get("status_map") if isinstance(arguments.get("status_map"), dict) else {}
    custom_labels = arguments.get("label_map") if isinstance(arguments.get("label_map"), dict) else None

    c_status = _canonical_status(src, arguments.get("status", "todo"))
    if c_status in custom_status:
        target_status = str(custom_status[c_status])
    elif str(arguments.get("status", "")).strip().lower() in custom_status:
        target_status = str(custom_status[str(arguments["status"]).strip().lower()])
    else:
        target_status = CANONICAL_TO_STATUS[dst][c_status]

    c_prio = _canonical_priority(arguments.get("priority"))
    target_prio = CANONICAL_TO_PRIORITY[dst][c_prio]
    labels = _canonical_labels(arguments.get("labels") or [], custom_labels)

    return {
        "source_tracker": src,
        "target_tracker": dst,
        "canonical": {
            "status": c_status,
            "priority": c_prio,
            "labels": labels,
        },
        "translated": {
            "status": target_status,
            "priority": target_prio,
            "labels": labels,
        },
    }


def _coerce_canonical(issue: dict[str, Any], tracker: str | None) -> dict[str, Any]:
    if "external_key" in issue and "fingerprint" in issue:
        return issue
    if tracker:
        return normalize_issue({"tracker": tracker, "issue": issue})
    if "status" in issue and "priority" in issue and "title" in issue:
        c = {
            "external_key": str(issue.get("external_key") or issue.get("id") or ""),
            "source_tracker": str(issue.get("source_tracker") or "canonical"),
            "source_id": str(issue.get("source_id") or issue.get("id") or ""),
            "title": str(issue.get("title", "")).strip(),
            "description": str(issue.get("description", "")).strip(),
            "status": str(issue.get("status", "todo")).strip().lower(),
            "priority": _canonical_priority(issue.get("priority")),
            "labels": _canonical_labels(issue.get("labels") or []),
            "assignee": str(issue.get("assignee", "")),
            "updated_at": str(issue.get("updated_at", "")),
        }
        c["fingerprint"] = _fingerprint(c)
        return c
    raise ValueError("Provide source_tracker/target_tracker or canonical issue objects")


def plan_issue_sync(arguments: dict[str, Any]) -> dict[str, Any]:
    src_tracker = _validate_tracker(arguments["source_tracker"]) if arguments.get("source_tracker") else None
    dst_tracker = _validate_tracker(arguments["target_tracker"]) if arguments.get("target_tracker") else None
    src_list = arguments.get("source_issues")
    dst_list = arguments.get("target_issues")
    if not isinstance(src_list, list) or not isinstance(dst_list, list):
        raise ValueError("source_issues and target_issues must be lists")

    id_field = str(arguments.get("id_field", "external_key"))
    src_map: dict[str, dict[str, Any]] = {}
    dst_map: dict[str, dict[str, Any]] = {}

    for raw in src_list:
        c = _coerce_canonical(raw, src_tracker)
        key = str(c.get(id_field) or c["external_key"])
        src_map[key] = c
    for raw in dst_list:
        c = _coerce_canonical(raw, dst_tracker)
        key = str(c.get(id_field) or c["external_key"])
        dst_map[key] = c

    actions: list[dict[str, Any]] = []
    counts: dict[str, int] = {}

    for key in sorted(src_map.keys()):
        s_item = src_map[key]
        t_item = dst_map.get(key)
        if t_item is None:
            action_type = "create"
            changed_fields = ["title", "description", "status", "priority", "labels", "assignee"]
        elif s_item["fingerprint"] == t_item["fingerprint"]:
            action_type = "skip"
            changed_fields = []
        else:
            changed_fields = [
                f for f in ("title", "description", "status", "priority", "labels", "assignee")
                if s_item.get(f) != t_item.get(f)
            ]
            s_ts = s_item.get("updated_at", "")
            t_ts = t_item.get("updated_at", "")
            if s_ts and t_ts and t_ts > s_ts:
                action_type = "conflict"
            else:
                action_type = "update"

        idem_raw = f"{action_type}|{key}|{s_item['fingerprint']}|{t_item['fingerprint'] if t_item else 'none'}"
        idem_key = hashlib.sha256(idem_raw.encode("utf-8")).hexdigest()[:20]
        counts[action_type] = counts.get(action_type, 0) + 1
        actions.append({
            "key": key,
            "action": action_type,
            "idempotency_key": idem_key,
            "changed_fields": changed_fields,
            "source_fingerprint": s_item["fingerprint"],
            "target_fingerprint": t_item["fingerprint"] if t_item else None,
            "target_status": (
                CANONICAL_TO_STATUS[dst_tracker].get(s_item["status"], s_item["status"])
                if dst_tracker
                else s_item["status"]
            ),
            "target_priority": (
                CANONICAL_TO_PRIORITY[dst_tracker].get(s_item["priority"], s_item["priority"])
                if dst_tracker
                else s_item["priority"]
            ),
        })

    return {
        "total_source": len(src_map),
        "total_target": len(dst_map),
        "summary": counts,
        "actions": actions,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(arguments, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "normalize_issue":
            return {"ok": True, "result": normalize_issue(arguments)}
        if tool_name == "translate_fields":
            return {"ok": True, "result": translate_fields(arguments)}
        if tool_name == "plan_issue_sync":
            return {"ok": True, "result": plan_issue_sync(arguments)}
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except (ValueError, TypeError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="SuperAI Issue Sync Bridge CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print TOOL_SPEC JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
    args = parser.parse_args(argv)

    if args.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not args.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        parsed_args = json.loads(args.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}, ensure_ascii=False))
        return 1
    result = handle_tool(args.tool, parsed_args)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
