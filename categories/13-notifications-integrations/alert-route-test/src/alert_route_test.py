"""Alertmanager-Style Routing Tree Unit Tester (superai-alert-route-test).

Pure Python 3.12 standard-library module for evaluating hierarchical
label-matching alert routing trees, running assertion unit-test suites,
linting shadowed/unreachable routes, and measuring test coverage.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-alert-route-test"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "evaluate_alert_route",
        "description": "Route a single alert label map through a hierarchical routing tree and return matched receivers and path trace.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "labels": {"type": "object"},
                "tree": {"type": "object"},
            },
            "required": ["labels", "tree"],
        },
    },
    {
        "name": "run_route_test_suite",
        "description": "Execute a suite of unit test assertions (labels -> expected_receivers) against an alert routing tree.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tree": {"type": "object"},
                "cases": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["tree", "cases"],
        },
    },
    {
        "name": "lint_routing_tree",
        "description": "Validate routing tree syntax, receiver allowlist, regex patterns, empty matchers, and shadowed routes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tree": {"type": "object"},
                "defined_receivers": {"type": "array", "items": {"type": "string"}, "default": []},
            },
            "required": ["tree"],
        },
    },
    {
        "name": "summarize_route_coverage",
        "description": "Measure which routing tree nodes and receivers are hit by a corpus of sample alerts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tree": {"type": "object"},
                "alerts": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["tree", "alerts"],
        },
    },
]


def _matches_node(labels: dict[str, str], node: dict[str, Any]) -> bool:
    exact = node.get("match") or {}
    if not isinstance(exact, dict):
        raise ValueError("route.match must be a JSON object")
    for k, expected in exact.items():
        if labels.get(str(k)) != str(expected):
            return False

    regex_map = node.get("match_re") or {}
    if not isinstance(regex_map, dict):
        raise ValueError("route.match_re must be a JSON object")
    for k, pattern in regex_map.items():
        val = labels.get(str(k), "")
        if re.fullmatch(str(pattern), val) is None:
            return False
    return True


def _route_recursive(
    labels: dict[str, str],
    node: dict[str, Any],
    path: str,
    inherited_receiver: str,
    receivers: list[str],
    trace: list[str],
) -> bool:
    eff_receiver = str(node.get("receiver", inherited_receiver)).strip() or inherited_receiver
    matched_child = False

    for idx, child in enumerate(node.get("routes") or []):
        if not isinstance(child, dict):
            raise ValueError(f"{path}.routes[{idx}] must be an object")
        child_path = f"{path}.routes[{idx}]"
        if _matches_node(labels, child):
            matched_child = True
            _route_recursive(labels, child, child_path, eff_receiver, receivers, trace)
            if not bool(child.get("continue", False)):
                break

    if not matched_child:
        trace.append(path)
        if eff_receiver and eff_receiver not in receivers:
            receivers.append(eff_receiver)
    return matched_child


def evaluate_alert_route(
    labels: dict[str, Any],
    tree: dict[str, Any],
) -> dict[str, Any]:
    """Evaluate a single alert label map through a hierarchical routing tree."""
    if not isinstance(labels, dict):
        raise ValueError("labels must be a JSON object")
    if not isinstance(tree, dict):
        raise ValueError("tree must be a JSON object")
    root_receiver = str(tree.get("receiver", "")).strip()
    if not root_receiver:
        raise ValueError("root tree must define a non-empty receiver")

    clean_labels = {str(k).strip(): str(v) for k, v in labels.items()}
    receivers: list[str] = []
    trace: list[str] = []
    _route_recursive(clean_labels, tree, "root", root_receiver, receivers, trace)
    return {
        "labels": clean_labels,
        "matched_receivers": receivers,
        "matched_paths": trace,
        "fanout_count": len(receivers),
    }


def run_route_test_suite(
    tree: dict[str, Any],
    cases: list[dict[str, Any]],
) -> dict[str, Any]:
    """Run unit test assertions against an alert routing tree."""
    if not isinstance(cases, list):
        raise ValueError("cases must be a list")

    passed = 0
    failed = 0
    results: list[dict[str, Any]] = []

    for idx, case in enumerate(cases):
        if not isinstance(case, dict):
            raise ValueError(f"cases[{idx}] must be an object")
        name = str(case.get("name", f"case-{idx + 1}")).strip()
        labels = case.get("labels") or {}
        if "expected_receivers" in case:
            expected = [str(r).strip() for r in (case.get("expected_receivers") or [])]
        else:
            single = str(case.get("expected_receiver", "")).strip()
            expected = [single] if single else []

        eval_res = evaluate_alert_route(labels, tree)
        actual = eval_res["matched_receivers"]
        ok = actual == expected
        if ok:
            passed += 1
        else:
            failed += 1
        results.append(
            {
                "name": name,
                "passed": ok,
                "expected_receivers": expected,
                "actual_receivers": actual,
                "matched_paths": eval_res["matched_paths"],
            }
        )

    return {
        "total_cases": len(cases),
        "passed_count": passed,
        "failed_count": failed,
        "all_passed": failed == 0,
        "results": results,
    }


def _subsumes(prev_node: dict[str, Any], cur_node: dict[str, Any]) -> bool:
    """Return True if prev_node is a strict catch-all or subset matcher that shadows cur_node."""
    if bool(prev_node.get("continue", False)):
        return False
    prev_exact = {str(k): str(v) for k, v in (prev_node.get("match") or {}).items()}
    prev_re = {str(k): str(v) for k, v in (prev_node.get("match_re") or {}).items()}
    if not prev_exact and not prev_re:
        return True
    cur_exact = {str(k): str(v) for k, v in (cur_node.get("match") or {}).items()}
    cur_re = {str(k): str(v) for k, v in (cur_node.get("match_re") or {}).items()}
    if prev_re:
        return False
    return all(cur_exact.get(k) == v for k, v in prev_exact.items()) and not (set(prev_exact) - set(cur_exact))


def lint_routing_tree(
    tree: dict[str, Any],
    defined_receivers: list[str] | None = None,
) -> dict[str, Any]:
    """Audit routing tree for invalid receivers, bad regexes, and shadowed rules."""
    if not isinstance(tree, dict):
        raise ValueError("tree must be a JSON object")
    known = {str(r).strip() for r in (defined_receivers or []) if str(r).strip()}
    errors: list[str] = []
    warnings: list[str] = []
    route_count = 0

    def _walk(node: dict[str, Any], path: str) -> None:
        nonlocal route_count
        route_count += 1
        rec = str(node.get("receiver", "")).strip()
        if path == "root" and not rec:
            errors.append("root route missing receiver")
        if rec and known and rec not in known:
            errors.append(f"{path} references undefined receiver {rec!r}")

        for k, pat in (node.get("match_re") or {}).items():
            try:
                re.fullmatch(str(pat), "")
            except re.error as exc:
                errors.append(f"{path}.match_re[{k!r}] invalid regex {pat!r}: {exc}")

        children = node.get("routes") or []
        if not isinstance(children, list):
            errors.append(f"{path}.routes must be a list")
            return
        for idx, child in enumerate(children):
            cpath = f"{path}.routes[{idx}]"
            if not isinstance(child, dict):
                errors.append(f"{cpath} must be an object")
                continue
            for prev_idx in range(idx):
                prev = children[prev_idx]
                if isinstance(prev, dict) and _subsumes(prev, child):
                    warnings.append(f"{cpath} may be shadowed by earlier sibling {path}.routes[{prev_idx}]")
                    break
            _walk(child, cpath)

    _walk(tree, "root")
    return {
        "valid": len(errors) == 0,
        "route_count": route_count,
        "errors": errors,
        "warnings": warnings,
    }


def summarize_route_coverage(
    tree: dict[str, Any],
    alerts: list[dict[str, Any]],
) -> dict[str, Any]:
    """Summarize route path and receiver coverage over a sample alert corpus."""
    if not isinstance(alerts, list):
        raise ValueError("alerts must be a list")

    all_paths: list[str] = []
    all_receivers: set[str] = set()

    def _collect(node: dict[str, Any], path: str, inherited: str) -> None:
        eff = str(node.get("receiver", inherited)).strip() or inherited
        if eff:
            all_receivers.add(eff)
        children = node.get("routes") or []
        if not children:
            all_paths.append(path)
        else:
            all_paths.append(path)
            for idx, ch in enumerate(children):
                if isinstance(ch, dict):
                    _collect(ch, f"{path}.routes[{idx}]", eff)

    root_rec = str(tree.get("receiver", "")).strip()
    _collect(tree, "root", root_rec)

    hit_paths: dict[str, int] = {}
    hit_receivers: dict[str, int] = {}
    for alert in alerts:
        lbls = alert.get("labels", alert) if isinstance(alert, dict) else {}
        res = evaluate_alert_route(lbls, tree)
        for p in res["matched_paths"]:
            hit_paths[p] = hit_paths.get(p, 0) + 1
        for r in res["matched_receivers"]:
            hit_receivers[r] = hit_receivers.get(r, 0) + 1

    uncovered_paths = [p for p in all_paths if p not in hit_paths]
    uncovered_receivers = sorted(all_receivers - set(hit_receivers.keys()))
    cov_pct = round((len(hit_paths) / len(all_paths) * 100.0) if all_paths else 0.0, 2)

    return {
        "total_alerts": len(alerts),
        "total_route_nodes": len(all_paths),
        "hit_route_nodes": len(hit_paths),
        "route_coverage_pct": cov_pct,
        "uncovered_paths": uncovered_paths,
        "uncovered_receivers": uncovered_receivers,
        "receiver_hits": hit_receivers,
    }


TOOL_HANDLERS = {
    "evaluate_alert_route": evaluate_alert_route,
    "run_route_test_suite": run_route_test_suite,
    "lint_routing_tree": lint_routing_tree,
    "summarize_route_coverage": summarize_route_coverage,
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
    parser = argparse.ArgumentParser(description="Alertmanager-Style Routing Tree Unit Tester CLI")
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
