#!/usr/bin/env python3
"""Win Proc & GPU Board: pure-Python analyzer for JSON/CSV metrics snapshots."""

from __future__ import annotations

import argparse
import csv
from html import escape as xml_escape
import io
import json
import sys
from typing import Any

PLUGIN_ID = "superai-win-proc-gpu-board"

_ZOMBIE_STATES = frozenset({"zombie", "defunct", "z", "stopped", "dead"})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "analyze_snapshot",
        "description": "Parse a JSON or CSV process/GPU snapshot and return top consumers, idle/zombie candidates, and alerts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "snapshot": {
                    "description": "JSON string, CSV string, or structured dict/list snapshot.",
                },
                "format": {"type": "string", "enum": ["auto", "json", "csv"], "default": "auto"},
                "top_n": {"type": "integer", "minimum": 1, "maximum": 50, "default": 5},
                "ram_mb_warn": {"type": "number", "minimum": 0, "default": 2048.0},
                "cpu_pct_warn": {"type": "number", "minimum": 0, "default": 85.0},
                "vram_pct_warn": {"type": "number", "minimum": 0, "maximum": 100, "default": 85.0},
                "gpu_temp_warn": {"type": "number", "minimum": 0, "default": 82.0},
                "idle_ram_mb": {"type": "number", "minimum": 0, "default": 256.0},
            },
            "required": ["snapshot"],
            "additionalProperties": False,
        },
    },
    {
        "name": "render_utilization_board",
        "description": "Render a Markdown and/or SVG utilization bar board from a process/GPU snapshot.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "snapshot": {"description": "JSON string, CSV string, or structured dict/list snapshot."},
                "format": {"type": "string", "enum": ["auto", "json", "csv"], "default": "auto"},
                "output": {"type": "string", "enum": ["markdown", "svg", "both"], "default": "both"},
                "top_n": {"type": "integer", "minimum": 1, "maximum": 20, "default": 6},
                "title": {"type": "string", "default": "WSL/Windows Proc & GPU Board"},
            },
            "required": ["snapshot"],
            "additionalProperties": False,
        },
    },
    {
        "name": "diff_snapshots",
        "description": "Compare a baseline snapshot and a current snapshot to surface RAM/VRAM deltas.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "baseline": {"description": "Baseline snapshot (JSON, CSV, dict, or list)."},
                "current": {"description": "Current snapshot (JSON, CSV, dict, or list)."},
                "format": {"type": "string", "enum": ["auto", "json", "csv"], "default": "auto"},
            },
            "required": ["baseline", "current"],
            "additionalProperties": False,
        },
    },
]


def _to_float(val: Any, default: float = 0.0) -> float:
    if val is None or val == "":
        return default
    try:
        return float(val)
    except (TypeError, ValueError):
        return default


def _to_int(val: Any, default: int = 0) -> int:
    if val is None or val == "":
        return default
    try:
        return int(float(val))
    except (TypeError, ValueError):
        return default


def _normalize_process(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "pid": _to_int(row.get("pid", 0)),
        "name": str(row.get("name") or row.get("process") or "unknown").strip(),
        "env": str(row.get("env") or row.get("host") or "host").strip(),
        "status": str(row.get("status") or row.get("state") or "running").strip().lower(),
        "ram_mb": round(_to_float(row.get("ram_mb", row.get("memory_mb", 0.0))), 2),
        "vram_mb": round(_to_float(row.get("vram_mb", 0.0)), 2),
        "cpu_pct": round(_to_float(row.get("cpu_pct", 0.0)), 2),
        "gpu_pct": round(_to_float(row.get("gpu_pct", 0.0)), 2),
        "idle_seconds": round(_to_float(row.get("idle_seconds", 0.0)), 1),
    }


def _normalize_gpu(row: dict[str, Any], idx: int) -> dict[str, Any]:
    used = _to_float(row.get("vram_used_mb", row.get("memory_used_mb", 0.0)))
    total = _to_float(row.get("vram_total_mb", row.get("memory_total_mb", 0.0)))
    pct = round((used / total) * 100.0, 1) if total > 0 else round(_to_float(row.get("vram_pct", 0.0)), 1)
    return {
        "index": _to_int(row.get("index", idx), idx),
        "name": str(row.get("name") or f"GPU-{idx}").strip(),
        "vram_used_mb": round(used, 2),
        "vram_total_mb": round(total, 2),
        "vram_pct": min(100.0, max(0.0, pct)),
        "util_pct": round(min(100.0, max(0.0, _to_float(row.get("util_pct", 0.0)))), 1),
        "temp_c": round(_to_float(row.get("temp_c", 0.0)), 1),
    }


def parse_snapshot(snapshot: Any, fmt: str = "auto") -> dict[str, list[dict[str, Any]]]:
    """Parse JSON or CSV snapshot payloads into normalized process and GPU lists."""
    if fmt not in ("auto", "json", "csv"):
        raise ValueError(f"Unsupported format: {fmt!r}")

    data: Any = snapshot
    if isinstance(snapshot, str):
        text = snapshot.strip().lstrip("\ufeff")
        if not text:
            raise ValueError("Snapshot string must not be empty")
        chosen = fmt
        if chosen == "auto":
            chosen = "json" if text[0] in ("{", "[") else "csv"
        if chosen == "json":
            try:
                data = json.loads(text)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid JSON snapshot: {exc}") from exc
        else:
            reader = csv.DictReader(io.StringIO(text))
            if not reader.fieldnames:
                raise ValueError("CSV snapshot is missing header row")
            rows = [dict(r) for r in reader]
            if "vram_total_mb" in reader.fieldnames or "memory_total_mb" in reader.fieldnames:
                return {"processes": [], "gpus": [_normalize_gpu(r, i) for i, r in enumerate(rows)]}
            return {"processes": [_normalize_process(r) for r in rows], "gpus": []}

    if isinstance(data, list):
        return {"processes": [_normalize_process(r) for r in data if isinstance(r, dict)], "gpus": []}
    if isinstance(data, dict):
        raw_procs = data.get("processes", [])
        raw_gpus = data.get("gpus", [])
        if not isinstance(raw_procs, list) or not isinstance(raw_gpus, list):
            raise ValueError("Snapshot dict fields 'processes' and 'gpus' must be lists")
        return {
            "processes": [_normalize_process(r) for r in raw_procs if isinstance(r, dict)],
            "gpus": [_normalize_gpu(g, i) for i, g in enumerate(raw_gpus) if isinstance(g, dict)],
        }
    raise ValueError("Snapshot must be a JSON/CSV string, list, or dict")


def analyze_snapshot(
    snapshot: Any,
    fmt: str = "auto",
    top_n: int = 5,
    ram_mb_warn: float = 2048.0,
    cpu_pct_warn: float = 85.0,
    vram_pct_warn: float = 85.0,
    gpu_temp_warn: float = 82.0,
    idle_ram_mb: float = 256.0,
) -> dict[str, Any]:
    """Compute top consumers, idle/zombie candidates, totals, and threshold alerts."""
    parsed = parse_snapshot(snapshot, fmt)
    procs = parsed["processes"]
    gpus = parsed["gpus"]

    top_ram = sorted(procs, key=lambda p: p["ram_mb"], reverse=True)[:top_n]
    top_vram = sorted([p for p in procs if p["vram_mb"] > 0], key=lambda p: p["vram_mb"], reverse=True)[:top_n]

    zombies = [p for p in procs if p["status"] in _ZOMBIE_STATES]
    idle_candidates = [
        p
        for p in procs
        if p["status"] not in _ZOMBIE_STATES
        and p["cpu_pct"] <= 0.5
        and p["gpu_pct"] <= 0.5
        and p["ram_mb"] >= idle_ram_mb
        and p["idle_seconds"] >= 300
    ]

    alerts: list[dict[str, Any]] = []
    for p in procs:
        if p["ram_mb"] >= ram_mb_warn:
            alerts.append({"severity": "warning", "scope": "process", "target": f"{p['name']}({p['pid']})", "metric": "ram_mb", "value": p["ram_mb"], "threshold": ram_mb_warn})
        if p["cpu_pct"] >= cpu_pct_warn:
            alerts.append({"severity": "warning", "scope": "process", "target": f"{p['name']}({p['pid']})", "metric": "cpu_pct", "value": p["cpu_pct"], "threshold": cpu_pct_warn})
        if p["status"] in _ZOMBIE_STATES:
            alerts.append({"severity": "alert", "scope": "process", "target": f"{p['name']}({p['pid']})", "metric": "status", "value": p["status"], "threshold": "running"})

    for g in gpus:
        if g["vram_pct"] >= vram_pct_warn:
            alerts.append({"severity": "alert", "scope": "gpu", "target": f"{g['name']}#{g['index']}", "metric": "vram_pct", "value": g["vram_pct"], "threshold": vram_pct_warn})
        if g["temp_c"] >= gpu_temp_warn:
            alerts.append({"severity": "alert", "scope": "gpu", "target": f"{g['name']}#{g['index']}", "metric": "temp_c", "value": g["temp_c"], "threshold": gpu_temp_warn})

    return {
        "process_count": len(procs),
        "gpu_count": len(gpus),
        "total_ram_mb": round(sum(p["ram_mb"] for p in procs), 2),
        "total_proc_vram_mb": round(sum(p["vram_mb"] for p in procs), 2),
        "total_gpu_vram_used_mb": round(sum(g["vram_used_mb"] for g in gpus), 2),
        "total_gpu_vram_mb": round(sum(g["vram_total_mb"] for g in gpus), 2),
        "top_ram": top_ram,
        "top_vram": top_vram,
        "zombie_candidates": zombies,
        "idle_candidates": idle_candidates,
        "alerts": alerts,
    }


def _bar_text(pct: float, width: int = 16) -> str:
    clamped = max(0.0, min(100.0, pct))
    filled = int(round((clamped / 100.0) * width))
    return "█" * filled + "░" * (width - filled)


def _bar_color(pct: float) -> str:
    if pct >= 85.0:
        return "#d9534f"
    if pct >= 65.0:
        return "#f0ad4e"
    return "#3b82f6"


def render_utilization_board(
    snapshot: Any,
    fmt: str = "auto",
    output: str = "both",
    top_n: int = 6,
    title: str = "WSL/Windows Proc & GPU Board",
) -> dict[str, Any]:
    """Generate Markdown and/or SVG utilization bar visualizations."""
    if output not in ("markdown", "svg", "both"):
        raise ValueError(f"Unsupported output mode: {output!r}")
    parsed = parse_snapshot(snapshot, fmt)
    procs = sorted(parsed["processes"], key=lambda p: (p["ram_mb"] + p["vram_mb"]), reverse=True)[:top_n]
    gpus = parsed["gpus"]

    max_ram = max((p["ram_mb"] for p in procs), default=1.0) or 1.0
    result: dict[str, Any] = {"title": title}

    if output in ("markdown", "both"):
        lines = [f"### {title}", ""]
        if gpus:
            lines.extend(["| GPU | Util | VRAM | Temp | Bar |", "|---|---:|---:|---:|---|"])
            for g in gpus:
                lines.append(
                    f"| {g['name']} (#{g['index']}) | {g['util_pct']:.1f}% | "
                    f"{g['vram_used_mb']:.0f}/{g['vram_total_mb']:.0f} MB ({g['vram_pct']:.1f}%) | "
                    f"{g['temp_c']:.0f}C | `{_bar_text(g['vram_pct'])}` |"
                )
            lines.append("")
        if procs:
            lines.extend(["| PID | Process | Env | RAM MB | VRAM MB | CPU% | Bar |", "|---:|---|---|---:|---:|---:|---|"])
            for p in procs:
                rel_pct = (p["ram_mb"] / max_ram) * 100.0
                lines.append(
                    f"| {p['pid']} | {p['name']} | {p['env']} | {p['ram_mb']:.1f} | "
                    f"{p['vram_mb']:.1f} | {p['cpu_pct']:.1f}% | `{_bar_text(rel_pct)}` |"
                )
        result["markdown"] = "\n".join(lines)

    if output in ("svg", "both"):
        bars: list[tuple[str, float, str]] = []
        for g in gpus:
            bars.append((f"GPU {g['index']}: {g['name']}", g["vram_pct"], f"{g['vram_pct']:.1f}% VRAM"))
        for p in procs:
            rel_pct = (p["ram_mb"] / max_ram) * 100.0
            bars.append((f"{p['name']} ({p['pid']})", rel_pct, f"{p['ram_mb']:.0f} MB RAM"))

        width = 640
        row_h = 30
        height = 56 + max(1, len(bars)) * row_h + 16
        svg_lines = [
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
            f'  <rect width="{width}" height="{height}" rx="8" fill="#111827"/>',
            f'  <text x="20" y="34" fill="#f9fafb" font-family="sans-serif" font-size="16" font-weight="600">{xml_escape(title)}</text>',
        ]
        for idx, (label, pct, metric_text) in enumerate(bars):
            y = 56 + idx * row_h
            bar_w = int(round((max(0.0, min(100.0, pct)) / 100.0) * 280))
            svg_lines.extend([
                f'  <text x="20" y="{y + 15}" fill="#d1d5db" font-family="sans-serif" font-size="12">{xml_escape(label[:26])}</text>',
                f'  <rect x="210" y="{y + 3}" width="280" height="16" rx="4" fill="#374151"/>',
                f'  <rect x="210" y="{y + 3}" width="{bar_w}" height="16" rx="4" fill="{_bar_color(pct)}"/>',
                f'  <text x="502" y="{y + 15}" fill="#e5e7eb" font-family="monospace" font-size="11">{xml_escape(metric_text)}</text>',
            ])
        svg_lines.append("</svg>")
        result["svg"] = "\n".join(svg_lines)

    return result


def diff_snapshots(baseline: Any, current: Any, fmt: str = "auto") -> dict[str, Any]:
    """Compute RAM and VRAM deltas between baseline and current snapshots."""
    b = parse_snapshot(baseline, fmt)
    c = parse_snapshot(current, fmt)

    b_map = {p["pid"]: p for p in b["processes"]}
    c_map = {p["pid"]: p for p in c["processes"]}

    new_procs = [c_map[pid] for pid in sorted(set(c_map) - set(b_map))]
    exited_procs = [b_map[pid] for pid in sorted(set(b_map) - set(c_map))]
    deltas: list[dict[str, Any]] = []
    for pid in sorted(set(b_map) & set(c_map)):
        ram_d = round(c_map[pid]["ram_mb"] - b_map[pid]["ram_mb"], 2)
        vram_d = round(c_map[pid]["vram_mb"] - b_map[pid]["vram_mb"], 2)
        if ram_d != 0 or vram_d != 0:
            deltas.append({"pid": pid, "name": c_map[pid]["name"], "ram_delta_mb": ram_d, "vram_delta_mb": vram_d})

    deltas.sort(key=lambda d: abs(d["ram_delta_mb"]) + abs(d["vram_delta_mb"]), reverse=True)
    return {
        "ram_total_delta_mb": round(sum(p["ram_mb"] for p in c["processes"]) - sum(p["ram_mb"] for p in b["processes"]), 2),
        "vram_total_delta_mb": round(sum(p["vram_mb"] for p in c["processes"]) - sum(p["vram_mb"] for p in b["processes"]), 2),
        "new_processes": new_procs,
        "exited_processes": exited_procs,
        "process_deltas": deltas,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP-compatible tool call."""
    args = arguments if isinstance(arguments, dict) else {}
    try:
        if tool_name == "analyze_snapshot":
            return {
                "ok": True,
                "result": analyze_snapshot(
                    snapshot=args["snapshot"],
                    fmt=args.get("format", "auto"),
                    top_n=int(args.get("top_n", 5)),
                    ram_mb_warn=float(args.get("ram_mb_warn", 2048.0)),
                    cpu_pct_warn=float(args.get("cpu_pct_warn", 85.0)),
                    vram_pct_warn=float(args.get("vram_pct_warn", 85.0)),
                    gpu_temp_warn=float(args.get("gpu_temp_warn", 82.0)),
                    idle_ram_mb=float(args.get("idle_ram_mb", 256.0)),
                ),
            }
        if tool_name == "render_utilization_board":
            return {
                "ok": True,
                "result": render_utilization_board(
                    snapshot=args["snapshot"],
                    fmt=args.get("format", "auto"),
                    output=args.get("output", "both"),
                    top_n=int(args.get("top_n", 6)),
                    title=str(args.get("title", "WSL/Windows Proc & GPU Board")),
                ),
            }
        if tool_name == "diff_snapshots":
            return {
                "ok": True,
                "result": diff_snapshots(
                    baseline=args["baseline"],
                    current=args["current"],
                    fmt=args.get("format", "auto"),
                ),
            }
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except KeyError as exc:
        return {"ok": False, "error": f"Missing required argument: {exc.args[0]}"}
    except (TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Win Proc & GPU Board CLI")
    parser.add_argument("--list-tools", action="store_true")
    parser.add_argument("--tool", type=str)
    parser.add_argument("--args", type=str, default="{}")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        print(json.dumps({"ok": False, "error": "Provide --list-tools or --tool"}, ensure_ascii=False))
        return 1
    try:
        call_args = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}, ensure_ascii=False))
        return 1
    response = handle_tool(parsed.tool, call_args)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
