"""Pure-stdlib RFC 7644 SCIM 2.0 /Bulk request validator and rollback planner."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-scim-bulk-ops"

BULK_SCHEMA_URI = "urn:ietf:params:scim:api:messages:2.0:BulkRequest"
VALID_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
BULKID_PREFIX = "bulkId:"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "validate_bulk_request",
        "description": "Validate SCIM 2.0 BulkRequest schema, HTTP methods, unique bulkIds, and caps.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "request": {"type": "object"},
                "max_operations": {"type": "integer", "minimum": 1},
                "max_payload_bytes": {"type": "integer", "minimum": 128},
            },
            "required": ["request"],
        },
    },
    {
        "name": "resolve_bulk_order",
        "description": "Topologically sort SCIM Bulk operations based on bulkId: references.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "operations": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["operations"],
        },
    },
    {
        "name": "detect_bulk_cycles",
        "description": "Detect circular bulkId: dependencies and unresolved dangling references.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "operations": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["operations"],
        },
    },
    {
        "name": "plan_partial_rollback",
        "description": "Emit reverse-order compensating rollback actions for operations completed before a failure.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "operations": {"type": "array", "items": {"type": "object"}},
                "failed_index": {"type": "integer", "minimum": 0},
            },
            "required": ["operations", "failed_index"],
        },
    },
    {
        "name": "render_bulk_report_markdown",
        "description": "Export a concise Markdown report covering bulk validation and dependency order.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "request": {"type": "object"},
                "title": {"type": "string"},
            },
            "required": ["request"],
        },
    },
]


def _extract_bulk_refs(obj: Any) -> set[str]:
    refs: set[str] = set()
    if isinstance(obj, str):
        if obj.startswith(BULKID_PREFIX):
            ref = obj[len(BULKID_PREFIX):].strip()
            if ref:
                refs.add(ref)
        elif BULKID_PREFIX in obj:
            tail = obj.split(BULKID_PREFIX, 1)[1].split("/", 1)[0].strip()
            if tail:
                refs.add(tail)
    elif isinstance(obj, dict):
        for val in obj.values():
            refs.update(_extract_bulk_refs(val))
    elif isinstance(obj, list):
        for item in obj:
            refs.update(_extract_bulk_refs(item))
    return refs


def _build_graph(operations: list[dict[str, Any]]) -> tuple[dict[str, int], dict[int, set[str]], list[str]]:
    id_to_idx: dict[str, int] = {}
    deps: dict[int, set[str]] = {}
    dangling: list[str] = []
    for idx, op in enumerate(operations):
        bid = str(op.get("bulkId", "")).strip()
        if bid and bid not in id_to_idx:
            id_to_idx[bid] = idx
    for idx, op in enumerate(operations):
        refs = _extract_bulk_refs({"path": op.get("path", ""), "data": op.get("data", {})})
        deps[idx] = refs
        for ref in sorted(refs):
            if ref not in id_to_idx:
                dangling.append(f"op[{idx}]->{ref}")
    return id_to_idx, deps, dangling


def detect_bulk_cycles(operations: list[dict[str, Any]]) -> dict[str, Any]:
    """Detect circular bulkId references and dangling unresolved references."""
    if not isinstance(operations, list):
        raise ValueError("operations must be a list")
    id_to_idx, deps, dangling = _build_graph(operations)
    adj: dict[int, list[int]] = {
        idx: sorted({id_to_idx[r] for r in refs if r in id_to_idx})
        for idx, refs in deps.items()
    }

    state = {i: 0 for i in range(len(operations))}
    stack: list[int] = []
    cycles: list[list[int]] = []

    def _dfs(node: int) -> None:
        state[node] = 1
        stack.append(node)
        for nxt in adj[node]:
            if state[nxt] == 0:
                _dfs(nxt)
            elif state[nxt] == 1:
                pos = stack.index(nxt)
                cycles.append(stack[pos:] + [nxt])
        stack.pop()
        state[node] = 2

    for i in range(len(operations)):
        if state[i] == 0:
            _dfs(i)

    return {
        "operation_count": len(operations),
        "has_cycles": len(cycles) > 0,
        "cycle_count": len(cycles),
        "cycles": cycles,
        "dangling_refs": dangling,
    }


def resolve_bulk_order(operations: list[dict[str, Any]]) -> dict[str, Any]:
    """Topologically sort operations so each bulkId target runs before dependents."""
    if not isinstance(operations, list):
        raise ValueError("operations must be a list")
    id_to_idx, deps, dangling = _build_graph(operations)
    cycle_info = detect_bulk_cycles(operations)
    if cycle_info["has_cycles"]:
        return {
            "resolvable": False,
            "order": [],
            "cycles": cycle_info["cycles"],
            "dangling_refs": dangling,
        }

    # Build Kahn's algorithm: dep_idx -> node_idx
    indegree = {i: 0 for i in range(len(operations))}
    dependents: dict[int, list[int]] = {i: [] for i in range(len(operations))}
    for idx, refs in deps.items():
        for ref in refs:
            if ref in id_to_idx and id_to_idx[ref] != idx:
                src = id_to_idx[ref]
                dependents[src].append(idx)
                indegree[idx] += 1

    ready = sorted(i for i, deg in indegree.items() if deg == 0)
    ordered: list[dict[str, Any]] = []
    while ready:
        cur = ready.pop(0)
        op = operations[cur]
        ordered.append({
            "original_index": cur,
            "method": str(op.get("method", "")).upper(),
            "path": str(op.get("path", "")),
            "bulkId": str(op.get("bulkId", "")),
        })
        for nxt in sorted(dependents[cur]):
            indegree[nxt] -= 1
            if indegree[nxt] == 0:
                ready.append(nxt)
        ready.sort()

    return {
        "resolvable": len(ordered) == len(operations) and not dangling,
        "operation_count": len(operations),
        "order": ordered,
        "dangling_refs": dangling,
    }


def validate_bulk_request(
    request: dict[str, Any],
    max_operations: int = 100,
    max_payload_bytes: int = 1048576,
) -> dict[str, Any]:
    """Validate SCIM 2.0 BulkRequest schema, caps, methods, unique bulkIds, and dependencies."""
    if not isinstance(request, dict):
        raise ValueError("request must be an object")
    issues: list[dict[str, str]] = []
    schemas = request.get("schemas") or []
    if BULK_SCHEMA_URI not in schemas:
        issues.append({"severity": "error", "code": "missing_bulk_schema", "detail": f"Missing schema '{BULK_SCHEMA_URI}'"})

    ops = request.get("Operations")
    if not isinstance(ops, list) or not ops:
        issues.append({"severity": "error", "code": "empty_operations", "detail": "Operations must be a non-empty list"})
        return {"valid": False, "operation_count": 0, "issue_count": len(issues), "issues": issues}

    payload_bytes = len(json.dumps(request, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
    if payload_bytes > int(max_payload_bytes):
        issues.append({"severity": "error", "code": "payload_too_large", "detail": f"{payload_bytes} bytes exceeds {max_payload_bytes}"})
    if len(ops) > int(max_operations):
        issues.append({"severity": "error", "code": "too_many_operations", "detail": f"{len(ops)} ops exceeds {max_operations}"})

    seen_ids: set[str] = set()
    for idx, op in enumerate(ops):
        if not isinstance(op, dict):
            issues.append({"severity": "error", "code": "invalid_operation", "detail": f"Operations[{idx}] must be an object"})
            continue
        method = str(op.get("method", "")).upper()
        path = str(op.get("path", "")).strip()
        bid = str(op.get("bulkId", "")).strip()
        if method not in VALID_METHODS:
            issues.append({"severity": "error", "code": "invalid_method", "detail": f"op[{idx}] unsupported method '{method}'"})
        if not path.startswith("/"):
            issues.append({"severity": "error", "code": "invalid_path", "detail": f"op[{idx}] path must start with '/'"})
        if method == "POST" and not bid:
            issues.append({"severity": "warning", "code": "missing_bulkid", "detail": f"op[{idx}] POST recommends a bulkId"})
        if bid:
            if bid in seen_ids:
                issues.append({"severity": "error", "code": "duplicate_bulkid", "detail": f"Duplicate bulkId '{bid}'"})
            seen_ids.add(bid)

    cyc = detect_bulk_cycles(ops)
    if cyc["has_cycles"]:
        issues.append({"severity": "error", "code": "circular_bulkid_ref", "detail": f"Cycles: {cyc['cycles']}"})
    if cyc["dangling_refs"]:
        issues.append({"severity": "error", "code": "dangling_bulkid_ref", "detail": f"Unresolved refs: {cyc['dangling_refs']}"})

    err_count = sum(1 for i in issues if i["severity"] == "error")
    return {
        "valid": err_count == 0,
        "operation_count": len(ops),
        "payload_bytes": payload_bytes,
        "error_count": err_count,
        "issue_count": len(issues),
        "issues": issues,
    }


def plan_partial_rollback(operations: list[dict[str, Any]], failed_index: int) -> dict[str, Any]:
    """Generate reverse-order compensating actions for ops succeeded before failed_index."""
    if not isinstance(operations, list) or not operations:
        raise ValueError("operations must be a non-empty list")
    fi = int(failed_index)
    if not (0 <= fi < len(operations)):
        raise ValueError("failed_index out of range")

    actions: list[dict[str, Any]] = []
    manual_review = 0
    for idx in range(fi - 1, -1, -1):
        op = operations[idx]
        method = str(op.get("method", "")).upper()
        path = str(op.get("path", ""))
        bid = str(op.get("bulkId", ""))
        if method == "POST":
            target = f"{path}/<id-of:{bid}>" if bid else f"{path}/<created-id-{idx}>"
            actions.append({"original_index": idx, "compensating_method": "DELETE", "target": target, "automated": True})
        elif method in {"PUT", "PATCH"}:
            actions.append({"original_index": idx, "compensating_method": "PUT", "target": path, "note": "restore_prior_snapshot", "automated": True})
        else:
            manual_review += 1
            actions.append({"original_index": idx, "compensating_method": "MANUAL_RESTORE", "target": path, "note": "cannot_auto_undo_delete", "automated": False})

    return {
        "failed_index": fi,
        "rollback_step_count": len(actions),
        "manual_review_count": manual_review,
        "actions": actions,
    }


def render_bulk_report_markdown(request: dict[str, Any], title: str = "SCIM Bulk Validation") -> dict[str, Any]:
    """Render a concise Markdown summary of bulk validation and execution order."""
    val = validate_bulk_request(request)
    ops = request.get("Operations") or []
    order = resolve_bulk_order(ops) if isinstance(ops, list) else {"order": []}
    lines = [
        f"# {title}",
        "",
        f"- Operations: {val['operation_count']} | Valid: {val['valid']} | Bytes: {val.get('payload_bytes', 0)} | Errors: {val.get('error_count', 0)}",
        "",
        "| Step | Orig Idx | Method | Path | bulkId |",
        "| ---: | ---: | --- | --- | --- |",
    ]
    for step_idx, row in enumerate(order.get("order", []), start=1):
        lines.append(f"| {step_idx} | {row['original_index']} | `{row['method']}` | `{row['path']}` | {row['bulkId'] or '-'} |")
    return {"format": "markdown", "content": "\n".join(lines), "valid": val["valid"]}


_HANDLERS = {
    "validate_bulk_request": validate_bulk_request,
    "resolve_bulk_order": resolve_bulk_order,
    "detect_bulk_cycles": detect_bulk_cycles,
    "plan_partial_rollback": plan_partial_rollback,
    "render_bulk_report_markdown": render_bulk_report_markdown,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a plugin tool call with structured ok/error envelopes."""
    if name not in _HANDLERS:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
    try:
        payload = args if args is not None else {}
        if not isinstance(payload, dict):
            raise ValueError("Tool args must be a JSON object")
        result = _HANDLERS[name](**payload)
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (TypeError, ValueError, KeyError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="RFC 7644 SCIM 2.0 Bulk validator")
    parser.add_argument("--list-tools", action="store_true", help="Print available tool specs as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object arguments for the tool")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.print_help(sys.stderr)
        return 2
    try:
        parsed = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "plugin_id": PLUGIN_ID, "tool": ns.tool, "error": f"Invalid JSON args: {exc}"}))
        return 2
    response = handle_tool(ns.tool, parsed)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
