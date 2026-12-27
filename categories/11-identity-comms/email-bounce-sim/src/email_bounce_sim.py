"""Pure-stdlib email suppression-list lifecycle simulator and reactivation gate."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-email-bounce-sim"

DEFAULT_POLICY: dict[str, Any] = {
    "soft_retry_limit": 3,
    "retry_backoff_days": [1, 2, 4],
    "soft_suppression_cooldown_days": 30,
    "hard_bounce_purge_days": 90,
    "complaint_cooldown_days": 180,
    "complaint_rate_threshold": 0.003,
    "hard_bounce_rate_threshold": 0.02,
    "reactivation_min_cooldown_days": 30,
}

VALID_EVENTS = {
    "delivered",
    "soft_bounce",
    "hard_bounce",
    "complaint",
    "unsubscribe",
    "manual_suppress",
    "reverify_pass",
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "simulate_bounce_lifecycle",
        "description": "Replay delivery, bounce, and complaint events through a deterministic suppression state machine.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "items": {"type": "object"}},
                "current_day": {"type": "integer"},
                "policy": {"type": "object"},
            },
            "required": ["events"],
        },
    },
    {
        "name": "evaluate_reactivation_gate",
        "description": "Evaluate whether suppressed addresses meet safety gates for reactivation.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "records": {"type": "array", "items": {"type": "object"}},
                "current_day": {"type": "integer"},
                "policy": {"type": "object"},
            },
            "required": ["records", "current_day"],
        },
    },
    {
        "name": "audit_complaint_spike",
        "description": "Detect complaint-rate and hard-bounce spikes grouped by domain or campaign.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "items": {"type": "object"}},
                "group_by": {"type": "string", "enum": ["domain", "campaign"]},
                "total_sent_by_group": {"type": "object"},
                "policy": {"type": "object"},
            },
            "required": ["events"],
        },
    },
    {
        "name": "classify_suppression_cohorts",
        "description": "Bucket suppression records by state, age range, reason, and domain.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "records": {"type": "array", "items": {"type": "object"}},
                "current_day": {"type": "integer"},
                "buckets": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["records", "current_day"],
        },
    },
    {
        "name": "render_suppression_report_markdown",
        "description": "Render a concise Markdown suppression lifecycle and risk alert report.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "items": {"type": "object"}},
                "current_day": {"type": "integer"},
                "total_sent_by_group": {"type": "object"},
                "policy": {"type": "object"},
                "title": {"type": "string"},
            },
            "required": ["events"],
        },
    },
]


def _merge_policy(policy: dict[str, Any] | None) -> dict[str, Any]:
    merged = dict(DEFAULT_POLICY)
    if policy is not None:
        if not isinstance(policy, dict):
            raise ValueError("policy must be an object")
        merged.update(policy)
    if int(merged["soft_retry_limit"]) < 1:
        raise ValueError("soft_retry_limit must be >= 1")
    if not merged["retry_backoff_days"]:
        raise ValueError("retry_backoff_days must be non-empty")
    return merged


def _extract_domain(address: str, fallback: str = "") -> str:
    if fallback:
        return fallback.strip().lower()
    if "@" in address:
        return address.rsplit("@", 1)[1].strip().lower()
    return "unknown"


def _normalize_events(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(events, list):
        raise ValueError("events must be a list")
    out: list[dict[str, Any]] = []
    for idx, ev in enumerate(events):
        if not isinstance(ev, dict):
            raise ValueError(f"events[{idx}] must be an object")
        addr = str(ev.get("address", "")).strip().lower()
        etype = str(ev.get("type", "")).strip().lower()
        if not addr:
            raise ValueError(f"events[{idx}] requires non-empty 'address'")
        if etype not in VALID_EVENTS:
            raise ValueError(f"events[{idx}] has invalid type '{etype}'")
        day = int(ev.get("day", 0))
        if day < 0:
            raise ValueError(f"events[{idx}] day cannot be negative")
        out.append({
            "idx": idx,
            "address": addr,
            "type": etype,
            "day": day,
            "domain": _extract_domain(addr, str(ev.get("domain", ""))),
            "campaign": str(ev.get("campaign", "default")).strip() or "default",
            "reason": str(ev.get("reason", etype)).strip(),
        })
    return sorted(out, key=lambda e: (e["day"], e["idx"]))


def simulate_bounce_lifecycle(
    events: list[dict[str, Any]],
    current_day: int | None = None,
    policy: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Replay events through the suppression lifecycle state machine."""
    pol = _merge_policy(policy)
    norm = _normalize_events(events)
    now_day = int(current_day) if current_day is not None else max((e["day"] for e in norm), default=0)
    backoff = [int(d) for d in pol["retry_backoff_days"]]
    retry_limit = int(pol["soft_retry_limit"])
    purge_days = int(pol["hard_bounce_purge_days"])

    records: dict[str, dict[str, Any]] = {}
    transitions: list[dict[str, Any]] = []

    def _get(ev: dict[str, Any]) -> dict[str, Any]:
        return records.setdefault(ev["address"], {
            "address": ev["address"],
            "domain": ev["domain"],
            "state": "active",
            "reason": "none",
            "soft_bounces": 0,
            "hard_bounces": 0,
            "complaints": 0,
            "last_event_day": ev["day"],
            "suppressed_day": None,
            "next_retry_day": None,
        })

    for ev in norm:
        rec = _get(ev)
        prev = rec["state"]
        rec["last_event_day"] = ev["day"]
        etype = ev["type"]

        if etype == "delivered":
            if prev in {"active", "retry_wait"}:
                rec["state"] = "active"
                rec["reason"] = "delivered"
                rec["soft_bounces"] = 0
                rec["next_retry_day"] = None
        elif etype == "soft_bounce":
            if prev in {"active", "retry_wait"}:
                rec["soft_bounces"] += 1
                rec["reason"] = ev["reason"]
                if rec["soft_bounces"] >= retry_limit:
                    rec["state"] = "soft_suppressed"
                    rec["suppressed_day"] = ev["day"]
                    rec["next_retry_day"] = None
                else:
                    delay = backoff[min(rec["soft_bounces"] - 1, len(backoff) - 1)]
                    rec["state"] = "retry_wait"
                    rec["next_retry_day"] = ev["day"] + delay
        elif etype == "hard_bounce":
            rec["hard_bounces"] += 1
            rec["state"] = "hard_suppressed"
            rec["reason"] = ev["reason"]
            rec["suppressed_day"] = ev["day"]
            rec["next_retry_day"] = None
        elif etype == "complaint":
            rec["complaints"] += 1
            rec["state"] = "complaint_blocked"
            rec["reason"] = ev["reason"]
            rec["suppressed_day"] = ev["day"]
            rec["next_retry_day"] = None
        elif etype in {"unsubscribe", "manual_suppress"}:
            rec["state"] = "complaint_blocked" if etype == "unsubscribe" else "soft_suppressed"
            rec["reason"] = ev["reason"]
            rec["suppressed_day"] = ev["day"]
            rec["next_retry_day"] = None
        elif etype == "reverify_pass" and prev == "soft_suppressed":
            rec["state"] = "active"
            rec["reason"] = "reverified"
            rec["soft_bounces"] = 0
            rec["suppressed_day"] = None

        if rec["state"] != prev:
            transitions.append({
                "day": ev["day"],
                "address": ev["address"],
                "event": etype,
                "from_state": prev,
                "to_state": rec["state"],
            })

    for rec in records.values():
        if rec["state"] == "hard_suppressed" and rec["suppressed_day"] is not None:
            if (now_day - rec["suppressed_day"]) >= purge_days:
                prev = rec["state"]
                rec["state"] = "purged"
                transitions.append({
                    "day": now_day,
                    "address": rec["address"],
                    "event": "retention_purge",
                    "from_state": prev,
                    "to_state": "purged",
                })

    state_counts: dict[str, int] = {}
    for rec in records.values():
        state_counts[rec["state"]] = state_counts.get(rec["state"], 0) + 1

    return {
        "current_day": now_day,
        "event_count": len(norm),
        "address_count": len(records),
        "state_counts": dict(sorted(state_counts.items())),
        "transitions": transitions,
        "records": [records[k] for k in sorted(records)],
    }


def evaluate_reactivation_gate(
    records: list[dict[str, Any]],
    current_day: int,
    policy: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Gate suppressed addresses for safe reactivation based on reason, cooldown, and evidence."""
    pol = _merge_policy(policy)
    min_cool = int(pol["reactivation_min_cooldown_days"])
    comp_cool = int(pol["complaint_cooldown_days"])

    decisions: list[dict[str, Any]] = []
    counts = {"eligible": 0, "hold": 0, "blocked": 0}
    for rec in records:
        addr = str(rec.get("address", "")).strip().lower()
        state = str(rec.get("state", "active")).strip().lower()
        sup_day = rec.get("suppressed_day")
        age = (int(current_day) - int(sup_day)) if sup_day is not None else 0
        double_opt_in = bool(rec.get("verified_double_opt_in", False))
        domain_blocked = bool(rec.get("domain_blocked", False))

        reasons: list[str] = []
        if domain_blocked:
            verdict = "blocked"
            reasons.append("domain_blocked")
        elif state in {"hard_suppressed", "purged"}:
            verdict = "blocked"
            reasons.append("permanent_hard_bounce")
        elif state == "complaint_blocked":
            if double_opt_in and age >= comp_cool:
                verdict = "eligible"
                reasons.append("complaint_cooldown_and_reopt_in_met")
            else:
                verdict = "blocked" if age < comp_cool else "hold"
                reasons.append("requires_complaint_cooldown_and_double_opt_in")
        elif state == "soft_suppressed":
            if age >= min_cool and double_opt_in:
                verdict = "eligible"
                reasons.append("soft_cooldown_and_verification_met")
            else:
                verdict = "hold"
                if age < min_cool:
                    reasons.append(f"cooldown_{age}/{min_cool}_days")
                if not double_opt_in:
                    reasons.append("missing_double_opt_in")
        else:
            verdict = "eligible"
            reasons.append("not_suppressed")

        counts[verdict] += 1
        decisions.append({"address": addr, "state": state, "age_days": age, "verdict": verdict, "reasons": reasons})

    return {"current_day": int(current_day), "counts": counts, "decisions": decisions}


def audit_complaint_spike(
    events: list[dict[str, Any]],
    group_by: str = "domain",
    total_sent_by_group: dict[str, int] | None = None,
    policy: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Audit rolling complaint and hard-bounce rates by domain or campaign."""
    if group_by not in {"domain", "campaign"}:
        raise ValueError("group_by must be 'domain' or 'campaign'")
    pol = _merge_policy(policy)
    norm = _normalize_events(events)
    comp_thr = float(pol["complaint_rate_threshold"])
    hard_thr = float(pol["hard_bounce_rate_threshold"])

    stats: dict[str, dict[str, int]] = {}
    for ev in norm:
        key = ev[group_by]
        st = stats.setdefault(key, {"events": 0, "complaints": 0, "hard_bounces": 0, "soft_bounces": 0, "delivered": 0})
        st["events"] += 1
        if ev["type"] == "complaint":
            st["complaints"] += 1
        elif ev["type"] == "hard_bounce":
            st["hard_bounces"] += 1
        elif ev["type"] == "soft_bounce":
            st["soft_bounces"] += 1
        elif ev["type"] == "delivered":
            st["delivered"] += 1

    sent_map = total_sent_by_group or {}
    groups: list[dict[str, Any]] = []
    alerts = 0
    for key in sorted(stats):
        st = stats[key]
        denom = max(1, int(sent_map.get(key, st["events"])))
        comp_rate = round(st["complaints"] / denom, 5)
        hard_rate = round(st["hard_bounces"] / denom, 5)
        if comp_rate >= comp_thr * 2 or hard_rate >= hard_thr * 2:
            status = "circuit_breaker"
            alerts += 1
        elif comp_rate >= comp_thr or hard_rate >= hard_thr:
            status = "warning"
            alerts += 1
        else:
            status = "ok"
        groups.append({
            "group": key,
            "volume": denom,
            "complaints": st["complaints"],
            "hard_bounces": st["hard_bounces"],
            "complaint_rate": comp_rate,
            "hard_bounce_rate": hard_rate,
            "status": status,
        })

    return {
        "group_by": group_by,
        "alert_count": alerts,
        "thresholds": {"complaint_rate": comp_thr, "hard_bounce_rate": hard_thr},
        "groups": groups,
    }


def classify_suppression_cohorts(
    records: list[dict[str, Any]],
    current_day: int,
    buckets: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Group suppression records by state, age bucket, reason, and domain."""
    default_buckets = [
        {"label": "0-7d", "min_days": 0, "max_days": 7},
        {"label": "8-30d", "min_days": 8, "max_days": 30},
        {"label": "31-90d", "min_days": 31, "max_days": 90},
        {"label": "91d+", "min_days": 91, "max_days": None},
    ]
    used_buckets = buckets if buckets else default_buckets
    by_state: dict[str, int] = {}
    by_age: dict[str, int] = {b["label"]: 0 for b in used_buckets}
    by_reason: dict[str, int] = {}
    by_domain: dict[str, int] = {}

    for rec in records:
        st = str(rec.get("state", "active"))
        rs = str(rec.get("reason", "unknown"))
        dom = _extract_domain(str(rec.get("address", "")), str(rec.get("domain", "")))
        by_state[st] = by_state.get(st, 0) + 1
        by_reason[rs] = by_reason.get(rs, 0) + 1
        by_domain[dom] = by_domain.get(dom, 0) + 1
        sup_day = rec.get("suppressed_day")
        age = max(0, int(current_day) - int(sup_day)) if sup_day is not None else 0
        for b in used_buckets:
            lo = int(b["min_days"])
            hi = b.get("max_days")
            if age >= lo and (hi is None or age <= int(hi)):
                by_age[b["label"]] += 1
                break

    return {
        "record_count": len(records),
        "by_state": dict(sorted(by_state.items())),
        "by_age_bucket": by_age,
        "by_reason": dict(sorted(by_reason.items())),
        "by_domain": dict(sorted(by_domain.items())),
    }


def render_suppression_report_markdown(
    events: list[dict[str, Any]],
    current_day: int | None = None,
    total_sent_by_group: dict[str, int] | None = None,
    policy: dict[str, Any] | None = None,
    title: str = "Email Suppression Report",
) -> dict[str, Any]:
    """Render a concise Markdown summary of lifecycle states and complaint spikes."""
    sim = simulate_bounce_lifecycle(events, current_day=current_day, policy=policy)
    spikes = audit_complaint_spike(events, total_sent_by_group=total_sent_by_group, policy=policy)
    lines = [
        f"# {title}",
        "",
        f"- Day: {sim['current_day']} | Addresses: {sim['address_count']} | Spike Alerts: {spikes['alert_count']}",
        "",
        "## State Counts",
        "| State | Count |",
        "| --- | ---: |",
    ]
    for st, cnt in sim["state_counts"].items():
        lines.append(f"| {st} | {cnt} |")
    lines.extend([
        "",
        "## Domain Risk",
        "| Domain | Volume | Complaint Rate | Hard-Bounce Rate | Status |",
        "| --- | ---: | ---: | ---: | --- |",
    ])
    for grp in spikes["groups"]:
        lines.append(
            f"| {grp['group']} | {grp['volume']} | {grp['complaint_rate']:.4%} | {grp['hard_bounce_rate']:.4%} | {grp['status']} |"
        )
    return {"format": "markdown", "content": "\n".join(lines), "address_count": sim["address_count"]}


_HANDLERS = {
    "simulate_bounce_lifecycle": simulate_bounce_lifecycle,
    "evaluate_reactivation_gate": evaluate_reactivation_gate,
    "audit_complaint_spike": audit_complaint_spike,
    "classify_suppression_cohorts": classify_suppression_cohorts,
    "render_suppression_report_markdown": render_suppression_report_markdown,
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
    parser = argparse.ArgumentParser(description="Email suppression-list lifecycle simulator")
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
