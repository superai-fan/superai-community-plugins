"""Offline graph-database modeling and query review toolkit."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-graph-db-skill"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_supernode_risk",
        "description": "Audit node-label degree profiles for supernode hotspots and mitigation.",
        "input_schema": {
            "type": "object",
            "properties": {
                "node_labels": {"type": "array", "items": {"type": "object"}},
                "warn_degree": {"type": "integer"},
                "block_degree": {"type": "integer"},
            },
            "required": ["node_labels"],
        },
    },
    {
        "name": "audit_traversal_queries",
        "description": "Audit graph traversal queries for hop bounds, limits, timeouts, and indexes.",
        "input_schema": {
            "type": "object",
            "properties": {
                "queries": {"type": "array", "items": {"type": "object"}},
                "max_safe_hops": {"type": "integer"},
            },
            "required": ["queries"],
        },
    },
    {
        "name": "audit_graph_schema_indexes",
        "description": "Verify node-key constraints, edge direction hygiene, and property sizes.",
        "input_schema": {
            "type": "object",
            "properties": {
                "unique_constraints_defined": {"type": "boolean"},
                "consistent_edge_verbs": {"type": "boolean"},
                "stores_large_blobs_in_props": {"type": "boolean"},
                "models_nary_events_as_nodes": {"type": "boolean"},
            },
            "required": [],
        },
    },
    {
        "name": "audit_graph_backup_ops",
        "description": "Audit snapshot backups, encryption, restore drill age, and read replicas.",
        "input_schema": {
            "type": "object",
            "properties": {
                "encrypted_backups": {"type": "boolean"},
                "consistent_snapshot": {"type": "boolean"},
                "days_since_last_restore_drill": {"type": "integer"},
                "max_drill_age_days": {"type": "integer"},
                "read_replicas_configured": {"type": "boolean"},
            },
            "required": [],
        },
    },
    {
        "name": "render_graph_db_review",
        "description": "Render a Markdown graph-database modeling & query review report.",
        "input_schema": {
            "type": "object",
            "properties": {
                "graph_name": {"type": "string"},
                "node_labels": {"type": "array", "items": {"type": "object"}},
                "queries": {"type": "array", "items": {"type": "object"}},
                "schema": {"type": "object"},
                "backup": {"type": "object"},
            },
            "required": ["graph_name"],
        },
    },
]


def _audit_supernode_risk(args: dict[str, Any]) -> dict[str, Any]:
    labels = args.get("node_labels")
    if not isinstance(labels, list) or not labels:
        raise ValueError("node_labels must be a non-empty list")
    warn_deg = int(args.get("warn_degree", 1000))
    block_deg = int(args.get("block_degree", 10000))
    if warn_deg <= 0 or block_deg < warn_deg:
        raise ValueError("require 0 < warn_degree <= block_degree")

    blockers: list[str] = []
    warnings: list[str] = []
    details: list[dict[str, Any]] = []

    for item in labels:
        if not isinstance(item, dict) or not item.get("label"):
            raise ValueError("each node_label requires a label")
        lbl = str(item["label"]).strip()
        max_d = int(item.get("max_degree", 0))
        avg_d = float(item.get("avg_degree", 0.0))
        bucketed = bool(item.get("bucketed", False))
        if max_d < 0 or avg_d < 0:
            raise ValueError("degree stats must be non-negative")

        skew = round(max_d / avg_d, 1) if avg_d > 0 else 0.0
        risk = "low"
        if max_d >= block_deg and not bucketed:
            risk = "high"
            blockers.append(f"Label '{lbl}' max_degree ({max_d}) creates an unmitigated supernode (>= {block_deg}).")
        elif max_d >= warn_deg and not bucketed:
            risk = "medium"
            warnings.append(f"Label '{lbl}' max_degree ({max_d}) approaching supernode threshold; consider fan-out bucketing.")
        details.append({"label": lbl, "max_degree": max_d, "avg_degree": avg_d, "skew_ratio": skew, "bucketed": bucketed, "risk": risk})

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {"status": status, "total_labels": len(labels), "blockers": blockers, "warnings": warnings, "labels": details}


def _audit_traversal_queries(args: dict[str, Any]) -> dict[str, Any]:
    queries = args.get("queries")
    if not isinstance(queries, list) or not queries:
        raise ValueError("queries must be a non-empty list")
    max_safe = int(args.get("max_safe_hops", 4))

    blockers: list[str] = []
    warnings: list[str] = []
    details: list[dict[str, Any]] = []

    for q in queries:
        if not isinstance(q, dict) or not q.get("name"):
            raise ValueError("each query requires a name")
        qname = str(q["name"]).strip()
        hops = int(q.get("max_hops", 0))
        has_lim = bool(q.get("has_limit", False))
        timeout_ms = int(q.get("timeout_ms", 0))
        param = bool(q.get("parameterized", False))
        idx_entry = bool(q.get("uses_index_entry", False))

        issues: list[str] = []
        if hops <= 0:
            issues.append("unbounded_traversal")
            blockers.append(f"Query '{qname}' must set an explicit positive max_hops bound.")
        elif hops > max_safe:
            issues.append("deep_traversal")
            warnings.append(f"Query '{qname}' max_hops ({hops}) > {max_safe} risks exponential fan-out.")
        if not has_lim:
            issues.append("missing_limit")
            warnings.append(f"Query '{qname}' should enforce an explicit LIMIT cap.")
        if timeout_ms <= 0:
            issues.append("missing_timeout")
            blockers.append(f"Query '{qname}' must configure a positive timeout_ms.")
        if not param:
            issues.append("unparameterized_query")
            blockers.append(f"Query '{qname}' must use parameterized bindings (injection & plan-cache risk).")
        if not idx_entry:
            issues.append("unindexed_entry")
            warnings.append(f"Query '{qname}' entry node lookup should hit an index/unique constraint.")

        details.append({"name": qname, "max_hops": hops, "timeout_ms": timeout_ms, "issues": issues})

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {"status": status, "total_queries": len(queries), "blockers": blockers, "warnings": warnings, "queries": details}


def _audit_graph_schema_indexes(args: dict[str, Any]) -> dict[str, Any]:
    uniq = bool(args.get("unique_constraints_defined", False))
    verbs = bool(args.get("consistent_edge_verbs", True))
    blobs = bool(args.get("stores_large_blobs_in_props", False))
    nary = bool(args.get("models_nary_events_as_nodes", True))

    blockers: list[str] = []
    warnings: list[str] = []
    if not uniq:
        blockers.append("Define unique constraints/node keys on primary entity identifiers.")
    if blobs:
        blockers.append("Do not store large binary/text blobs in node properties; use external object storage references.")
    if not verbs:
        warnings.append("Standardize directional edge-type naming (e.g., UPPER_SNAKE_CASE verbs).")
    if not nary:
        warnings.append("Promote multi-participant or property-rich interactions to intermediate event nodes.")

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {"status": status, "blockers": blockers, "warnings": warnings}


def _audit_graph_backup_ops(args: dict[str, Any]) -> dict[str, Any]:
    enc = bool(args.get("encrypted_backups", False))
    snap = bool(args.get("consistent_snapshot", False))
    age = int(args.get("days_since_last_restore_drill", 999))
    max_age = int(args.get("max_drill_age_days", 90))
    replicas = bool(args.get("read_replicas_configured", False))

    blockers: list[str] = []
    warnings: list[str] = []
    if not enc:
        blockers.append("Encrypt graph database snapshots and transaction logs at rest.")
    if not snap:
        blockers.append("Use consistent graph snapshots (avoid raw file copy during active writes).")
    if age > max_age:
        warnings.append(f"Last restore drill was {age}d ago (target <= {max_age}d).")
    if not replicas:
        warnings.append("Add read replicas to isolate heavy analytical traversals from OLTP writes.")

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {"status": status, "days_since_last_restore_drill": age, "blockers": blockers, "warnings": warnings}


def _render_graph_db_review(args: dict[str, Any]) -> dict[str, Any]:
    name = str(args.get("graph_name", "")).strip()
    if not name:
        raise ValueError("graph_name is required")

    sections: list[str] = [f"# Graph-Database Modeling Review: {name}", ""]
    statuses: list[str] = []

    if args.get("node_labels"):
        r = _audit_supernode_risk({"node_labels": args["node_labels"]})
        statuses.append(r["status"])
        sections.extend(["## 1. Supernode Risk", f"- Status: **{r['status']}** (`{r['total_labels']}` labels)", ""])
    if args.get("queries"):
        r = _audit_traversal_queries({"queries": args["queries"]})
        statuses.append(r["status"])
        sections.extend(["## 2. Traversal Queries", f"- Status: **{r['status']}** (`{r['total_queries']}` queries)", ""])
    if isinstance(args.get("schema"), dict):
        r = _audit_graph_schema_indexes(args["schema"])
        statuses.append(r["status"])
        sections.extend(["## 3. Schema & Indexes", f"- Status: **{r['status']}**", ""])
    if isinstance(args.get("backup"), dict):
        r = _audit_graph_backup_ops(args["backup"])
        statuses.append(r["status"])
        sections.extend(["## 4. Backup & Operations", f"- Status: **{r['status']}** (drill age `{r['days_since_last_restore_drill']}d`)", ""])

    gate = "BLOCKED" if "BLOCKED" in statuses else ("CONDITIONAL" if "CONDITIONAL" in statuses else "READY")
    sections.insert(2, f"**Overall Gate: {gate}**")
    sections.insert(3, "")
    return {
        "graph_name": name,
        "gate_status": gate,
        "sections_evaluated": len(statuses),
        "markdown": "\n".join(sections).strip() + "\n",
    }


_HANDLERS = {
    "audit_supernode_risk": _audit_supernode_risk,
    "audit_traversal_queries": _audit_traversal_queries,
    "audit_graph_schema_indexes": _audit_graph_schema_indexes,
    "audit_graph_backup_ops": _audit_graph_backup_ops,
    "render_graph_db_review": _render_graph_db_review,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool call by name with JSON-serializable arguments."""
    handler = _HANDLERS.get(name)
    if handler is None:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
    try:
        result = handler(args if args is not None else {})
    except (TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool/--args."""
    parser = argparse.ArgumentParser(prog="graph-db-skill")
    parser.add_argument("--list-tools", action="store_true")
    parser.add_argument("--tool")
    parser.add_argument("--args", default="{}")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        payload = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(ns.tool, payload)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
