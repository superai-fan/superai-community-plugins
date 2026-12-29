"""Pure-stdlib Saga choreography vs orchestration event-flow analyzer."""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from typing import Any

PLUGIN_ID = "superai-saga-choreo-lint"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "analyze_event_graph",
        "description": "Detect orphan events, unproduced subscriptions, and cyclic trigger loops.",
        "input_schema": {
            "type": "object",
            "required": ["services"],
            "properties": {
                "services": {"type": "array"},
                "terminal_events": {"type": "array"},
            },
        },
    },
    {
        "name": "check_compensation_gaps",
        "description": "Identify state-mutating services lacking defined compensation handlers.",
        "input_schema": {
            "type": "object",
            "required": ["services"],
            "properties": {
                "services": {"type": "array"},
            },
        },
    },
    {
        "name": "detect_subscriber_races",
        "description": "Detect events with multiple mutating subscribers competing on shared state.",
        "input_schema": {
            "type": "object",
            "required": ["services"],
            "properties": {
                "services": {"type": "array"},
            },
        },
    },
    {
        "name": "recommend_saga_style",
        "description": "Recommend choreography vs centralized orchestration from flow complexity.",
        "input_schema": {
            "type": "object",
            "required": ["services"],
            "properties": {
                "services": {"type": "array"},
            },
        },
    },
    {
        "name": "audit_saga_architecture",
        "description": "Run combined event-graph, compensation, and race checks with grade.",
        "input_schema": {
            "type": "object",
            "required": ["services"],
            "properties": {
                "services": {"type": "array"},
                "terminal_events": {"type": "array"},
            },
        },
    },
]


def _normalize_services(raw_list: Any) -> list[dict[str, Any]]:
    if not isinstance(raw_list, list) or not raw_list:
        raise ValueError("services must be a non-empty list")
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for idx, raw in enumerate(raw_list):
        if not isinstance(raw, dict) or not raw.get("name"):
            raise ValueError(f"services[{idx}] requires a non-empty name")
        name = str(raw["name"])
        if name in seen:
            raise ValueError(f"duplicate service name: {name}")
        seen.add(name)
        out.append(
            {
                "name": name,
                "emits": [str(e) for e in (raw.get("emits") or [])],
                "listens": [str(e) for e in (raw.get("listens") or [])],
                "mutates_state": bool(raw.get("mutates_state", False)),
                "shared_resource": str(raw["shared_resource"]) if raw.get("shared_resource") else None,
                "compensates_on": raw.get("compensates_on"),
                "idempotent": bool(raw.get("idempotent", True)),
            }
        )
    return out


def analyze_event_graph(args: dict[str, Any]) -> dict[str, Any]:
    """Find orphan emitted events, unproduced subscriptions, and cyclic service triggers."""
    services = _normalize_services(args.get("services"))
    terminals = {str(t) for t in (args.get("terminal_events") or [])}

    producers: dict[str, list[str]] = defaultdict(list)
    consumers: dict[str, list[str]] = defaultdict(list)
    for svc in services:
        for ev in svc["emits"]:
            producers[ev].append(svc["name"])
        for ev in svc["listens"]:
            consumers[ev].append(svc["name"])

    emitted = set(producers.keys())
    listened = set(consumers.keys())
    orphan_events = sorted((emitted - listened) - terminals)
    unproduced_events = sorted(listened - emitted)

    # Build service->service adjacency via shared events and find cycles via DFS.
    adj: dict[str, set[str]] = {svc["name"]: set() for svc in services}
    for ev in emitted & listened:
        for src in producers[ev]:
            for dst in consumers[ev]:
                adj[src].add(dst)

    cycles: list[list[str]] = []
    color: dict[str, int] = {svc["name"]: 0 for svc in services}
    stack: list[str] = []

    def _dfs(node: str) -> None:
        color[node] = 1
        stack.append(node)
        for nxt in sorted(adj[node]):
            if color[nxt] == 0:
                _dfs(nxt)
            elif color[nxt] == 1:
                pos = stack.index(nxt)
                cyc = stack[pos:] + [nxt]
                if cyc not in cycles:
                    cycles.append(cyc)
        stack.pop()
        color[node] = 2

    for svc in services:
        if color[svc["name"]] == 0:
            _dfs(svc["name"])

    return {
        "service_count": len(services),
        "event_count": len(emitted | listened),
        "orphan_events": orphan_events,
        "unproduced_events": unproduced_events,
        "cycle_count": len(cycles),
        "cycles": cycles,
        "clean_graph": not (orphan_events or unproduced_events or cycles),
    }


def check_compensation_gaps(args: dict[str, Any]) -> dict[str, Any]:
    """Identify mutating services missing compensation definitions."""
    services = _normalize_services(args.get("services"))
    gaps: list[str] = []
    covered: list[str] = []
    for svc in services:
        if svc["mutates_state"]:
            if svc["compensates_on"]:
                covered.append(svc["name"])
            else:
                gaps.append(svc["name"])
    return {
        "mutating_count": len(gaps) + len(covered),
        "covered_services": sorted(covered),
        "missing_compensation_services": sorted(gaps),
        "compensation_coverage": round(len(covered) / (len(gaps) + len(covered)), 4) if (gaps or covered) else 1.0,
    }


def detect_subscriber_races(args: dict[str, Any]) -> dict[str, Any]:
    """Detect events with multiple mutating subscribers touching overlapping resources."""
    services = _normalize_services(args.get("services"))
    by_event: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for svc in services:
        for ev in svc["listens"]:
            by_event[ev].append(svc)

    races: list[dict[str, Any]] = []
    for ev, subs in sorted(by_event.items()):
        mutators = [s for s in subs if s["mutates_state"]]
        if len(mutators) < 2:
            continue
        res_groups: dict[str, list[str]] = defaultdict(list)
        for s in mutators:
            res_key = s["shared_resource"] or "_default"
            res_groups[res_key].append(s["name"])
        for res_key, names in sorted(res_groups.items()):
            if len(names) >= 2:
                races.append({"event": ev, "resource": res_key, "subscribers": sorted(names)})

    return {"race_count": len(races), "races": races}


def recommend_saga_style(args: dict[str, Any]) -> dict[str, Any]:
    """Recommend choreography or centralized orchestration based on coupling."""
    services = _normalize_services(args.get("services"))
    graph = analyze_event_graph({"services": args.get("services")})
    comp = check_compensation_gaps({"services": args.get("services")})
    svc_count = len(services)
    edge_count = sum(len(s["emits"]) + len(s["listens"]) for s in services)
    complexity = svc_count * 2 + edge_count + graph["cycle_count"] * 5 + len(comp["missing_compensation_services"]) * 3

    style = "orchestration" if (svc_count >= 5 or graph["cycle_count"] > 0 or complexity >= 22) else "choreography"
    return {
        "recommended_style": style,
        "complexity_score": complexity,
        "service_count": svc_count,
        "rationale": (
            "central coordinator simplifies branching, cycles, and compensation ordering"
            if style == "orchestration"
            else "small acyclic flow stays loosely coupled with event choreography"
        ),
    }


def audit_saga_architecture(args: dict[str, Any]) -> dict[str, Any]:
    """Run complete choreography readiness audit and compute pass/warn/fail score."""
    graph = analyze_event_graph(args)
    comp = check_compensation_gaps(args)
    races = detect_subscriber_races(args)
    style = recommend_saga_style(args)

    findings: list[dict[str, str]] = []
    score = 100
    if graph["cycle_count"] > 0:
        findings.append({"severity": "high", "issue": "cyclic_triggers", "detail": f"cycles detected: {graph['cycles']}"})
        score -= 30
    if comp["missing_compensation_services"]:
        findings.append({"severity": "high", "issue": "missing_compensation", "detail": f"services: {comp['missing_compensation_services']}"})
        score -= 25
    if races["race_count"] > 0:
        findings.append({"severity": "medium", "issue": "subscriber_races", "detail": f"{races['race_count']} competing mutating subscriber pairs"})
        score -= 16
    if graph["orphan_events"]:
        findings.append({"severity": "low", "issue": "orphan_events", "detail": f"unconsumed events: {graph['orphan_events']}"})
        score -= 8
    if graph["unproduced_events"]:
        findings.append({"severity": "medium", "issue": "unproduced_events", "detail": f"unproduced subscriptions: {graph['unproduced_events']}"})
        score -= 14

    score = max(0, score)
    grade = "pass" if score >= 80 else ("warn" if score >= 60 else "fail")
    return {
        "score": score,
        "grade": grade,
        "recommended_style": style["recommended_style"],
        "finding_count": len(findings),
        "findings": findings,
    }


_DISPATCH = {
    "analyze_event_graph": analyze_event_graph,
    "check_compensation_gaps": check_compensation_gaps,
    "detect_subscriber_races": detect_subscriber_races,
    "recommend_saga_style": recommend_saga_style,
    "audit_saga_architecture": audit_saga_architecture,
}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a plugin tool call with uniform response envelope."""
    handler = _DISPATCH.get(tool_name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    try:
        result = handler(arguments or {})
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(description=PLUGIN_ID)
    parser.add_argument("--list-tools", action="store_true")
    parser.add_argument("--tool", type=str)
    parser.add_argument("--args", type=str, default="{}")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, indent=2))
        return 0
    if not parsed.tool:
        parser.print_help(sys.stderr)
        return 2
    try:
        payload = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    response = handle_tool(parsed.tool, payload)
    print(json.dumps(response, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
