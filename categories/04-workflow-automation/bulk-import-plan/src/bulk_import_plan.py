"""Pure-stdlib bulk data migration/import wave ordering, chunking, and error-budget planner."""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-bulk-import-plan"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "order_import_waves",
        "description": "Order tables into FK-dependency topological import waves and detect cycles.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tables": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["tables"],
        },
    },
    {
        "name": "plan_table_chunks",
        "description": "Calculate row/byte-bounded batch sizes, chunk counts, and checkpoint offsets.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "table": {"type": "object"},
                "max_batch_rows": {"type": "integer", "minimum": 1},
                "max_batch_mb": {"type": "number", "minimum": 0.01},
                "write_rps": {"type": "number", "minimum": 0.1},
                "checkpoint_every_chunks": {"type": "integer", "minimum": 1},
            },
            "required": ["table"],
        },
    },
    {
        "name": "compute_error_budget",
        "description": "Calculate max tolerated failed rows per table under an error-rate budget.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tables": {"type": "array", "items": {"type": "object"}},
                "error_rate_budget_pct": {"type": "number", "minimum": 0, "maximum": 50},
            },
            "required": ["tables"],
        },
    },
    {
        "name": "estimate_total_import",
        "description": "Estimate parallel wave runtime, total bytes, and total chunk count.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tables": {"type": "array", "items": {"type": "object"}},
                "write_rps": {"type": "number", "minimum": 0.1},
                "max_batch_rows": {"type": "integer", "minimum": 1},
                "max_batch_mb": {"type": "number", "minimum": 0.01},
            },
            "required": ["tables"],
        },
    },
    {
        "name": "emit_import_runbook",
        "description": "Export a Markdown and JSON bulk-import execution runbook.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tables": {"type": "array", "items": {"type": "object"}},
                "plan_name": {"type": "string"},
                "write_rps": {"type": "number", "minimum": 0.1},
                "error_rate_budget_pct": {"type": "number", "minimum": 0, "maximum": 50},
            },
            "required": ["tables"],
        },
    },
]


def _normalize_tables(tables: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    if not isinstance(tables, list) or not tables:
        raise ValueError("tables must be a non-empty list of objects")
    by_name: dict[str, dict[str, Any]] = {}
    for idx, raw in enumerate(tables):
        name = str(raw.get("name", "")).strip()
        if not name:
            raise ValueError(f"table[{idx}]: 'name' is required")
        if name in by_name:
            raise ValueError(f"duplicate table name: '{name}'")
        rows = int(raw.get("rows", 0))
        avg_b = int(raw.get("avg_row_bytes", 512))
        if rows < 0 or avg_b < 1:
            raise ValueError(f"table '{name}': invalid rows or avg_row_bytes")
        deps = list(set(str(d).strip() for d in raw.get("depends_on", [])))
        by_name[name] = {"name": name, "rows": rows, "avg_row_bytes": avg_b, "depends_on": deps}

    for name, tb in by_name.items():
        for dep in tb["depends_on"]:
            if dep not in by_name:
                raise ValueError(f"table '{name}' references unknown parent table '{dep}'")
    return by_name


def order_import_waves(tables: list[dict[str, Any]]) -> dict[str, Any]:
    """Topologically order tables by foreign-key dependencies into import waves."""
    by_name = _normalize_tables(tables)
    indeg = {k: len(v["depends_on"]) for k, v in by_name.items()}
    children: dict[str, list[str]] = {k: [] for k in by_name}
    for name, tb in by_name.items():
        for dep in tb["depends_on"]:
            children[dep].append(name)

    waves: list[dict[str, Any]] = []
    ready = sorted(k for k, d in indeg.items() if d == 0)
    processed = 0
    while ready:
        wave_rows = sum(by_name[n]["rows"] for n in ready)
        waves.append({"wave_index": len(waves), "tables": ready, "table_count": len(ready), "wave_rows": wave_rows})
        nxt: list[str] = []
        for n in ready:
            processed += 1
            for ch in children[n]:
                indeg[ch] -= 1
                if indeg[ch] == 0:
                    nxt.append(ch)
        ready = sorted(nxt)

    if processed != len(by_name):
        cycled = sorted(k for k, d in indeg.items() if d > 0)
        raise ValueError(f"circular FK dependency detected involving: {cycled}")

    return {"table_count": len(by_name), "wave_count": len(waves), "waves": waves}


def plan_table_chunks(
    table: dict[str, Any],
    max_batch_rows: int = 5000,
    max_batch_mb: float = 5.0,
    write_rps: float = 500.0,
    checkpoint_every_chunks: int = 5,
) -> dict[str, Any]:
    """Compute row/byte-bounded batch size, chunk count, and checkpoint offsets."""
    if max_batch_rows < 1 or max_batch_mb <= 0 or write_rps <= 0 or checkpoint_every_chunks < 1:
        raise ValueError("invalid chunking parameters")
    name = str(table.get("name", "table"))
    rows = int(table.get("rows", 0))
    avg_b = int(table.get("avg_row_bytes", 512))
    if rows < 0 or avg_b < 1:
        raise ValueError("invalid rows or avg_row_bytes")

    byte_cap_rows = max(1, int((max_batch_mb * 1024 * 1024) // avg_b))
    eff_batch = min(max_batch_rows, byte_cap_rows)
    limiter = "byte_limit" if byte_cap_rows < max_batch_rows else "row_limit"
    chunk_count = math.ceil(rows / eff_batch) if rows > 0 else 0
    total_mb = round((rows * avg_b) / (1024 * 1024), 3)
    runtime_sec = round(rows / write_rps, 2) if rows > 0 else 0.0

    checkpoints: list[int] = []
    for c_idx in range(checkpoint_every_chunks, chunk_count + 1, checkpoint_every_chunks):
        checkpoints.append(min(rows, c_idx * eff_batch))
    if chunk_count > 0 and (not checkpoints or checkpoints[-1] != rows):
        checkpoints.append(rows)

    return {
        "table": name,
        "rows": rows,
        "total_mb": total_mb,
        "effective_batch_rows": eff_batch,
        "limiting_factor": limiter,
        "chunk_count": chunk_count,
        "estimated_runtime_sec": runtime_sec,
        "checkpoint_offsets": checkpoints,
    }


def compute_error_budget(tables: list[dict[str, Any]], error_rate_budget_pct: float = 0.5) -> dict[str, Any]:
    """Calculate maximum tolerated failed rows per table under error_rate_budget_pct."""
    if not (0.0 <= error_rate_budget_pct <= 50.0):
        raise ValueError("error_rate_budget_pct must be in [0, 50]")
    by_name = _normalize_tables(tables)
    items: list[dict[str, Any]] = []
    for name in sorted(by_name):
        rows = by_name[name]["rows"]
        max_bad = math.floor(rows * (error_rate_budget_pct / 100.0))
        items.append({
            "table": name,
            "rows": rows,
            "max_failed_rows": max_bad,
            "halt_threshold_rows": max_bad + 1,
        })
    return {
        "error_rate_budget_pct": error_rate_budget_pct,
        "total_rows": sum(i["rows"] for i in items),
        "total_max_failed_rows": sum(i["max_failed_rows"] for i in items),
        "tables": items,
    }


def estimate_total_import(
    tables: list[dict[str, Any]],
    write_rps: float = 500.0,
    max_batch_rows: int = 5000,
    max_batch_mb: float = 5.0,
) -> dict[str, Any]:
    """Estimate end-to-end runtime across FK waves (parallel within wave)."""
    by_name = _normalize_tables(tables)
    waves_info = order_import_waves(tables)
    total_sec = 0.0
    total_mb = 0.0
    total_chunks = 0
    wave_plans: list[dict[str, Any]] = []

    for w in waves_info["waves"]:
        chunks = [
            plan_table_chunks(by_name[n], max_batch_rows=max_batch_rows, max_batch_mb=max_batch_mb, write_rps=write_rps)
            for n in w["tables"]
        ]
        w_sec = max((c["estimated_runtime_sec"] for c in chunks), default=0.0)
        total_sec += w_sec
        total_mb += sum(c["total_mb"] for c in chunks)
        total_chunks += sum(c["chunk_count"] for c in chunks)
        wave_plans.append({
            "wave_index": w["wave_index"],
            "wave_runtime_sec": round(w_sec, 2),
            "tables": chunks,
        })

    return {
        "table_count": len(by_name),
        "wave_count": waves_info["wave_count"],
        "total_chunks": total_chunks,
        "total_mb": round(total_mb, 3),
        "total_seconds": round(total_sec, 2),
        "total_minutes": round(total_sec / 60.0, 2),
        "waves": wave_plans,
    }


def emit_import_runbook(
    tables: list[dict[str, Any]],
    plan_name: str = "bulk-import",
    write_rps: float = 500.0,
    error_rate_budget_pct: float = 0.5,
) -> dict[str, Any]:
    """Generate a Markdown and JSON bulk-import execution runbook."""
    est = estimate_total_import(tables, write_rps=write_rps)
    eb = compute_error_budget(tables, error_rate_budget_pct=error_rate_budget_pct)
    eb_map = {t["table"]: t for t in eb["tables"]}

    lines = [
        f"# Bulk Import Runbook: {plan_name}",
        "",
        f"- Tables: {est['table_count']} | Waves: {est['wave_count']} | Chunks: {est['total_chunks']} | Est: {est['total_minutes']} min",
        f"- Total size: {est['total_mb']} MB | Error budget: {error_rate_budget_pct}%",
        "",
    ]
    for w in est["waves"]:
        lines.append(f"## Wave {w['wave_index']} ({w['wave_runtime_sec']}s)")
        for tb in w["tables"]:
            halt = eb_map[tb["table"]]["halt_threshold_rows"]
            lines.append(
                f"- [ ] `{tb['table']}`: {tb['rows']} rows, batch={tb['effective_batch_rows']} ({tb['limiting_factor']}), chunks={tb['chunk_count']}, halt_at={halt} errors"
            )
        lines.append("")

    return {"plan_name": plan_name, "estimate": est, "error_budget": eb, "markdown": "\n".join(lines).strip()}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "order_import_waves":
            result = order_import_waves(args["tables"])
        elif tool_name == "plan_table_chunks":
            result = plan_table_chunks(
                args["table"],
                int(args.get("max_batch_rows", 5000)),
                float(args.get("max_batch_mb", 5.0)),
                float(args.get("write_rps", 500.0)),
                int(args.get("checkpoint_every_chunks", 5)),
            )
        elif tool_name == "compute_error_budget":
            result = compute_error_budget(args["tables"], float(args.get("error_rate_budget_pct", 0.5)))
        elif tool_name == "estimate_total_import":
            result = estimate_total_import(
                args["tables"],
                float(args.get("write_rps", 500.0)),
                int(args.get("max_batch_rows", 5000)),
                float(args.get("max_batch_mb", 5.0)),
            )
        elif tool_name == "emit_import_runbook":
            result = emit_import_runbook(
                args["tables"],
                str(args.get("plan_name", "bulk-import")),
                float(args.get("write_rps", 500.0)),
                float(args.get("error_rate_budget_pct", 0.5)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Bulk data import wave planner")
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
