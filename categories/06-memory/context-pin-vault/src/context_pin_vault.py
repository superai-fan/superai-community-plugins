"""Pure-Python 3.12 stdlib scoped pinned facts vault with priority and token-budget packer."""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import re
import sqlite3
import tempfile
import time
from typing import Any
import uuid

PLUGIN_ID = "superai-context-pin-vault"
_CJK_RE = re.compile(r"[\u4e00-\u9fff]")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "pin_upsert",
        "description": "Create or update a global or project-scoped pinned fact.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "scope": {"type": "string", "enum": ["global", "project"], "default": "global"},
                "project_id": {"type": "string"},
                "key": {"type": "string", "minLength": 1},
                "content": {"type": "string", "minLength": 1},
                "priority": {"type": "integer", "minimum": 0, "maximum": 1000, "default": 500},
                "category": {"type": "string", "default": "fact"},
                "required": {"type": "boolean", "default": False},
                "enabled": {"type": "boolean", "default": True},
                "tags": {"type": "array", "items": {"type": "string"}},
                "db_path": {"type": "string"},
            },
            "required": ["key", "content"],
        },
    },
    {
        "name": "pin_list",
        "description": "List pinned facts filtered by scope and optional project_id.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "scope": {"type": "string", "enum": ["global", "project", "all"], "default": "all"},
                "project_id": {"type": "string"},
                "include_disabled": {"type": "boolean", "default": False},
                "db_path": {"type": "string"},
            },
        },
    },
    {
        "name": "pin_delete",
        "description": "Delete a pinned fact by id or by (scope, project_id, key).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "id": {"type": "string"},
                "scope": {"type": "string", "enum": ["global", "project"]},
                "project_id": {"type": "string"},
                "key": {"type": "string"},
                "db_path": {"type": "string"},
            },
        },
    },
    {
        "name": "pin_pack_context",
        "description": "Pack global and project pinned facts within a strict token budget.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_id": {"type": "string"},
                "token_budget": {"type": "integer", "minimum": 1, "default": 512},
                "project_overrides_global": {"type": "boolean", "default": True},
                "header": {"type": "string", "default": "### Pinned Context"},
                "db_path": {"type": "string"},
            },
        },
    },
]


def _default_db_path() -> str:
    return str(Path(tempfile.gettempdir()) / "superai_context_pin_vault.sqlite3")


def estimate_tokens(text: str) -> int:
    """Estimate token count for mixed English and CJK text without external tokenizers."""
    if not text:
        return 0
    cjk_count = len(_CJK_RE.findall(text))
    non_cjk = _CJK_RE.sub("", text)
    ascii_tokens = math.ceil(len(non_cjk) / 4.0) if non_cjk else 0
    return max(1, ascii_tokens + cjk_count)


def _connect(db_path: str | None) -> sqlite3.Connection:
    resolved = db_path if db_path else _default_db_path()
    if resolved != ":memory:":
        Path(resolved).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.Connection(resolved)
    conn.row_factory = sqlite3.Row
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS pins (
            id TEXT PRIMARY KEY,
            scope TEXT NOT NULL,
            project_id TEXT NOT NULL,
            key TEXT NOT NULL,
            content TEXT NOT NULL,
            priority INTEGER NOT NULL,
            category TEXT NOT NULL,
            required INTEGER NOT NULL,
            enabled INTEGER NOT NULL,
            tags_json TEXT NOT NULL,
            updated_at REAL NOT NULL,
            UNIQUE (scope, project_id, key)
        )
        """
    )
    return conn


def _row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "scope": row["scope"],
        "project_id": row["project_id"],
        "key": row["key"],
        "content": row["content"],
        "priority": row["priority"],
        "category": row["category"],
        "required": bool(row["required"]),
        "enabled": bool(row["enabled"]),
        "tags": json.loads(row["tags_json"]),
        "updated_at": row["updated_at"],
    }


def _normalize_scope_project(scope: str, project_id: str | None) -> tuple[str, str]:
    sc = scope.strip().lower()
    if sc not in ("global", "project"):
        raise ValueError("scope must be 'global' or 'project'")
    if sc == "global":
        return "global", ""
    pid = str(project_id or "").strip()
    if not pid:
        raise ValueError("project_id is required when scope is 'project'")
    return "project", pid


def _pin_upsert(args: dict[str, Any]) -> dict[str, Any]:
    scope, project_id = _normalize_scope_project(str(args.get("scope") or "global"), args.get("project_id"))
    key = args.get("key")
    content = args.get("content")
    if not isinstance(key, str) or not key.strip():
        raise ValueError("key must be a non-empty string")
    if not isinstance(content, str) or not content.strip():
        raise ValueError("content must be a non-empty string")
    priority = int(args.get("priority", 500))
    if priority < 0 or priority > 1000:
        raise ValueError("priority must be between 0 and 1000")
    category = str(args.get("category") or "fact").strip() or "fact"
    required = 1 if bool(args.get("required", False)) else 0
    enabled = 1 if bool(args.get("enabled", True)) else 0
    raw_tags = args.get("tags") or []
    if not isinstance(raw_tags, list):
        raise ValueError("tags must be a list of strings")
    tags = sorted({str(t).strip().lower() for t in raw_tags if str(t).strip()})
    now_ts = time.time()
    new_id = f"pin_{uuid.uuid4().hex[:10]}"
    key_norm = key.strip()

    with _connect(args.get("db_path")) as conn:
        existing = conn.execute(
            "SELECT id FROM pins WHERE scope = ? AND project_id = ? AND key = ?",
            (scope, project_id, key_norm),
        ).fetchone()
        pin_id = existing["id"] if existing else new_id
        conn.execute(
            """
            INSERT INTO pins (
                id, scope, project_id, key, content, priority, category, required, enabled, tags_json, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(scope, project_id, key) DO UPDATE SET
                content = excluded.content,
                priority = excluded.priority,
                category = excluded.category,
                required = excluded.required,
                enabled = excluded.enabled,
                tags_json = excluded.tags_json,
                updated_at = excluded.updated_at
            """,
            (
                pin_id,
                scope,
                project_id,
                key_norm,
                content.strip(),
                priority,
                category,
                required,
                enabled,
                json.dumps(tags, ensure_ascii=False),
                now_ts,
            ),
        )
        conn.commit()
    return {
        "id": pin_id,
        "scope": scope,
        "project_id": project_id,
        "key": key_norm,
        "priority": priority,
        "required": bool(required),
        "enabled": bool(enabled),
        "estimated_tokens": estimate_tokens(content.strip()),
        "replaced": existing is not None,
    }


def _pin_list(args: dict[str, Any]) -> dict[str, Any]:
    scope = str(args.get("scope") or "all").lower()
    if scope not in ("global", "project", "all"):
        raise ValueError("scope must be 'global', 'project', or 'all'")
    project_id = str(args.get("project_id") or "").strip()
    include_disabled = bool(args.get("include_disabled", False))

    clauses: list[str] = []
    params: list[Any] = []
    if not include_disabled:
        clauses.append("enabled = 1")
    if scope == "global":
        clauses.append("scope = 'global'")
    elif scope == "project":
        clauses.append("scope = 'project'")
        if project_id:
            clauses.append("project_id = ?")
            params.append(project_id)
    elif project_id:
        clauses.append("(scope = 'global' OR (scope = 'project' AND project_id = ?))")
        params.append(project_id)

    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    sql = f"SELECT * FROM pins {where} ORDER BY required DESC, priority DESC, updated_at DESC, id ASC"
    with _connect(args.get("db_path")) as conn:
        rows = conn.execute(sql, tuple(params)).fetchall()
    items = [_row_to_dict(r) for r in rows]
    return {"count": len(items), "pins": items}


def _pin_delete(args: dict[str, Any]) -> dict[str, Any]:
    pin_id = args.get("id")
    key = args.get("key")
    with _connect(args.get("db_path")) as conn:
        if pin_id:
            cur = conn.execute("DELETE FROM pins WHERE id = ?", (str(pin_id),))
        elif key:
            scope, project_id = _normalize_scope_project(str(args.get("scope") or "global"), args.get("project_id"))
            cur = conn.execute(
                "DELETE FROM pins WHERE scope = ? AND project_id = ? AND key = ?",
                (scope, project_id, str(key).strip()),
            )
        else:
            raise ValueError("provide id or (scope, key)")
        conn.commit()
    return {"deleted": cur.rowcount}


def _format_pin_line(pin: dict[str, Any]) -> str:
    tag = f"{pin['scope']}:{pin['key']}" if pin["scope"] == "global" else f"project/{pin['project_id']}:{pin['key']}"
    req = " [REQ]" if pin["required"] else ""
    return f"- [{tag} | P{pin['priority']}{req}] {pin['content']}"


def _pin_pack_context(args: dict[str, Any]) -> dict[str, Any]:
    token_budget = int(args.get("token_budget", 512))
    if token_budget < 1:
        raise ValueError("token_budget must be >= 1")
    project_id = str(args.get("project_id") or "").strip()
    overrides = bool(args.get("project_overrides_global", True))
    header = str(args.get("header") if args.get("header") is not None else "### Pinned Context").strip()

    listed = _pin_list({"scope": "all", "project_id": project_id, "include_disabled": True, "db_path": args.get("db_path")})
    all_pins: list[dict[str, Any]] = listed["pins"]

    # If no project_id is provided, keep only global pins.
    if not project_id:
        all_pins = [p for p in all_pins if p["scope"] == "global"]

    project_keys = {p["key"] for p in all_pins if p["scope"] == "project" and p["enabled"]}
    excluded: list[dict[str, Any]] = []
    candidates: list[dict[str, Any]] = []

    for pin in all_pins:
        if not pin["enabled"]:
            excluded.append({"id": pin["id"], "key": pin["key"], "scope": pin["scope"], "reason": "disabled"})
            continue
        if overrides and pin["scope"] == "global" and pin["key"] in project_keys:
            excluded.append({"id": pin["id"], "key": pin["key"], "scope": pin["scope"], "reason": "overridden_by_project"})
            continue
        candidates.append(pin)

    candidates.sort(key=lambda p: (0 if p["required"] else 1, -p["priority"], -p["updated_at"], p["id"]))

    lines: list[str] = []
    used_tokens = 0
    if header:
        header_tokens = estimate_tokens(header)
        if header_tokens <= token_budget:
            lines.append(header)
            used_tokens += header_tokens

    included: list[dict[str, Any]] = []
    for pin in candidates:
        line = _format_pin_line(pin)
        cost = estimate_tokens(line)
        if used_tokens + cost <= token_budget:
            lines.append(line)
            used_tokens += cost
            included.append({**pin, "line_tokens": cost})
        else:
            excluded.append(
                {
                    "id": pin["id"],
                    "key": pin["key"],
                    "scope": pin["scope"],
                    "reason": "budget_exceeded",
                    "needed_tokens": cost,
                    "required": pin["required"],
                }
            )

    return {
        "project_id": project_id or None,
        "token_budget": token_budget,
        "used_tokens": used_tokens,
        "remaining_tokens": max(0, token_budget - used_tokens),
        "included_count": len(included),
        "excluded_count": len(excluded),
        "included": included,
        "excluded": excluded,
        "context_text": "\n".join(lines),
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call and return a structured ok/result or ok/error envelope."""
    args = arguments if isinstance(arguments, dict) else {}
    if arguments is not None and not isinstance(arguments, dict):
        return {"ok": False, "error": "arguments must be a JSON object"}
    handlers = {
        "pin_upsert": _pin_upsert,
        "pin_list": _pin_list,
        "pin_delete": _pin_delete,
        "pin_pack_context": _pin_pack_context,
    }
    fn = handlers.get(tool_name)
    if fn is None:
        return {"ok": False, "error": f"unknown tool: {tool_name}"}
    try:
        return {"ok": True, "result": fn(args)}
    except (ValueError, TypeError, sqlite3.Error) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Context Pin Vault CLI.")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specs as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        print(json.dumps({"ok": False, "error": "specify --list-tools or --tool"}, ensure_ascii=False))
        return 2
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"invalid JSON args: {exc}"}, ensure_ascii=False))
        return 2

    resp = handle_tool(ns.tool, parsed_args)
    print(json.dumps(resp, ensure_ascii=False, indent=2))
    return 0 if resp.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
