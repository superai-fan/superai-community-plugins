"""Mobile offline UX readiness auditor, copy-pack generator, and board renderer (pure stdlib)."""

from __future__ import annotations

import argparse
import html
import json
import sys
from typing import Any

PLUGIN_ID = "superai-mobile-offline-ux"

_VALID_CONFLICT_MODES = frozenset({"none", "last_write_wins", "keep_both", "prompt_user", "server_wins"})
_CAPABILITY_KEYS = (
    "has_offline_banner",
    "has_cached_read",
    "has_pending_queue",
    "shows_last_synced",
    "has_manual_retry",
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_offline_screen_specs",
        "description": "Audit mobile screen specs for offline banners, queues, retries, and conflict UX.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "screens": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["screens"],
        },
    },
    {
        "name": "score_offline_readiness",
        "description": "Compute L0-L4 offline readiness maturity tier and capability coverage.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "screens": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["screens"],
        },
    },
    {
        "name": "generate_ux_copy_pack",
        "description": "Generate canonical bilingual EN/ZH offline status and conflict microcopy.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "app_name": {"type": "string"},
                "pending_count_placeholder": {"type": "string"},
            },
        },
    },
    {
        "name": "render_offline_spec_html",
        "description": "Render a zero-CDN, zero-JS HTML offline readiness dashboard for mobile screens.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "screens": {"type": "array", "items": {"type": "object"}},
                "title": {"type": "string"},
            },
            "required": ["screens"],
        },
    },
]


def _normalize_screens(screens: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(screens, list):
        raise ValueError("screens must be a list")
    out: list[dict[str, Any]] = []
    for idx, sc in enumerate(screens):
        if not isinstance(sc, dict) or not sc.get("id"):
            raise ValueError(f"screens[{idx}] must include id")
        mode = str(sc.get("conflict_strategy") or "none").strip().lower()
        if mode not in _VALID_CONFLICT_MODES:
            raise ValueError(f"screens[{idx}].conflict_strategy invalid: {mode}")
        out.append({
            "id": str(sc["id"]).strip(),
            "name": str(sc.get("name") or sc["id"]).strip(),
            "tier": str(sc.get("tier") or "core").strip().lower(),
            "writable": bool(sc.get("writable", False)),
            "has_offline_banner": bool(sc.get("has_offline_banner", False)),
            "has_cached_read": bool(sc.get("has_cached_read", False)),
            "has_pending_queue": bool(sc.get("has_pending_queue", False)),
            "shows_last_synced": bool(sc.get("shows_last_synced", False)),
            "has_manual_retry": bool(sc.get("has_manual_retry", False)),
            "conflict_strategy": mode,
            "allows_destructive_offline": bool(sc.get("allows_destructive_offline", False)),
        })
    return out


def audit_offline_screen_specs(screens: list[dict[str, Any]]) -> dict[str, Any]:
    """Audit mobile screen specs for offline state visibility, safety, and recovery UX."""
    norm = _normalize_screens(screens)
    findings: list[dict[str, str]] = []

    for sc in norm:
        sid = sc["id"]
        if not sc["has_offline_banner"]:
            findings.append({"screen_id": sid, "code": "OUX-001", "severity": "high", "message": "Missing offline connectivity banner."})
        if not sc["has_cached_read"]:
            findings.append({
                "screen_id": sid,
                "code": "OUX-002",
                "severity": "high" if sc["tier"] == "core" else "warning",
                "message": "Screen lacks cached read-mode fallback.",
            })
        if sc["has_cached_read"] and not sc["shows_last_synced"]:
            findings.append({"screen_id": sid, "code": "OUX-003", "severity": "warning", "message": "Cached content should display last-synced timestamp."})
        if sc["writable"] and not sc["has_pending_queue"]:
            findings.append({"screen_id": sid, "code": "OUX-004", "severity": "high", "message": "Writable screen lacks pending-sync queue indicator."})
        if sc["writable"] and sc["conflict_strategy"] == "none":
            findings.append({"screen_id": sid, "code": "OUX-005", "severity": "warning", "message": "Writable screen defines no conflict_strategy."})
        if not sc["has_manual_retry"]:
            findings.append({"screen_id": sid, "code": "OUX-006", "severity": "warning", "message": "Missing manual retry affordance."})
        if sc["allows_destructive_offline"]:
            findings.append({
                "screen_id": sid,
                "code": "OUX-007",
                "severity": "critical",
                "message": "Destructive action enabled offline without connectivity guard.",
            })

    crit = sum(1 for f in findings if f["severity"] == "critical")
    high = sum(1 for f in findings if f["severity"] == "high")
    warn = sum(1 for f in findings if f["severity"] == "warning")
    status = "fail" if crit > 0 else ("warn" if high > 0 or warn > 0 else "pass")
    return {
        "plugin_id": PLUGIN_ID,
        "screen_count": len(norm),
        "status": status,
        "critical_count": crit,
        "high_count": high,
        "warning_count": warn,
        "findings": findings,
    }


def score_offline_readiness(screens: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute overall L0-L4 offline maturity tier and capability coverage percentages."""
    norm = _normalize_screens(screens)
    if not norm:
        return {
            "plugin_id": PLUGIN_ID,
            "readiness_score": 0,
            "maturity_tier": "L0",
            "capability_coverage_pct": {k: 0.0 for k in _CAPABILITY_KEYS},
        }

    total = len(norm)
    coverage = {k: round((sum(1 for sc in norm if sc[k]) / total) * 100.0, 1) for k in _CAPABILITY_KEYS}
    avg_cov = sum(coverage.values()) / len(_CAPABILITY_KEYS)
    audit = audit_offline_screen_specs(screens)
    penalty = audit["critical_count"] * 20 + audit["high_count"] * 6
    score = max(0, min(100, int(round(avg_cov - penalty))))

    if score >= 90 and audit["critical_count"] == 0:
        tier = "L4"
    elif score >= 75:
        tier = "L3"
    elif score >= 50:
        tier = "L2"
    elif score >= 25:
        tier = "L1"
    else:
        tier = "L0"

    return {
        "plugin_id": PLUGIN_ID,
        "screen_count": total,
        "readiness_score": score,
        "maturity_tier": tier,
        "capability_coverage_pct": coverage,
        "status": audit["status"],
    }


def generate_ux_copy_pack(app_name: str = "App", pending_count_placeholder: str = "{count}") -> dict[str, Any]:
    """Return canonical bilingual EN/ZH offline and sync conflict microcopy."""
    name = str(app_name or "App").strip()
    ph = str(pending_count_placeholder or "{count}").strip()
    states = {
        "offline_banner": {
            "en": f"You're offline. {name} is showing saved data.",
            "zh": f"当前处于离线状态，{name} 正在展示本地缓存内容。",
        },
        "pending_queue": {
            "en": f"{ph} change(s) queued — will sync automatically when online.",
            "zh": f"已有 {ph} 项变更待同步，恢复联网后将自动上传。",
        },
        "retrying": {
            "en": "Reconnecting… Tap Retry to try again now.",
            "zh": "正在重新连接… 点击“重试”可立即刷新。",
        },
        "conflict_prompt": {
            "en": "This item changed on another device. Keep yours, use latest, or save both.",
            "zh": "此条目已在其他设备修改，请选择保留本地、采用最新或保留两份副本。",
        },
        "destructive_blocked": {
            "en": "This action requires an active connection to prevent data loss.",
            "zh": "为避免数据丢失，该操作需要在联网状态下执行。",
        },
        "restored": {
            "en": "Back online. All queued changes are synced.",
            "zh": "已恢复联网，所有待同步变更已上传完成。",
        },
    }
    return {"plugin_id": PLUGIN_ID, "app_name": name, "states": states}


def render_offline_spec_html(screens: list[dict[str, Any]], title: str = "Mobile Offline UX Readiness Board") -> dict[str, Any]:
    """Render a zero-CDN, zero-JS HTML offline readiness dashboard."""
    norm = _normalize_screens(screens)
    scored = score_offline_readiness(screens)

    rows = []
    for sc in norm:
        badges = []
        for label, key in (
            ("Banner", "has_offline_banner"),
            ("Cache", "has_cached_read"),
            ("Queue", "has_pending_queue"),
            ("Synced", "shows_last_synced"),
            ("Retry", "has_manual_retry"),
        ):
            cls = "ok" if sc[key] else "miss"
            badges.append(f'<span class="badge {cls}">{label}</span>')
        if sc["allows_destructive_offline"]:
            badges.append('<span class="badge crit">Destructive!</span>')
        rows.append(
            '<article class="card">'
            f'<h2>{html.escape(sc["name"])} <small>({html.escape(sc["tier"])})</small></h2>'
            f'<div class="badges">{"".join(badges)}</div>'
            f'<p class="meta">Conflict: <code>{html.escape(sc["conflict_strategy"])}</code></p>'
            "</article>"
        )

    doc = (
        '<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>{html.escape(title)}</title>"
        "<style>"
        "body{font-family:system-ui,sans-serif;margin:24px;background:#f8fafc;color:#0f172a}"
        "header{margin-bottom:20px}.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(280px,1fr));gap:14px}"
        ".card{background:#fff;border:1px solid #cbd5e1;border-radius:10px;padding:14px}"
        "h2{margin:0 0 10px;font-size:15px}small{color:#64748b;font-weight:400}"
        ".badges{display:flex;flex-wrap:wrap;gap:6px}.badge{padding:2px 8px;border-radius:999px;font-size:12px;font-weight:600}"
        ".ok{background:#dcfce7;color:#166534}.miss{background:#f1f5f9;color:#64748b}.crit{background:#fee2e2;color:#991b1b}"
        ".meta{margin:10px 0 0;font-size:12px;color:#475569}"
        "</style></head><body><header>"
        f"<h1>{html.escape(title)}</h1>"
        f"<p>Maturity: <strong>{scored['maturity_tier']}</strong> | Score: <strong>{scored['readiness_score']}/100</strong></p>"
        "</header><section class=\"grid\">" + "".join(rows) + "</section></body></html>"
    )
    return {
        "plugin_id": PLUGIN_ID,
        "maturity_tier": scored["maturity_tier"],
        "readiness_score": scored["readiness_score"],
        "html": doc,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations for mobile-offline-ux."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "audit_offline_screen_specs":
        return audit_offline_screen_specs(**args)
    if name == "score_offline_readiness":
        return score_offline_readiness(**args)
    if name == "generate_ux_copy_pack":
        return generate_ux_copy_pack(**args)
    if name == "render_offline_spec_html":
        return render_offline_spec_html(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool/--args execution."""
    parser = argparse.ArgumentParser(description="Mobile offline UX readiness auditor.")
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
