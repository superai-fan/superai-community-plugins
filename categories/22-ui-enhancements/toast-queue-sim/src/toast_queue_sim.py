"""Pure-stdlib notification toast queue simulator, ARIA live-region auditor, and SVG timeline renderer."""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-toast-queue-sim"

_SEVERITY_RANK = {
    "error": 4,
    "warning": 3,
    "success": 2,
    "info": 1,
}

_SEVERITY_COLORS = {
    "error": "#dc2626",
    "warning": "#d97706",
    "success": "#059669",
    "info": "#2563eb",
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "simulate_toast_queue",
        "description": "Simulate concurrent toast stacking, deduplication, hover-pause, and collision metrics.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "items": {"type": "object"}},
                "max_visible": {"type": "integer", "minimum": 1, "maximum": 10, "default": 3},
                "dedupe_window_ms": {"type": "integer", "minimum": 0, "default": 2000},
                "default_duration_ms": {"type": "integer", "minimum": 500, "default": 4000},
                "priority_order": {"type": "boolean", "default": True},
                "hover_windows": {"type": "array", "items": {"type": "array"}, "default": []},
            },
            "required": ["events"],
        },
    },
    {
        "name": "audit_live_region_policy",
        "description": "Audit toast notification policy for ARIA live-region politeness and focus safety.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "max_visible": {"type": "integer", "default": 3},
                "default_duration_ms": {"type": "integer", "default": 4000},
                "error_live_mode": {"type": "string", "default": "assertive"},
                "info_live_mode": {"type": "string", "default": "polite"},
                "pause_on_hover": {"type": "boolean", "default": True},
                "pause_on_focus": {"type": "boolean", "default": True},
                "steals_focus": {"type": "boolean", "default": False},
                "sticky_errors": {"type": "boolean", "default": True},
                "has_dismiss_button": {"type": "boolean", "default": True},
            },
        },
    },
    {
        "name": "recommend_toast_duration",
        "description": "Recommend reading-speed-safe auto-dismiss duration for EN/CJK toast messages.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "message": {"type": "string"},
                "severity": {"type": "string", "enum": ["info", "success", "warning", "error"], "default": "info"},
                "has_action": {"type": "boolean", "default": False},
            },
            "required": ["message"],
        },
    },
    {
        "name": "render_timeline_svg",
        "description": "Render a self-contained zero-CDN SVG timeline for simulated toast intervals.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "items": {"type": "object"}},
                "max_visible": {"type": "integer", "default": 3},
                "dedupe_window_ms": {"type": "integer", "default": 2000},
                "default_duration_ms": {"type": "integer", "default": 4000},
            },
            "required": ["events"],
        },
    },
]


def _default_aria_live(severity: str) -> str:
    return "assertive" if severity == "error" else "polite"


def _compute_dismiss_time(start_ms: int, duration_ms: int, hover_windows: list[tuple[int, int]]) -> tuple[int, int]:
    """Advance toast lifetime skipping any hover-pause intervals."""
    remaining = duration_ms
    cursor = start_ms
    paused_total = 0
    for h_start, h_end in sorted(hover_windows):
        if h_end <= cursor:
            continue
        if h_start > cursor:
            active = min(remaining, h_start - cursor)
            remaining -= active
            cursor += active
            if remaining <= 0:
                break
        if cursor >= h_start and cursor < h_end:
            paused_total += h_end - cursor
            cursor = h_end
    if remaining > 0:
        cursor += remaining
    return cursor, paused_total


def simulate_toast_queue(
    events: list[dict[str, Any]],
    max_visible: int = 3,
    dedupe_window_ms: int = 2000,
    default_duration_ms: int = 4000,
    priority_order: bool = True,
    hover_windows: list[list[int]] | None = None,
) -> dict[str, Any]:
    """Simulate concurrent toast stacking, deduplication, and timer progression."""
    if not isinstance(events, list):
        raise ValueError("events must be a list")
    if max_visible < 1:
        raise ValueError("max_visible must be >= 1")

    parsed_hover: list[tuple[int, int]] = []
    for win in hover_windows or []:
        if isinstance(win, (list, tuple)) and len(win) == 2 and int(win[1]) > int(win[0]):
            parsed_hover.append((int(win[0]), int(win[1])))

    normalized: list[dict[str, Any]] = []
    for idx, ev in enumerate(events):
        if not isinstance(ev, dict):
            raise ValueError(f"Event at index {idx} must be an object")
        sev = str(ev.get("severity", "info")).lower()
        if sev not in _SEVERITY_RANK:
            sev = "info"
        msg = str(ev.get("message", "")).strip()
        tid = str(ev.get("id") or f"toast-{idx + 1}")
        created = int(ev.get("created_ms", 0))
        duration = int(ev.get("duration_ms", default_duration_ms))
        if duration <= 0:
            raise ValueError(f"Toast '{tid}' duration_ms must be positive")
        dedupe_key = str(ev.get("dedupe_key") or f"{sev}:{msg.lower()}")
        normalized.append(
            {
                "id": tid,
                "message": msg,
                "severity": sev,
                "aria_live": str(ev.get("aria_live") or _default_aria_live(sev)),
                "created_ms": created,
                "duration_ms": duration,
                "dedupe_key": dedupe_key,
                "sticky": bool(ev.get("sticky", False)),
                "order": idx,
            }
        )

    normalized.sort(key=lambda item: (item["created_ms"], item["order"]))

    active: list[dict[str, Any]] = []
    waiting: list[dict[str, Any]] = []
    completed: list[dict[str, Any]] = []
    deduped_events: list[dict[str, Any]] = []
    peak_visible = 0
    peak_queue_depth = 0
    assertive_overlaps = 0
    last_seen_by_key: dict[str, dict[str, Any]] = {}

    def retire_expired(now_ms: int) -> None:
        nonlocal active
        still_active: list[dict[str, Any]] = []
        for item in active:
            if not item["sticky"] and item["dismiss_ms"] <= now_ms:
                completed.append(item)
            else:
                still_active.append(item)
        active = still_active

    def promote(now_ms: int) -> None:
        nonlocal peak_visible, assertive_overlaps
        if priority_order:
            waiting.sort(key=lambda item: (-_SEVERITY_RANK[item["severity"]], item["created_ms"], item["order"]))
        while waiting and len(active) < max_visible:
            nxt = waiting.pop(0)
            nxt["shown_ms"] = now_ms
            nxt["wait_ms"] = now_ms - nxt["created_ms"]
            if nxt["sticky"]:
                nxt["dismiss_ms"] = now_ms + nxt["duration_ms"]
                nxt["paused_ms"] = 0
            else:
                dismiss_ms, paused_ms = _compute_dismiss_time(now_ms, nxt["duration_ms"], parsed_hover)
                nxt["dismiss_ms"] = dismiss_ms
                nxt["paused_ms"] = paused_ms
            active.append(nxt)
            peak_visible = max(peak_visible, len(active))
            assertive_now = sum(1 for a in active if a["aria_live"] == "assertive")
            if assertive_now >= 2:
                assertive_overlaps += 1

    for ev in normalized:
        now = ev["created_ms"]
        # Drain any dismissals occurring before this arrival
        while active:
            non_sticky = [a for a in active if not a["sticky"] and a["dismiss_ms"] <= now]
            if not non_sticky:
                break
            earliest = min(a["dismiss_ms"] for a in non_sticky)
            retire_expired(earliest)
            promote(earliest)

        # Deduplication check
        prev = last_seen_by_key.get(ev["dedupe_key"])
        if prev is not None and dedupe_window_ms > 0 and (now - prev["last_seen_ms"]) <= dedupe_window_ms:
            prev["repeat_count"] += 1
            prev["last_seen_ms"] = now
            if prev in active and not prev["sticky"]:
                dismiss_ms, paused_ms = _compute_dismiss_time(now, prev["duration_ms"], parsed_hover)
                prev["dismiss_ms"] = dismiss_ms
                prev["paused_ms"] += paused_ms
            deduped_events.append(
                {
                    "dropped_id": ev["id"],
                    "merged_into": prev["id"],
                    "dedupe_key": ev["dedupe_key"],
                    "at_ms": now,
                }
            )
            continue

        record = dict(ev)
        record["repeat_count"] = 1
        record["last_seen_ms"] = now
        last_seen_by_key[ev["dedupe_key"]] = record
        waiting.append(record)
        promote(now)
        peak_queue_depth = max(peak_queue_depth, len(waiting))

    # Drain remaining queued items
    while active or waiting:
        non_sticky = [a for a in active if not a["sticky"]]
        if not non_sticky:
            completed.extend(active)
            active = []
            break
        earliest = min(a["dismiss_ms"] for a in non_sticky)
        retire_expired(earliest)
        promote(earliest)

    completed.sort(key=lambda item: (item["created_ms"], item["order"]))
    avg_wait = (
        round(sum(item["wait_ms"] for item in completed) / len(completed), 2)
        if completed
        else 0.0
    )
    max_wait = max((item["wait_ms"] for item in completed), default=0)

    timeline = [
        {
            "id": item["id"],
            "message": item["message"],
            "severity": item["severity"],
            "aria_live": item["aria_live"],
            "created_ms": item["created_ms"],
            "shown_ms": item["shown_ms"],
            "dismiss_ms": item["dismiss_ms"],
            "wait_ms": item["wait_ms"],
            "paused_ms": item["paused_ms"],
            "repeat_count": item["repeat_count"],
            "sticky": item["sticky"],
        }
        for item in completed
    ]
    return {
        "total_events": len(normalized),
        "rendered_toasts": len(completed),
        "deduped_count": len(deduped_events),
        "deduped_events": deduped_events,
        "metrics": {
            "max_visible_limit": max_visible,
            "peak_visible": peak_visible,
            "peak_queue_depth": peak_queue_depth,
            "avg_wait_ms": avg_wait,
            "max_wait_ms": max_wait,
            "assertive_overlaps": assertive_overlaps,
            "had_overflow": peak_queue_depth > 0,
        },
        "timeline": timeline,
    }


def audit_live_region_policy(
    max_visible: int = 3,
    default_duration_ms: int = 4000,
    error_live_mode: str = "assertive",
    info_live_mode: str = "polite",
    pause_on_hover: bool = True,
    pause_on_focus: bool = True,
    steals_focus: bool = False,
    sticky_errors: bool = True,
    has_dismiss_button: bool = True,
) -> dict[str, Any]:
    """Evaluate a toast notification policy against WCAG and focus-safety best practices."""
    findings: list[dict[str, str]] = []
    score = 100

    if steals_focus:
        score -= 30
        findings.append(
            {
                "severity": "error",
                "rule": "no-focus-steal",
                "message_en": "Toasts must never automatically steal keyboard focus from the user's task.",
                "message_zh": "消息气泡严禁自动抢占键盘焦点，避免打断当前操作。",
            }
        )
    if info_live_mode != "polite":
        score -= 15
        findings.append(
            {
                "severity": "warning",
                "rule": "polite-info-live-region",
                "message_en": "Informational toasts should use aria-live=\"polite\" to avoid interrupting screen readers.",
                "message_zh": "普通提示应使用 aria-live=\"polite\"，避免粗暴打断读屏播报。",
            }
        )
    if error_live_mode not in {"assertive", "polite"}:
        score -= 10
        findings.append(
            {
                "severity": "error",
                "rule": "invalid-live-mode",
                "message_en": f"Invalid aria-live mode '{error_live_mode}'. Use 'polite' or 'assertive'.",
                "message_zh": f"无效的 aria-live 模式 '{error_live_mode}'，请使用 'polite' 或 'assertive'。",
            }
        )
    if default_duration_ms < 3000:
        score -= 15
        findings.append(
            {
                "severity": "warning",
                "rule": "duration-too-short",
                "message_en": "Default auto-dismiss duration under 3000ms is too short for comfortable reading.",
                "message_zh": "默认自动关闭时长低于 3000ms，不利于用户完整阅读提示内容。",
            }
        )
    if not pause_on_hover or not pause_on_focus:
        score -= 15
        findings.append(
            {
                "severity": "warning",
                "rule": "pause-on-interaction",
                "message_en": "Pause auto-dismiss timers on both pointer hover and keyboard focus (WCAG 2.2.1).",
                "message_zh": "应在鼠标悬停与键盘聚焦时暂停自动关闭倒计时（符合 WCAG 2.2.1）。",
            }
        )
    if not sticky_errors:
        score -= 10
        findings.append(
            {
                "severity": "warning",
                "rule": "sticky-errors",
                "message_en": "Error notifications should persist until explicitly dismissed by the user.",
                "message_zh": "错误类通知建议常驻显示，直到用户主动关闭。",
            }
        )
    if not has_dismiss_button:
        score -= 15
        findings.append(
            {
                "severity": "error",
                "rule": "manual-dismiss",
                "message_en": "Provide an accessible manual dismiss button on every toast.",
                "message_zh": "每条消息气泡均应提供可访问的手动关闭按钮。",
            }
        )
    if max_visible > 5:
        score -= 10
        findings.append(
            {
                "severity": "info",
                "rule": "stack-limit",
                "message_en": "Showing more than 5 simultaneous toasts clutters the viewport and obscures controls.",
                "message_zh": "同时展示超过 5 条消息气泡容易遮挡界面并造成视觉拥挤。",
            }
        )

    score = max(0, score)
    return {
        "score": score,
        "compliant": score >= 85 and not any(f["severity"] == "error" for f in findings),
        "finding_count": len(findings),
        "findings": findings,
    }


def recommend_toast_duration(
    message: str,
    severity: str = "info",
    has_action: bool = False,
) -> dict[str, Any]:
    """Recommend reading-speed-aware auto-dismiss duration for EN/CJK messages."""
    if not isinstance(message, str) or not message.strip():
        raise ValueError("message must be a non-empty string")
    sev = severity.lower()
    if sev not in _SEVERITY_RANK:
        raise ValueError(f"Unsupported severity: {severity}")

    cjk_chars = len(re.findall(r"[\u4e00-\u9fff]", message))
    latin_words = len(re.findall(r"[A-Za-z0-9]+", message))
    # ~3 words/sec for English, ~5 chars/sec for CJK reading comfort
    read_ms = int((latin_words / 3.0 + cjk_chars / 5.0) * 1000)
    floor_ms = {"info": 3500, "success": 3000, "warning": 5000, "error": 7000}[sev]
    action_bonus_ms = 2000 if has_action else 0
    recommended_ms = max(floor_ms, min(15000, 1500 + read_ms + action_bonus_ms))
    return {
        "severity": sev,
        "aria_live": _default_aria_live(sev),
        "latin_words": latin_words,
        "cjk_chars": cjk_chars,
        "has_action": has_action,
        "recommended_ms": recommended_ms,
        "sticky_recommended": sev == "error",
    }


def render_timeline_svg(
    events: list[dict[str, Any]],
    max_visible: int = 3,
    dedupe_window_ms: int = 2000,
    default_duration_ms: int = 4000,
) -> dict[str, Any]:
    """Render a self-contained zero-CDN SVG Gantt timeline of toast visibility."""
    sim = simulate_toast_queue(
        events,
        max_visible=max_visible,
        dedupe_window_ms=dedupe_window_ms,
        default_duration_ms=default_duration_ms,
    )
    rows = sim["timeline"]
    if not rows:
        svg = '<svg role="img" aria-label="Empty toast timeline" viewBox="0 0 600 80" width="100%"><text x="16" y="44" font-family="monospace" font-size="13" fill="#475569">No toast events</text></svg>'
        return {"rendered_toasts": 0, "svg": svg, "metrics": sim["metrics"]}

    max_end = max(r["dismiss_ms"] for r in rows) or 1000
    label_w = 130
    chart_w = 460
    row_h = 26
    gap = 8
    total_h = 36 + len(rows) * (row_h + gap) + 16
    scale = chart_w / max_end

    elems: list[str] = [
        f'<text x="{label_w}" y="18" font-family="monospace" font-size="11" fill="#64748b">0ms</text>',
        f'<text x="{label_w + chart_w - 40}" y="18" font-family="monospace" font-size="11" fill="#64748b">{max_end}ms</text>',
        f'<line x1="{label_w}" y1="24" x2="{label_w + chart_w}" y2="24" stroke="#cbd5e1" stroke-width="1"/>',
    ]
    for idx, row in enumerate(rows):
        y = 34 + idx * (row_h + gap)
        color = _SEVERITY_COLORS.get(row["severity"], "#2563eb")
        tid = html.escape(row["id"])
        wait_x = label_w + row["created_ms"] * scale
        shown_x = label_w + row["shown_ms"] * scale
        end_x = label_w + row["dismiss_ms"] * scale
        elems.append(
            f'<text x="6" y="{y + 17}" font-family="monospace" font-size="12" fill="#0f172a">{tid}</text>'
        )
        if row["wait_ms"] > 0:
            elems.append(
                f'<rect x="{wait_x:.1f}" y="{y + 6}" width="{max(2.0, shown_x - wait_x):.1f}" '
                f'height="{row_h - 12}" rx="3" fill="#cbd5e1"/>'
            )
        bar_w = max(4.0, end_x - shown_x)
        elems.append(
            f'<rect x="{shown_x:.1f}" y="{y}" width="{bar_w:.1f}" height="{row_h}" rx="5" fill="{color}"/>'
        )
        badge = f"x{row['repeat_count']}" if row["repeat_count"] > 1 else row["severity"]
        elems.append(
            f'<text x="{shown_x + 6:.1f}" y="{y + 17}" font-family="monospace" font-size="11" fill="#fff">'
            f"{html.escape(badge)}</text>"
        )

    svg = (
        f'<svg role="img" aria-label="Toast queue timeline" viewBox="0 0 {label_w + chart_w + 20} {total_h}" '
        f'width="100%" style="max-width:680px;display:block">'
        + "".join(elems)
        + "</svg>"
    )
    return {
        "rendered_toasts": len(rows),
        "max_end_ms": max_end,
        "metrics": sim["metrics"],
        "svg": svg,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for superai-toast-queue-sim."""
    args = arguments or {}
    if name == "simulate_toast_queue":
        if "events" not in args:
            raise ValueError("Missing required argument: events")
        return simulate_toast_queue(
            args["events"],
            max_visible=int(args.get("max_visible", 3)),
            dedupe_window_ms=int(args.get("dedupe_window_ms", 2000)),
            default_duration_ms=int(args.get("default_duration_ms", 4000)),
            priority_order=bool(args.get("priority_order", True)),
            hover_windows=args.get("hover_windows"),
        )
    if name == "audit_live_region_policy":
        return audit_live_region_policy(
            max_visible=int(args.get("max_visible", 3)),
            default_duration_ms=int(args.get("default_duration_ms", 4000)),
            error_live_mode=str(args.get("error_live_mode", "assertive")),
            info_live_mode=str(args.get("info_live_mode", "polite")),
            pause_on_hover=bool(args.get("pause_on_hover", True)),
            pause_on_focus=bool(args.get("pause_on_focus", True)),
            steals_focus=bool(args.get("steals_focus", False)),
            sticky_errors=bool(args.get("sticky_errors", True)),
            has_dismiss_button=bool(args.get("has_dismiss_button", True)),
        )
    if name == "recommend_toast_duration":
        if "message" not in args:
            raise ValueError("Missing required argument: message")
        return recommend_toast_duration(
            str(args["message"]),
            severity=str(args.get("severity", "info")),
            has_action=bool(args.get("has_action", False)),
        )
    if name == "render_timeline_svg":
        if "events" not in args:
            raise ValueError("Missing required argument: events")
        return render_timeline_svg(
            args["events"],
            max_visible=int(args.get("max_visible", 3)),
            dedupe_window_ms=int(args.get("dedupe_window_ms", 2000)),
            default_duration_ms=int(args.get("default_duration_ms", 4000)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Notification Toast Queue & Focus-Safe Simulator")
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
