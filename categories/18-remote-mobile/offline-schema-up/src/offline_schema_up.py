"""Offline client local-store schema migration planner and simulator (pure stdlib)."""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import sys
from collections import deque
from typing import Any

PLUGIN_ID = "superai-offline-schema-up"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "plan_migration_path",
        "description": "Find the shortest migration path between from_version and to_version.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "from_version": {"type": "integer"},
                "to_version": {"type": "integer"},
                "migrations": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["from_version", "to_version", "migrations"],
        },
    },
    {
        "name": "audit_migration_graph",
        "description": "Audit migrations for destructive drops, missing rollbacks, and duplicate edges.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "migrations": {"type": "array", "items": {"type": "object"}},
                "target_version": {"type": "integer"},
            },
            "required": ["migrations"],
        },
    },
    {
        "name": "simulate_record_migration",
        "description": "Dry-run a migration path over sample JSON records with post-hash output.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "from_version": {"type": "integer"},
                "to_version": {"type": "integer"},
                "migrations": {"type": "array", "items": {"type": "object"}},
                "records": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["from_version", "to_version", "migrations", "records"],
        },
    },
    {
        "name": "render_migration_runbook_md",
        "description": "Render a Markdown migration plan and safety checklist.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "from_version": {"type": "integer"},
                "to_version": {"type": "integer"},
                "migrations": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["from_version", "to_version", "migrations"],
        },
    },
]


def _normalize_migrations(migrations: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(migrations, list):
        raise ValueError("migrations must be a list")
    out: list[dict[str, Any]] = []
    for idx, m in enumerate(migrations):
        if not isinstance(m, dict) or "from" not in m or "to" not in m:
            raise ValueError(f"migrations[{idx}] must include from and to")
        src = int(m["from"])
        dst = int(m["to"])
        ops = m.get("ops") or []
        if not isinstance(ops, list):
            raise ValueError(f"migrations[{idx}].ops must be a list")
        out.append({
            "id": str(m.get("id") or f"v{src}-to-v{dst}"),
            "from": src,
            "to": dst,
            "reversible": bool(m.get("reversible", False)),
            "backup_required": bool(m.get("backup_required", False)),
            "ops": ops,
        })
    return out


def plan_migration_path(
    from_version: int,
    to_version: int,
    migrations: list[dict[str, Any]],
) -> dict[str, Any]:
    """Compute shortest migration step chain between two schema versions via BFS."""
    if isinstance(from_version, bool) or isinstance(to_version, bool):
        raise ValueError("Versions must be integers")
    if from_version == to_version:
        return {
            "plugin_id": PLUGIN_ID,
            "from_version": from_version,
            "to_version": to_version,
            "reachable": True,
            "step_count": 0,
            "direction": "noop",
            "destructive_steps": [],
            "steps": [],
        }

    edges = _normalize_migrations(migrations)
    adj: dict[int, list[dict[str, Any]]] = {}
    for edge in edges:
        adj.setdefault(edge["from"], []).append(edge)

    queue: deque[tuple[int, list[dict[str, Any]]]] = deque([(from_version, [])])
    visited: set[int] = {from_version}
    found: list[dict[str, Any]] | None = None

    while queue:
        cur, path = queue.popleft()
        for edge in adj.get(cur, []):
            nxt = edge["to"]
            if nxt == to_version:
                found = path + [edge]
                break
            if nxt not in visited:
                visited.add(nxt)
                queue.append((nxt, path + [edge]))
        if found is not None:
            break

    if found is None:
        return {
            "plugin_id": PLUGIN_ID,
            "from_version": from_version,
            "to_version": to_version,
            "reachable": False,
            "step_count": 0,
            "direction": "upgrade" if to_version > from_version else "downgrade",
            "destructive_steps": [],
            "steps": [],
        }

    destructive = [
        step["id"]
        for step in found
        if any(str(op.get("op") or "").lower() == "drop_field" for op in step["ops"])
    ]
    return {
        "plugin_id": PLUGIN_ID,
        "from_version": from_version,
        "to_version": to_version,
        "reachable": True,
        "step_count": len(found),
        "direction": "upgrade" if to_version > from_version else "downgrade",
        "destructive_steps": destructive,
        "steps": found,
    }


def audit_migration_graph(
    migrations: list[dict[str, Any]],
    target_version: int | None = None,
) -> dict[str, Any]:
    """Audit migration graphs for destructive drops, missing rollbacks, and duplicates."""
    edges = _normalize_migrations(migrations)
    findings: list[dict[str, str]] = []
    seen_pairs: set[tuple[int, int]] = set()
    versions: set[int] = set()

    for e in edges:
        pair = (e["from"], e["to"])
        versions.add(e["from"])
        versions.add(e["to"])
        if pair in seen_pairs:
            findings.append({"migration": e["id"], "code": "MIG-001", "severity": "high", "message": f"Duplicate migration edge {e['from']} -> {e['to']}."})
        seen_pairs.add(pair)

        has_drop = any(str(op.get("op") or "").lower() == "drop_field" for op in e["ops"])
        if has_drop and not e["backup_required"]:
            findings.append({"migration": e["id"], "code": "MIG-002", "severity": "critical", "message": "Destructive drop_field without backup_required=true."})
        if e["to"] > e["from"] and not e["reversible"]:
            findings.append({"migration": e["id"], "code": "MIG-003", "severity": "warning", "message": "Upgrade step lacks reversible rollback flag."})

    if target_version is not None and versions:
        for v in sorted(versions):
            if v < target_version:
                plan = plan_migration_path(v, target_version, migrations)
                if not plan["reachable"]:
                    findings.append({"migration": f"v{v}", "code": "MIG-004", "severity": "critical", "message": f"No migration path from v{v} to target v{target_version}."})

    crit = sum(1 for f in findings if f["severity"] == "critical")
    high = sum(1 for f in findings if f["severity"] == "high")
    warn = sum(1 for f in findings if f["severity"] == "warning")
    status = "fail" if crit > 0 else ("warn" if high > 0 or warn > 0 else "pass")
    return {
        "plugin_id": PLUGIN_ID,
        "edge_count": len(edges),
        "version_count": len(versions),
        "status": status,
        "critical_count": crit,
        "high_count": high,
        "warning_count": warn,
        "findings": findings,
    }


def _apply_op(record: dict[str, Any], op: dict[str, Any]) -> None:
    kind = str(op.get("op") or "").lower()
    if kind == "add_field":
        field = str(op["field"])
        if field not in record:
            record[field] = copy.deepcopy(op.get("default"))
    elif kind == "rename_field":
        src = str(op["from"])
        dst = str(op["to"])
        if src in record:
            record[dst] = record.pop(src)
    elif kind == "drop_field":
        record.pop(str(op["field"]), None)
    elif kind == "cast_type":
        field = str(op["field"])
        target_t = str(op["type"]).lower()
        if field in record and record[field] is not None:
            if target_t == "str":
                record[field] = str(record[field])
            elif target_t == "int":
                record[field] = int(record[field])
            elif target_t == "float":
                record[field] = float(record[field])
            elif target_t == "bool":
                record[field] = bool(record[field])
            else:
                raise ValueError(f"Unsupported cast_type: {target_t}")
    else:
        raise ValueError(f"Unsupported migration op: {kind}")


def simulate_record_migration(
    from_version: int,
    to_version: int,
    migrations: list[dict[str, Any]],
    records: list[dict[str, Any]],
) -> dict[str, Any]:
    """Dry-run a planned migration path on sample JSON records."""
    plan = plan_migration_path(from_version, to_version, migrations)
    if not plan["reachable"]:
        raise ValueError(f"Unreachable migration path v{from_version} -> v{to_version}")
    if not isinstance(records, list):
        raise ValueError("records must be a list")

    migrated = copy.deepcopy(records)
    ops_applied = 0
    for step in plan["steps"]:
        for op in step["ops"]:
            for rec in migrated:
                _apply_op(rec, op)
                ops_applied += 1

    canon = json.dumps(migrated, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    digest = hashlib.sha256(canon.encode("utf-8")).hexdigest()
    return {
        "plugin_id": PLUGIN_ID,
        "from_version": from_version,
        "to_version": to_version,
        "step_count": plan["step_count"],
        "record_count": len(migrated),
        "ops_applied": ops_applied,
        "post_hash": digest,
        "records": migrated,
    }


def render_migration_runbook_md(
    from_version: int,
    to_version: int,
    migrations: list[dict[str, Any]],
) -> dict[str, Any]:
    """Generate a Markdown migration runbook and checklist."""
    plan = plan_migration_path(from_version, to_version, migrations)
    lines = [
        f"# Offline Schema Migration Runbook (v{from_version} -> v{to_version})",
        f"- **Reachable**: `{plan['reachable']}` | **Steps**: `{plan['step_count']}` | **Direction**: `{plan['direction']}`",
        f"- **Destructive steps**: `{', '.join(plan['destructive_steps']) or 'none'}`",
        "",
        "| Order | Step ID | From | To | Reversible | Backup Req | Ops |",
        "| ---: | --- | ---: | ---: | :---: | :---: | ---: |",
    ]
    for idx, step in enumerate(plan["steps"], start=1):
        lines.append(
            f"| {idx} | `{step['id']}` | v{step['from']} | v{step['to']} | "
            f"{'yes' if step['reversible'] else 'no'} | {'yes' if step['backup_required'] else 'no'} | {len(step['ops'])} |"
        )
    return {"plugin_id": PLUGIN_ID, "reachable": plan["reachable"], "markdown_runbook": "\n".join(lines)}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations for offline-schema-up."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "plan_migration_path":
        return plan_migration_path(**args)
    if name == "audit_migration_graph":
        return audit_migration_graph(**args)
    if name == "simulate_record_migration":
        return simulate_record_migration(**args)
    if name == "render_migration_runbook_md":
        return render_migration_runbook_md(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool/--args execution."""
    parser = argparse.ArgumentParser(description="Offline client schema migration planner.")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if ns.tool:
        payload = json.loads(ns.args)
        print(json.dumps(handle_tool_call(ns.tool, payload), ensure_ascii=False, indent=2))
        return 0
    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
