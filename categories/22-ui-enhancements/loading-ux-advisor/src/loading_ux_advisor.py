"""Pure-stdlib perceived-latency threshold mapper, spinner anti-flicker auditor, and staged copy helper."""

from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
from typing import Any

PLUGIN_ID = "superai-loading-ux-advisor"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "recommend_loading_pattern",
        "description": "Map p50/p95 latency and task properties to the optimal loading UX pattern.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "p50_ms": {"type": "number", "minimum": 0},
                "p95_ms": {"type": "number", "minimum": 0},
                "determinate": {"type": "boolean", "default": False},
                "layout_known": {"type": "boolean", "default": True},
                "cancellable": {"type": "boolean", "default": False},
            },
            "required": ["p50_ms"],
        },
    },
    {
        "name": "audit_spinner_config",
        "description": "Audit spinner/skeleton anti-flicker delay, minimum duration, and ARIA settings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "delay_show_ms": {"type": "integer", "default": 150},
                "min_visible_ms": {"type": "integer", "default": 300},
                "has_aria_busy": {"type": "boolean", "default": True},
                "has_status_role": {"type": "boolean", "default": True},
                "respects_reduced_motion": {"type": "boolean", "default": True},
                "expected_ms": {"type": "number", "default": 1000},
                "has_cancel": {"type": "boolean", "default": False},
            },
        },
    },
    {
        "name": "compute_latency_percentiles",
        "description": "Compute p50/p90/p95/p99 percentiles and threshold buckets from latency samples.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "samples_ms": {"type": "array", "items": {"type": "number"}},
                "layout_known": {"type": "boolean", "default": True},
            },
            "required": ["samples_ms"],
        },
    },
    {
        "name": "generate_staged_progress_copy",
        "description": "Generate bilingual EN/ZH multi-stage progress status messages for long operations.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "task_name": {"type": "string", "default": "Task"},
                "expected_ms": {"type": "number", "default": 8000},
            },
        },
    },
]


def recommend_loading_pattern(
    p50_ms: float,
    p95_ms: float | None = None,
    determinate: bool = False,
    layout_known: bool = True,
    cancellable: bool = False,
) -> dict[str, Any]:
    """Recommend loading feedback pattern based on perceived-latency thresholds."""
    if p50_ms < 0:
        raise ValueError("p50_ms must be non-negative")
    tail = float(p95_ms) if p95_ms is not None else float(p50_ms)
    if tail < p50_ms:
        tail = float(p50_ms)

    if tail <= 100:
        pattern = "instant"
        delay_show_ms = 0
        min_visible_ms = 0
        en = "No loader needed; update UI immediately within the 100ms instant threshold."
        zh = "无需加载指示器，100ms 内可直接完成即时状态更新。"
    elif tail <= 400:
        pattern = "optimistic_subtle"
        delay_show_ms = 150
        min_visible_ms = 250
        en = "Use optimistic UI updates or a subtle pressed/busy state; suppress spinners to prevent flicker."
        zh = "建议采用乐观更新或轻量按钮禁用态，避免闪现转圈动画。"
    elif tail <= 2500:
        pattern = "skeleton" if layout_known else "inline_spinner"
        delay_show_ms = 150
        min_visible_ms = 350
        if layout_known:
            en = "Show a layout-matched skeleton placeholder after a 150ms delay to preserve visual stability."
            zh = "延迟 150ms 后展示与最终布局一致的骨架屏，减少布局抖动。"
        else:
            en = "Show an inline spinner after a 150ms delay with aria-busy=\"true\"."
            zh = "延迟 150ms 后展示内联加载图标，并设置 aria-busy=\"true\"。"
    elif tail <= 10000:
        pattern = "determinate_bar" if determinate else "staged_status"
        delay_show_ms = 200
        min_visible_ms = 500
        if determinate:
            en = "Display a determinate progress bar with percentage and remaining-step hint."
            zh = "展示带百分比与步骤说明的确定性进度条。"
        else:
            en = "Display staged status copy explaining what is happening, plus an optional Cancel action."
            zh = "展示分阶段进度文案说明当前处理环节，并建议提供取消操作。"
    else:
        pattern = "background_job"
        delay_show_ms = 200
        min_visible_ms = 500
        en = "Move work to a non-blocking background job with progress drawer, toast completion, and cancel control."
        zh = "建议转为非阻塞后台任务，配合进度抽屉、完成通知及取消按钮。"

    show_cancel = cancellable or tail > 8000
    return {
        "p50_ms": round(float(p50_ms), 1),
        "p95_ms": round(tail, 1),
        "pattern": pattern,
        "anti_flicker": {
            "delay_show_ms": delay_show_ms,
            "min_visible_ms": min_visible_ms,
        },
        "show_cancel_recommended": show_cancel,
        "aria_busy_required": pattern != "instant",
        "rationale_en": en,
        "rationale_zh": zh,
    }


def audit_spinner_config(
    delay_show_ms: int = 150,
    min_visible_ms: int = 300,
    has_aria_busy: bool = True,
    has_status_role: bool = True,
    respects_reduced_motion: bool = True,
    expected_ms: float = 1000.0,
    has_cancel: bool = False,
) -> dict[str, Any]:
    """Audit loading indicator configuration for flicker, accessibility, and cancel UX."""
    findings: list[dict[str, str]] = []
    score = 100

    if delay_show_ms < 120:
        score -= 15
        findings.append(
            {
                "severity": "warning",
                "rule": "flash-of-loader",
                "message_en": f"delay_show_ms={delay_show_ms} may flash loaders on fast responses; recommend 150-200ms.",
                "message_zh": f"延迟显示 {delay_show_ms}ms 偏短，快速响应时易闪烁，建议设为 150-200ms。",
            }
        )
    if min_visible_ms < 300:
        score -= 15
        findings.append(
            {
                "severity": "warning",
                "rule": "flicker-hide",
                "message_en": f"min_visible_ms={min_visible_ms} causes abrupt flicker; keep loaders visible >=300ms once shown.",
                "message_zh": f"最短展示 {min_visible_ms}ms 偏短，一旦显示建议至少保持 300ms。",
            }
        )
    if not has_aria_busy:
        score -= 20
        findings.append(
            {
                "severity": "error",
                "rule": "missing-aria-busy",
                "message_en": "Mark updating containers with aria-busy=\"true\" for assistive technologies.",
                "message_zh": "请为加载中的容器设置 aria-busy=\"true\"。",
            }
        )
    if not has_status_role:
        score -= 15
        findings.append(
            {
                "severity": "warning",
                "rule": "missing-status-role",
                "message_en": "Expose loading text inside a role=\"status\" live region.",
                "message_zh": "建议在 role=\"status\" 区域播报加载状态文案。",
            }
        )
    if not respects_reduced_motion:
        score -= 15
        findings.append(
            {
                "severity": "warning",
                "rule": "reduced-motion",
                "message_en": "Honor prefers-reduced-motion by disabling continuous shimmer/spin animations.",
                "message_zh": "请适配 prefers-reduced-motion，减弱或关闭持续旋转/流光动效。",
            }
        )
    if expected_ms > 8000 and not has_cancel:
        score -= 15
        findings.append(
            {
                "severity": "warning",
                "rule": "missing-cancel-long-task",
                "message_en": "Tasks exceeding 8 seconds should offer a cancel or run-in-background control.",
                "message_zh": "预计耗时超过 8 秒的任务应提供取消或转入后台按钮。",
            }
        )

    score = max(0, score)
    return {
        "score": score,
        "healthy": score >= 80 and not any(f["severity"] == "error" for f in findings),
        "finding_count": len(findings),
        "findings": findings,
    }


def _percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    if len(sorted_vals) == 1:
        return sorted_vals[0]
    rank = (pct / 100.0) * (len(sorted_vals) - 1)
    lo = math.floor(rank)
    hi = math.ceil(rank)
    if lo == hi:
        return sorted_vals[lo]
    frac = rank - lo
    return sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * frac


def compute_latency_percentiles(
    samples_ms: list[float],
    layout_known: bool = True,
) -> dict[str, Any]:
    """Compute latency percentiles, threshold buckets, and recommended UX pattern."""
    if not isinstance(samples_ms, list) or not samples_ms:
        raise ValueError("samples_ms must be a non-empty list")
    vals = sorted(float(v) for v in samples_ms)
    if vals[0] < 0:
        raise ValueError("Latency samples must be non-negative")

    buckets = {"instant_le_100": 0, "doherty_100_400": 0, "interactive_400_2500": 0, "slow_2500_10000": 0, "long_gt_10000": 0}
    for v in vals:
        if v <= 100:
            buckets["instant_le_100"] += 1
        elif v <= 400:
            buckets["doherty_100_400"] += 1
        elif v <= 2500:
            buckets["interactive_400_2500"] += 1
        elif v <= 10000:
            buckets["slow_2500_10000"] += 1
        else:
            buckets["long_gt_10000"] += 1

    p50 = round(_percentile(vals, 50), 1)
    p90 = round(_percentile(vals, 90), 1)
    p95 = round(_percentile(vals, 95), 1)
    p99 = round(_percentile(vals, 99), 1)
    rec = recommend_loading_pattern(p50_ms=p50, p95_ms=p95, layout_known=layout_known)
    return {
        "count": len(vals),
        "mean_ms": round(statistics.mean(vals), 1),
        "min_ms": round(vals[0], 1),
        "max_ms": round(vals[-1], 1),
        "p50_ms": p50,
        "p90_ms": p90,
        "p95_ms": p95,
        "p99_ms": p99,
        "buckets": buckets,
        "recommendation": rec,
    }


def generate_staged_progress_copy(task_name: str = "Task", expected_ms: float = 8000.0) -> dict[str, Any]:
    """Generate bilingual EN/ZH multi-stage status messages for long tasks."""
    name = task_name.strip() or "Task"
    total = max(1000.0, float(expected_ms))
    stages = [
        {
            "at_ms": 0,
            "label_en": f"Starting {name}...",
            "label_zh": f"正在启动「{name}」...",
        },
        {
            "at_ms": int(total * 0.30),
            "label_en": f"Processing {name} data...",
            "label_zh": f"正在处理「{name}」数据...",
        },
        {
            "at_ms": int(total * 0.70),
            "label_en": "Still working, almost ready...",
            "label_zh": "仍在处理中，即将完成...",
        },
        {
            "at_ms": int(total * 1.25),
            "label_en": "Taking longer than usual. You can keep waiting or cancel safely.",
            "label_zh": "耗时较平时略长，可继续等待或安全取消。",
        },
    ]
    return {
        "task_name": name,
        "expected_ms": round(total, 1),
        "stage_count": len(stages),
        "stages": stages,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for superai-loading-ux-advisor."""
    args = arguments or {}
    if name == "recommend_loading_pattern":
        if "p50_ms" not in args:
            raise ValueError("Missing required argument: p50_ms")
        return recommend_loading_pattern(
            float(args["p50_ms"]),
            p95_ms=float(args["p95_ms"]) if args.get("p95_ms") is not None else None,
            determinate=bool(args.get("determinate", False)),
            layout_known=bool(args.get("layout_known", True)),
            cancellable=bool(args.get("cancellable", False)),
        )
    if name == "audit_spinner_config":
        return audit_spinner_config(
            delay_show_ms=int(args.get("delay_show_ms", 150)),
            min_visible_ms=int(args.get("min_visible_ms", 300)),
            has_aria_busy=bool(args.get("has_aria_busy", True)),
            has_status_role=bool(args.get("has_status_role", True)),
            respects_reduced_motion=bool(args.get("respects_reduced_motion", True)),
            expected_ms=float(args.get("expected_ms", 1000)),
            has_cancel=bool(args.get("has_cancel", False)),
        )
    if name == "compute_latency_percentiles":
        if "samples_ms" not in args:
            raise ValueError("Missing required argument: samples_ms")
        return compute_latency_percentiles(args["samples_ms"], layout_known=bool(args.get("layout_known", True)))
    if name == "generate_staged_progress_copy":
        return generate_staged_progress_copy(
            task_name=str(args.get("task_name", "Task")),
            expected_ms=float(args.get("expected_ms", 8000)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Perceived-Latency & Progress UX Pattern Lab")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specification as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide either --list-tools or --tool <name>")
    args = json.loads(parsed.args)
    if not isinstance(args, dict):
        parser.error("--args must decode to a JSON object")
    result = handle_tool_call(parsed.tool, args)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
