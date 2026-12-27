"""Alert Correlation & Fatigue Reducer (superai-alert-noise-reducer).

Pure Python 3.12 standard-library engine for deduplicating repeat alerts,
suppressing flapping rules, applying maintenance-window silences, correlating
alert storms by time window and service topology, and ranking noisy rules.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import sys
from typing import Any

PLUGIN_ID = "superai-alert-noise-reducer"
SEVERITY_WEIGHTS: dict[str, int] = {
    "critical": 4,
    "sev1": 4,
    "high": 3,
    "sev2": 3,
    "warning": 2,
    "medium": 2,
    "sev3": 2,
    "info": 1,
    "low": 1,
    "sev4": 1,
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "suppress_flapping_and_duplicates",
        "description": "Deduplicate repeat alerts within a time window and detect/suppress flapping state-transition rules.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "alerts": {"type": "array", "items": {"type": "object"}},
                "dedup_window_minutes": {"type": "number", "minimum": 0.5, "default": 10.0},
                "flap_threshold_transitions": {"type": "integer", "minimum": 2, "default": 3},
                "flap_window_minutes": {"type": "number", "minimum": 1.0, "default": 30.0},
            },
            "required": ["alerts"],
        },
    },
    {
        "name": "apply_maintenance_silences",
        "description": "Evaluate alerts against active maintenance windows and label matchers to silence planned noise.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "alerts": {"type": "array", "items": {"type": "object"}},
                "windows": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["alerts", "windows"],
        },
    },
    {
        "name": "correlate_alert_storms",
        "description": "Group alerts into correlation clusters by time window, region, and service dependency graph, ranking probable root causes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "alerts": {"type": "array", "items": {"type": "object"}},
                "correlation_window_minutes": {"type": "number", "minimum": 0.5, "default": 10.0},
                "dependencies": {"type": "object", "default": {}},
            },
            "required": ["alerts"],
        },
    },
    {
        "name": "rank_noisy_rules",
        "description": "Rank alerting rules by fatigue score (volume, duplicates, flapping, low actionability) with tuning advice.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "alerts": {"type": "array", "items": {"type": "object"}},
                "dedup_window_minutes": {"type": "number", "minimum": 0.5, "default": 10.0},
                "top_n": {"type": "integer", "minimum": 1, "maximum": 50, "default": 10},
            },
            "required": ["alerts"],
        },
    },
]


def _parse_iso_utc(raw: str, field_name: str = "timestamp") -> datetime:
    text = str(raw or "").strip()
    if not text:
        raise ValueError(f"{field_name} must be a non-empty ISO-8601 string")
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(text)
    except ValueError as exc:
        raise ValueError(f"Invalid ISO-8601 {field_name}: {raw!r}") from exc
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _format_utc(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _normalize_alerts(alerts: list[dict[str, Any]]) -> list[tuple[datetime, dict[str, Any]]]:
    if not isinstance(alerts, list):
        raise ValueError("alerts must be a list")
    normalized: list[tuple[datetime, dict[str, Any]]] = []
    for idx, raw in enumerate(alerts):
        if not isinstance(raw, dict):
            raise ValueError(f"alerts[{idx}] must be an object")
        rule = str(raw.get("rule", "")).strip()
        service = str(raw.get("service", "")).strip()
        if not rule or not service:
            raise ValueError(f"alerts[{idx}] must define non-empty rule and service")
        dt = _parse_iso_utc(raw.get("timestamp", ""), f"alerts[{idx}].timestamp")
        severity = str(raw.get("severity", "warning")).strip().lower()
        sev_weight = SEVERITY_WEIGHTS.get(severity, 2)
        status = str(raw.get("status", "firing")).strip().lower()
        if status not in {"firing", "resolved"}:
            status = "firing"
        resource = str(raw.get("resource", "default")).strip() or "default"
        region = str(raw.get("region", "global")).strip() or "global"
        labels = raw.get("labels") if isinstance(raw.get("labels"), dict) else {}
        clean_labels = {str(k).strip(): str(v).strip() for k, v in labels.items()}
        alert_id = str(raw.get("id", "")).strip() or hashlib.sha256(
            f"{rule}|{service}|{resource}|{_format_utc(dt)}|{status}|{idx}".encode("utf-8")
        ).hexdigest()[:8]
        normalized.append(
            (
                dt,
                {
                    "id": alert_id,
                    "rule": rule,
                    "service": service,
                    "resource": resource,
                    "region": region,
                    "severity": severity,
                    "severity_weight": sev_weight,
                    "status": status,
                    "timestamp": _format_utc(dt),
                    "summary": str(raw.get("summary", f"{rule} on {service}")).strip(),
                    "labels": clean_labels,
                    "actionable": bool(raw.get("actionable", True)),
                },
            )
        )
    normalized.sort(key=lambda pair: (pair[0], -pair[1]["severity_weight"], pair[1]["rule"]))
    return normalized


def _fingerprint(alert: dict[str, Any]) -> tuple[str, str, str]:
    return (alert["rule"].lower(), alert["service"].lower(), alert["resource"].lower())


def suppress_flapping_and_duplicates(
    alerts: list[dict[str, Any]],
    dedup_window_minutes: float = 10.0,
    flap_threshold_transitions: int = 3,
    flap_window_minutes: float = 30.0,
) -> dict[str, Any]:
    """Deduplicate repeat alerts and suppress flapping state-transition rules."""
    dedup_win = float(dedup_window_minutes)
    flap_thresh = int(flap_threshold_transitions)
    flap_win = float(flap_window_minutes)
    if dedup_win <= 0 or flap_win <= 0:
        raise ValueError("window minutes must be positive")
    if flap_thresh < 2:
        raise ValueError("flap_threshold_transitions must be >= 2")

    ordered = _normalize_alerts(alerts)
    last_emitted: dict[tuple[str, str, str, str], datetime] = {}
    history: dict[tuple[str, str, str], list[tuple[datetime, str]]] = {}

    emitted: list[dict[str, Any]] = []
    duplicates_suppressed = 0
    flapping_suppressed = 0
    flapping_keys: set[tuple[str, str, str]] = set()

    for dt, alert in ordered:
        fp = _fingerprint(alert)
        hist = history.setdefault(fp, [])
        hist.append((dt, alert["status"]))
        cutoff = flap_win * 60.0
        recent = [(t, s) for t, s in hist if (dt - t).total_seconds() <= cutoff]
        history[fp] = recent

        transitions = 0
        for idx in range(1, len(recent)):
            if recent[idx][1] != recent[idx - 1][1]:
                transitions += 1

        if transitions >= flap_thresh:
            flapping_keys.add(fp)
            flapping_suppressed += 1
            continue

        dedup_key = (fp[0], fp[1], fp[2], alert["status"])
        prev_dt = last_emitted.get(dedup_key)
        if prev_dt is not None and (dt - prev_dt).total_seconds() <= dedup_win * 60.0:
            duplicates_suppressed += 1
            continue

        last_emitted[dedup_key] = dt
        emitted.append(alert)

    total = len(ordered)
    suppressed = duplicates_suppressed + flapping_suppressed
    reduction_pct = round((suppressed / total * 100.0) if total else 0.0, 2)
    return {
        "input_alert_count": total,
        "emitted_alert_count": len(emitted),
        "duplicates_suppressed": duplicates_suppressed,
        "flapping_suppressed": flapping_suppressed,
        "noise_reduction_pct": reduction_pct,
        "flapping_fingerprints": [
            {"rule": r, "service": s, "resource": res} for r, s, res in sorted(flapping_keys)
        ],
        "emitted_alerts": emitted,
    }


def _matches_window(dt: datetime, alert: dict[str, Any], window: dict[str, Any]) -> bool:
    start_dt = _parse_iso_utc(window.get("start_at", ""), "window.start_at")
    end_dt = _parse_iso_utc(window.get("end_at", ""), "window.end_at")
    if end_dt < start_dt:
        raise ValueError("maintenance window end_at cannot precede start_at")
    if not (start_dt <= dt <= end_dt):
        return False

    services = window.get("services")
    if services and alert["service"] not in services:
        return False
    regions = window.get("regions")
    if regions and alert["region"] not in regions:
        return False
    rules = window.get("rules")
    if rules and alert["rule"] not in rules:
        return False
    matchers = window.get("match_labels")
    if isinstance(matchers, dict):
        for k, v in matchers.items():
            if alert["labels"].get(str(k)) != str(v):
                return False
    return True


def apply_maintenance_silences(
    alerts: list[dict[str, Any]],
    windows: list[dict[str, Any]],
) -> dict[str, Any]:
    """Silence alerts falling inside matching maintenance windows."""
    if not isinstance(windows, list):
        raise ValueError("windows must be a list")
    ordered = _normalize_alerts(alerts)

    silenced: list[dict[str, Any]] = []
    forwarded: list[dict[str, Any]] = []
    by_window: dict[str, int] = {}

    for dt, alert in ordered:
        matched_id: str | None = None
        for idx, win in enumerate(windows):
            if not isinstance(win, dict):
                raise ValueError(f"windows[{idx}] must be an object")
            if _matches_window(dt, alert, win):
                matched_id = str(win.get("id", f"MW-{idx + 1:02d}")).strip()
                break
        if matched_id is not None:
            silenced.append({**alert, "silenced_by": matched_id})
            by_window[matched_id] = by_window.get(matched_id, 0) + 1
        else:
            forwarded.append(alert)

    total = len(ordered)
    return {
        "input_alert_count": total,
        "silenced_count": len(silenced),
        "forwarded_count": len(forwarded),
        "silence_ratio_pct": round((len(silenced) / total * 100.0) if total else 0.0, 2),
        "silenced_by_window": by_window,
        "silenced_alerts": silenced,
        "forwarded_alerts": forwarded,
    }


def _services_related(svc_a: str, svc_b: str, deps: dict[str, list[str]]) -> bool:
    if svc_a == svc_b:
        return True
    if svc_b in deps.get(svc_a, ()):
        return True
    if svc_a in deps.get(svc_b, ()):
        return True
    return False


def _pick_root_cause(items: list[tuple[datetime, dict[str, Any]]], deps: dict[str, list[str]]) -> dict[str, Any]:
    services_in_group = {a["service"] for _, a in items}
    best_alert = items[0][1]
    best_score = -1.0
    earliest_ts = items[0][0]

    for dt, alert in items:
        svc = alert["service"]
        fanout = sum(1 for other in services_in_group if other != svc and svc in deps.get(other, ()))
        earliness_bonus = max(0.0, 10.0 - (dt - earliest_ts).total_seconds() / 60.0)
        score = fanout * 6.0 + alert["severity_weight"] * 2.5 + earliness_bonus
        if score > best_score:
            best_score = score
            best_alert = alert

    return {
        "alert_id": best_alert["id"],
        "rule": best_alert["rule"],
        "service": best_alert["service"],
        "timestamp": best_alert["timestamp"],
        "severity": best_alert["severity"],
        "confidence_score": round(min(100.0, best_score * 4.0), 1),
    }


def correlate_alert_storms(
    alerts: list[dict[str, Any]],
    correlation_window_minutes: float = 10.0,
    dependencies: dict[str, list[str]] | None = None,
) -> dict[str, Any]:
    """Group alerts into correlation clusters by time window and service topology."""
    win_min = float(correlation_window_minutes)
    if win_min <= 0:
        raise ValueError("correlation_window_minutes must be positive")

    deps: dict[str, list[str]] = {}
    if isinstance(dependencies, dict):
        for svc, targets in dependencies.items():
            deps[str(svc)] = [str(t) for t in (targets or [])]

    ordered = _normalize_alerts(alerts)
    clusters: list[list[tuple[datetime, dict[str, Any]]]] = []

    for dt, alert in ordered:
        placed = False
        for cluster in clusters:
            anchor_dt = cluster[-1][0]
            if (dt - anchor_dt).total_seconds() > win_min * 60.0:
                continue
            same_region = any(a["region"] == alert["region"] for _, a in cluster)
            related_svc = any(_services_related(alert["service"], a["service"], deps) for _, a in cluster)
            if same_region and related_svc:
                cluster.append((dt, alert))
                placed = True
                break
        if not placed:
            clusters.append([(dt, alert)])

    output: list[dict[str, Any]] = []
    for idx, items in enumerate(clusters, start=1):
        root = _pick_root_cause(items, deps)
        max_sev = max(items, key=lambda pair: pair[1]["severity_weight"])[1]["severity"]
        services = sorted({a["service"] for _, a in items})
        regions = sorted({a["region"] for _, a in items})
        output.append(
            {
                "cluster_id": f"COR-{idx:02d}",
                "alert_count": len(items),
                "max_severity": max_sev,
                "start_time": items[0][1]["timestamp"],
                "end_time": items[-1][1]["timestamp"],
                "regions": regions,
                "affected_services": services,
                "probable_root_cause": root,
                "alert_ids": [a["id"] for _, a in items],
            }
        )

    total = len(ordered)
    compression_pct = round(((total - len(output)) / total * 100.0) if total else 0.0, 2)
    return {
        "input_alert_count": total,
        "incident_cluster_count": len(output),
        "compression_ratio_pct": compression_pct,
        "clusters": output,
    }


def rank_noisy_rules(
    alerts: list[dict[str, Any]],
    dedup_window_minutes: float = 10.0,
    top_n: int = 10,
) -> dict[str, Any]:
    """Rank alerting rules by fatigue score with concrete hygiene recommendations."""
    limit = int(top_n)
    if limit < 1 or limit > 50:
        raise ValueError("top_n must be between 1 and 50")

    ordered = _normalize_alerts(alerts)
    deduped = suppress_flapping_and_duplicates(alerts, dedup_window_minutes=dedup_window_minutes)
    emitted_ids = {a["id"] for a in deduped["emitted_alerts"]}

    stats: dict[str, dict[str, Any]] = {}
    for _dt, alert in ordered:
        rule = alert["rule"]
        bucket = stats.setdefault(
            rule,
            {
                "rule": rule,
                "total": 0,
                "duplicates_or_flaps": 0,
                "non_actionable": 0,
                "services": set(),
                "last_status": alert["status"],
                "transitions": 0,
            },
        )
        bucket["total"] += 1
        bucket["services"].add(alert["service"])
        if alert["id"] not in emitted_ids:
            bucket["duplicates_or_flaps"] += 1
        if not alert["actionable"]:
            bucket["non_actionable"] += 1
        if alert["status"] != bucket["last_status"]:
            bucket["transitions"] += 1
            bucket["last_status"] = alert["status"]

    ranked: list[dict[str, Any]] = []
    for bucket in stats.values():
        total = bucket["total"]
        dup_ratio = bucket["duplicates_or_flaps"] / total
        non_act_ratio = bucket["non_actionable"] / total
        fatigue_score = round(
            min(100.0, total * 4.0 + dup_ratio * 35.0 + non_act_ratio * 30.0 + bucket["transitions"] * 6.0),
            1,
        )
        advice: list[str] = []
        if non_act_ratio >= 0.5:
            advice.append("demote from pager to async ticket queue")
        if bucket["transitions"] >= 2:
            advice.append("add longer evaluation 'for' hold window to eliminate flapping")
        if dup_ratio >= 0.4:
            advice.append("increase group_repeat / dedup window")
        if not advice:
            advice.append("rule signal quality looks healthy")
        ranked.append(
            {
                "rule": bucket["rule"],
                "total_alerts": total,
                "duplicate_or_flap_count": bucket["duplicates_or_flaps"],
                "non_actionable_count": bucket["non_actionable"],
                "state_transitions": bucket["transitions"],
                "services": sorted(bucket["services"]),
                "fatigue_score": fatigue_score,
                "recommendations": advice,
            }
        )

    ranked.sort(key=lambda row: (-row["fatigue_score"], -row["total_alerts"], row["rule"]))
    return {
        "evaluated_rules": len(ranked),
        "total_alerts": len(ordered),
        "leaderboard": ranked[:limit],
    }


TOOL_HANDLERS = {
    "suppress_flapping_and_duplicates": suppress_flapping_and_duplicates,
    "apply_maintenance_silences": apply_maintenance_silences,
    "correlate_alert_storms": correlate_alert_storms,
    "rank_noisy_rules": rank_noisy_rules,
}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    if name not in TOOL_HANDLERS:
        raise ValueError(f"Unknown tool: {name!r}. Available: {sorted(TOOL_HANDLERS)}")
    payload = arguments if arguments is not None else {}
    if not isinstance(payload, dict):
        raise ValueError("arguments must be a JSON object")
    result = TOOL_HANDLERS[name](**payload)
    return {"plugin_id": PLUGIN_ID, "tool": name, "ok": True, "result": result}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Alert Correlation & Fatigue Reducer CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specification JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments")
    args = parser.parse_args(argv)

    if args.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not args.tool:
        parser.error("Either --list-tools or --tool must be provided")
    try:
        parsed_args = json.loads(args.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON in --args: {exc}"}), file=sys.stderr)
        return 2
    try:
        response = handle_tool_call(args.tool, parsed_args)
    except (ValueError, TypeError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}), file=sys.stderr)
        return 1
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
