"""Toast, Snackbar & Banner A11y Spec Lab (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import html
import json
import sys
from typing import Any

PLUGIN_ID = "superai-aria-toast-spec"

BASE_MIN_MS = 5000
MS_PER_WORD = 280
ACTION_BONUS_MS = 3000
VALID_SEVERITIES = {"info", "success", "warning", "error", "critical"}
ASSERTIVE_SEVERITIES = {"error", "critical"}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_notification_spec",
        "description": (
            "Audit toast, snackbar, and banner notification specs for WCAG 2.2.1 timing "
            "(>=5s auto-dismiss), pause-on-hover/focus, live-region roles, and keyboard dismiss."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "specs": {
                    "type": "array",
                    "description": "List of notification spec objects.",
                    "items": {"type": "object"},
                },
            },
            "required": ["specs"],
        },
    },
    {
        "name": "recommend_dismiss_timing",
        "description": (
            "Calculate an accessible auto-dismiss duration (ms) based on copy length, "
            "action buttons, and notification severity."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "message": {"type": "string", "description": "Notification message text."},
                "has_action": {"type": "boolean", "description": "Whether message includes an interactive button/link."},
                "severity": {
                    "type": "string",
                    "enum": ["info", "success", "warning", "error", "critical"],
                    "description": "Notification severity level.",
                },
            },
            "required": ["message"],
        },
    },
    {
        "name": "audit_toast_stack_policy",
        "description": (
            "Audit multi-toast stacking policy for max visible limit, deduplication, "
            "focus stealing, assertive rate limits, and viewport placement."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "policy": {"type": "object", "description": "Stacking configuration object."},
            },
            "required": ["policy"],
        },
    },
    {
        "name": "render_accessible_toast_html",
        "description": (
            "Render a zero-CDN accessible HTML notification snippet with role, aria-live, "
            "aria-atomic, and optional keyboard-accessible close button."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "message": {"type": "string", "description": "Notification text."},
                "severity": {
                    "type": "string",
                    "enum": ["info", "success", "warning", "error", "critical"],
                    "description": "Notification severity (default info).",
                },
                "dismissible": {"type": "boolean", "description": "Include close button."},
                "action_label": {"type": "string", "description": "Optional action button label."},
                "toast_id": {"type": "string", "description": "Optional DOM id."},
            },
            "required": ["message"],
        },
    },
]


def _estimate_word_units(message: str) -> int:
    text = str(message or "").strip()
    if not text:
        return 0
    latin_words = [w for w in text.split() if any(ord(ch) < 128 and ch.isalnum() for ch in w)]
    cjk_chars = sum(1 for ch in text if "\u4e00" <= ch <= "\u9fff")
    return len(latin_words) + max(0, (cjk_chars + 1) // 2)


def recommend_dismiss_timing(
    message: str,
    has_action: bool = False,
    severity: str = "info",
) -> dict[str, Any]:
    """Recommend accessible duration in milliseconds for a notification."""
    if not isinstance(message, str):
        raise ValueError("message must be a string.")
    sev = str(severity or "info").strip().lower()
    if sev not in VALID_SEVERITIES:
        raise ValueError(f"severity must be one of {sorted(VALID_SEVERITIES)}.")

    words = _estimate_word_units(message)
    if sev in ASSERTIVE_SEVERITIES:
        return {
            "plugin_id": PLUGIN_ID,
            "severity": sev,
            "word_units": words,
            "persistent": True,
            "recommended_ms": None,
            "recommended_role": "alert",
            "recommended_aria_live": "assertive",
            "rationale": "Error/critical alerts must persist until dismissed so users do not miss remediation info.",
        }

    reading_ms = words * MS_PER_WORD
    action_ms = ACTION_BONUS_MS if has_action else 0
    total_ms = max(BASE_MIN_MS, reading_ms + action_ms + 1500)
    if sev == "warning":
        total_ms = max(total_ms, 7000)
    return {
        "plugin_id": PLUGIN_ID,
        "severity": sev,
        "word_units": words,
        "persistent": False,
        "recommended_ms": int(total_ms),
        "recommended_role": "status",
        "recommended_aria_live": "polite",
        "rationale": (
            f"Minimum {BASE_MIN_MS}ms floor plus reading time ({reading_ms}ms) "
            f"and action buffer ({action_ms}ms)."
        ),
    }


def _issue(spec_id: str, rule: str, severity: str, message: str, fix: str) -> dict[str, Any]:
    return {"spec_id": spec_id, "rule": rule, "severity": severity, "message": message, "fix": fix}


def audit_notification_spec(specs: list[dict[str, Any]]) -> dict[str, Any]:
    """Audit notification specs against timing, focus, live-region, and dismiss rules."""
    if not isinstance(specs, list):
        raise ValueError("specs must be a list.")

    issues: list[dict[str, Any]] = []
    for idx, spec in enumerate(specs):
        if not isinstance(spec, dict):
            raise ValueError(f"specs[{idx}] must be an object.")
        sid = str(spec.get("id") or f"notif-{idx + 1}")
        kind = str(spec.get("kind") or "toast").strip().lower()
        sev = str(spec.get("severity") or "info").strip().lower()
        msg = str(spec.get("message") or "")
        duration = spec.get("duration_ms")
        auto_dismiss = duration is not None and duration != 0 and not bool(spec.get("persistent", False))
        has_action = bool(spec.get("has_action", False)) or bool(spec.get("action_label"))
        role = str(spec.get("role") or "").strip().lower()
        aria_live = str(spec.get("aria_live") or "").strip().lower()

        if auto_dismiss:
            dur_ms = int(duration)
            rec = recommend_dismiss_timing(msg, has_action=has_action, severity=sev if sev in VALID_SEVERITIES else "info")
            if sev in ASSERTIVE_SEVERITIES:
                issues.append(_issue(
                    sid, "error-auto-dismiss", "error",
                    f"{sev} notification auto-dismisses after {dur_ms}ms.",
                    "Make error/critical notifications persistent until explicitly dismissed.",
                ))
            elif dur_ms < BASE_MIN_MS:
                issues.append(_issue(
                    sid, "duration-too-short", "error",
                    f"Auto-dismiss duration {dur_ms}ms is below WCAG minimum {BASE_MIN_MS}ms.",
                    f"Increase duration_ms to at least {rec['recommended_ms'] or BASE_MIN_MS}ms.",
                ))
            elif has_action and dur_ms < 8000:
                issues.append(_issue(
                    sid, "action-toast-short-duration", "warning",
                    f"Actionable {kind} stays only {dur_ms}ms; users may miss the button.",
                    "Keep actionable notifications visible >= 8000ms or make them persistent.",
                ))
            if not bool(spec.get("pause_on_hover", False)):
                issues.append(_issue(
                    sid, "missing-pause-on-hover", "error",
                    "Auto-dismiss notification does not pause timer on pointer hover.",
                    "Set pause_on_hover=true to satisfy WCAG 2.2.1 Timing Adjustable.",
                ))
            if not bool(spec.get("pause_on_focus", False)):
                issues.append(_issue(
                    sid, "missing-pause-on-focus", "error",
                    "Auto-dismiss notification does not pause timer on keyboard focus.",
                    "Set pause_on_focus=true so keyboard users can read and act.",
                ))

        if sev in ASSERTIVE_SEVERITIES:
            if aria_live == "polite" or role == "status":
                issues.append(_issue(
                    sid, "urgent-alert-too-quiet", "warning",
                    f"{sev} notification uses polite/status live region instead of alert/assertive.",
                    "Use role='alert' and aria-live='assertive' for urgent failures.",
                ))
        else:
            if aria_live == "assertive" or role == "alert":
                issues.append(_issue(
                    sid, "non-urgent-assertive-abuse", "warning",
                    f"{sev} notification uses assertive/alert and interrupts screen readers.",
                    "Use role='status' and aria-live='polite' for info/success notices.",
                ))

        if not role and not aria_live:
            issues.append(_issue(
                sid, "missing-live-region", "error",
                "Notification defines neither ARIA role (status/alert) nor aria-live.",
                "Add role='status' (polite) or role='alert' (assertive).",
            ))

        if bool(spec.get("steals_focus", False)):
            issues.append(_issue(
                sid, "toast-steals-focus", "error",
                f"{kind} steals keyboard focus on mount, disrupting user workflow.",
                "Announce via live region without moving focus; reserve focus move for modal dialogs.",
            ))

        if not bool(spec.get("dismissible", False)) and not auto_dismiss:
            issues.append(_issue(
                sid, "undismissible-persistent", "error",
                "Persistent notification has no manual dismiss button.",
                "Provide a labeled close button (e.g. aria-label='Dismiss notification').",
            ))

        if bool(spec.get("dismissible", False)) and not bool(spec.get("escape_to_close", False)):
            issues.append(_issue(
                sid, "missing-escape-dismiss", "warning",
                "Dismissible notification lacks Escape key dismissal path.",
                "Bind Escape key handler when focus is inside the notification region.",
            ))

        if has_action and auto_dismiss and not bool(spec.get("persistent_fallback", False)):
            issues.append(_issue(
                sid, "action-not-recoverable", "warning",
                "Actionable toast disappears without a notification center/history fallback.",
                "Keep action accessible in a log/panel or disable auto-dismiss.",
            ))

    errors = sum(1 for i in issues if i["severity"] == "error")
    warnings = sum(1 for i in issues if i["severity"] == "warning")
    score = round(max(0.0, 100.0 - errors * 18 - warnings * 6), 1)
    return {
        "plugin_id": PLUGIN_ID,
        "summary": {
            "total_specs": len(specs),
            "errors": errors,
            "warnings": warnings,
            "score": score,
            "passed": errors == 0,
        },
        "issues": issues,
    }


def audit_toast_stack_policy(policy: dict[str, Any]) -> dict[str, Any]:
    """Audit global toast stacking rules for overload and focus hygiene."""
    if not isinstance(policy, dict):
        raise ValueError("policy must be an object.")
    issues: list[dict[str, Any]] = []
    max_visible = int(policy.get("max_visible", 3))
    if max_visible > 4:
        issues.append(_issue(
            "stack", "stack-too-tall", "warning",
            f"max_visible={max_visible} may obscure page content and overwhelm screen readers.",
            "Cap concurrent visible toasts at 3 and queue remaining items.",
        ))
    if max_visible < 1:
        issues.append(_issue(
            "stack", "stack-zero-visible", "error",
            "max_visible must be at least 1.",
            "Set max_visible between 1 and 3.",
        ))
    if not bool(policy.get("deduplicate", False)):
        issues.append(_issue(
            "stack", "stack-missing-dedup", "warning",
            "Toast stack does not deduplicate repeated identical notifications.",
            "Enable deduplication by semantic key to prevent announcement storms.",
        ))
    if not bool(policy.get("respect_reduced_motion", False)):
        issues.append(_issue(
            "stack", "stack-missing-reduced-motion", "warning",
            "Stack policy omits prefers-reduced-motion handling for slide/fade transitions.",
            "Disable slide transforms when prefers-reduced-motion: reduce is active.",
        ))
    if not bool(policy.get("focus_region_hotkey", False)):
        issues.append(_issue(
            "stack", "stack-no-hotkey", "warning",
            "No keyboard shortcut documented to jump focus to active notifications.",
            "Provide a non-conflicting landmark/hotkey (e.g. Alt+N) for toast region access.",
        ))
    errors = sum(1 for i in issues if i["severity"] == "error")
    warnings = sum(1 for i in issues if i["severity"] == "warning")
    return {
        "plugin_id": PLUGIN_ID,
        "summary": {
            "max_visible": max_visible,
            "errors": errors,
            "warnings": warnings,
            "passed": errors == 0,
        },
        "issues": issues,
    }


def render_accessible_toast_html(
    message: str,
    severity: str = "info",
    dismissible: bool = True,
    action_label: str | None = None,
    toast_id: str = "toast-notice",
) -> dict[str, Any]:
    """Render clean zero-CDN ARIA toast markup."""
    sev = str(severity or "info").strip().lower()
    if sev not in VALID_SEVERITIES:
        raise ValueError(f"severity must be one of {sorted(VALID_SEVERITIES)}.")
    is_urgent = sev in ASSERTIVE_SEVERITIES
    role = "alert" if is_urgent else "status"
    live = "assertive" if is_urgent else "polite"
    safe_id = "".join(ch if ch.isalnum() or ch in "-_" else "-" for ch in str(toast_id).strip()) or "toast"
    palette = {
        "info": ("#eff6ff", "#1e3a8a", "#3b82f6"),
        "success": ("#f0fdf4", "#14532d", "#22c55e"),
        "warning": ("#fffbeb", "#78350f", "#f59e0b"),
        "error": ("#fef2f2", "#7f1d1d", "#ef4444"),
        "critical": ("#fef2f2", "#7f1d1d", "#dc2626"),
    }
    bg, fg, border = palette[sev]
    parts = [
        f'<div id="{safe_id}" role="{role}" aria-live="{live}" aria-atomic="true" '
        f'style="display:flex;align-items:center;gap:12px;padding:12px 16px;border-radius:8px;'
        f'background:{bg};color:{fg};border-left:4px solid {border};font-family:system-ui,sans-serif;">',
        f'  <span style="flex:1;">{html.escape(str(message))}</span>',
    ]
    if action_label:
        parts.append(
            f'  <button type="button" style="font-weight:600;color:{fg};background:transparent;'
            f'border:1px solid {border};border-radius:6px;padding:4px 10px;">{html.escape(str(action_label))}</button>'
        )
    if dismissible:
        parts.append(
            f'  <button type="button" aria-label="Dismiss notification" style="color:{fg};'
            f'background:transparent;border:0;font-size:18px;line-height:1;">&times;</button>'
        )
    parts.append("</div>")
    return {
        "plugin_id": PLUGIN_ID,
        "role": role,
        "aria_live": live,
        "html": "\n".join(parts),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "audit_notification_spec":
        return audit_notification_spec(args.get("specs", []))
    if name == "recommend_dismiss_timing":
        return recommend_dismiss_timing(
            message=args.get("message", ""),
            has_action=bool(args.get("has_action", False)),
            severity=str(args.get("severity", "info")),
        )
    if name == "audit_toast_stack_policy":
        return audit_toast_stack_policy(args.get("policy", {}))
    if name == "render_accessible_toast_html":
        return render_accessible_toast_html(
            message=args.get("message", ""),
            severity=str(args.get("severity", "info")),
            dismissible=bool(args.get("dismissible", True)),
            action_label=args.get("action_label"),
            toast_id=str(args.get("toast_id", "toast-notice")),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool/--args."""
    parser = argparse.ArgumentParser(description="Toast, Snackbar & Banner A11y Spec Lab CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP TOOL_SPEC as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for the tool")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if parsed.tool:
        payload = json.loads(parsed.args)
        print(json.dumps(handle_tool_call(parsed.tool, payload), ensure_ascii=False, indent=2))
        return 0

    parser.print_help(sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
