"""Pure-stdlib offline multi-run JUnit XML and pytest JSON trend comparator."""

from __future__ import annotations

import argparse
import json
import sys
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from typing import Any

PLUGIN_ID = "superai-junit-trend-diff"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_run",
        "description": "Parse a JUnit XML string, pytest JSON string, or normalized dict into a run object.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"description": "JUnit XML string, pytest JSON string, or normalized run dict."},
                "run_id": {"type": "string"},
            },
            "required": ["content"],
        },
    },
    {
        "name": "diff_runs",
        "description": "Compare baseline vs candidate runs to find newly broken, fixed, added, removed, and slower tests.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "baseline": {},
                "candidate": {},
                "duration_regression_pct": {"type": "number"},
            },
            "required": ["baseline", "candidate"],
        },
    },
    {
        "name": "compute_trend",
        "description": "Compute pass-rate trajectory, flapping tests, and trend slope across multiple CI runs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "runs": {"type": "array"},
            },
            "required": ["runs"],
        },
    },
    {
        "name": "find_duration_regressions",
        "description": "Identify tests whose duration regressed beyond percentage and absolute thresholds.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "baseline": {},
                "candidate": {},
                "min_pct_increase": {"type": "number"},
                "min_delta_s": {"type": "number"},
            },
            "required": ["baseline", "candidate"],
        },
    },
    {
        "name": "evaluate_release_gate",
        "description": "Evaluate release-gate verdict (pass/warn/block) comparing baseline and candidate runs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "baseline": {},
                "candidate": {},
                "max_new_failures": {"type": "integer"},
                "min_pass_rate_pct": {"type": "number"},
                "max_duration_regression_count": {"type": "integer"},
            },
            "required": ["baseline", "candidate"],
        },
    },
]


def _summarize(run_id: str, cases: dict[str, dict[str, Any]], fmt: str) -> dict[str, Any]:
    counts = Counter(c["outcome"] for c in cases.values())
    total = len(cases)
    non_skip = total - counts.get("skipped", 0)
    passed = counts.get("passed", 0)
    pass_rate = round((passed / non_skip) * 100.0, 2) if non_skip > 0 else 100.0
    dur = round(sum(float(c["duration"]) for c in cases.values()), 4)
    return {
        "run_id": run_id,
        "format": fmt,
        "summary": {
            "total": total,
            "passed": passed,
            "failed": counts.get("failed", 0),
            "error": counts.get("error", 0),
            "skipped": counts.get("skipped", 0),
            "pass_rate_pct": pass_rate,
            "duration_s": dur,
        },
        "cases": cases,
    }


def parse_run(content: Any, run_id: str | None = None) -> dict[str, Any]:
    """Normalize a JUnit XML string, pytest JSON string, or run dict."""
    rid = run_id or "run"
    if isinstance(content, dict) and isinstance(content.get("cases"), list):
        cases: dict[str, dict[str, Any]] = {}
        for item in content["cases"]:
            if isinstance(item, dict) and item.get("test_id"):
                tid = str(item["test_id"])
                cases[tid] = {"test_id": tid, "outcome": str(item.get("outcome", "passed")).lower(), "duration": float(item.get("duration", 0.0))}
        return _summarize(str(content.get("run_id") or rid), cases, "normalized")

    if not isinstance(content, str) or not content.strip():
        raise ValueError("content must be a non-empty XML/JSON string or normalized run dict")
    stripped = content.lstrip()
    if stripped.startswith("<"):
        if "<!DOCTYPE" in content.upper() or "<!ENTITY" in content.upper():
            raise ValueError("DOCTYPE/ENTITY declarations rejected for safe XML parsing")
        try:
            root = ET.fromstring(content)
        except ET.ParseError as exc:
            raise ValueError(f"Invalid JUnit XML: {exc}") from exc
        suites = [root] if root.tag == "testsuite" else list(root.findall(".//testsuite"))
        if root.tag not in ("testsuite", "testsuites"):
            raise ValueError("XML root must be <testsuite> or <testsuites>")
        cases = {}
        for suite in suites:
            for tc in suite.findall("testcase"):
                cls_n = (tc.attrib.get("classname") or "").strip()
                nm = (tc.attrib.get("name") or "unnamed").strip()
                tid = f"{cls_n}::{nm}" if cls_n else nm
                dur = float(tc.attrib.get("time") or 0.0)
                if tc.find("failure") is not None:
                    out = "failed"
                elif tc.find("error") is not None:
                    out = "error"
                elif tc.find("skipped") is not None:
                    out = "skipped"
                else:
                    out = "passed"
                cases[tid] = {"test_id": tid, "outcome": out, "duration": round(dur, 6)}
        return _summarize(rid, cases, "junit_xml")

    if stripped.startswith("{"):
        try:
            data = json.loads(content)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid pytest JSON: {exc}") from exc
        if not isinstance(data, dict) or not isinstance(data.get("tests"), list):
            raise ValueError("pytest JSON must contain a 'tests' array")
        cases = {}
        for item in data["tests"]:
            if not isinstance(item, dict):
                continue
            tid = str(item.get("nodeid") or item.get("name") or "unnamed")
            out = str(item.get("outcome") or "passed").lower()
            call = item.get("call") if isinstance(item.get("call"), dict) else {}
            dur = float(call.get("duration") or item.get("duration") or 0.0)
            cases[tid] = {"test_id": tid, "outcome": out, "duration": round(dur, 6)}
        return _summarize(rid, cases, "pytest_json")

    raise ValueError("Unrecognized run report format (expected JUnit XML or pytest JSON)")


def find_duration_regressions(
    baseline: Any,
    candidate: Any,
    min_pct_increase: float = 25.0,
    min_delta_s: float = 0.05,
) -> dict[str, Any]:
    """Find tests whose duration grew significantly from baseline to candidate."""
    b = parse_run(baseline, "baseline")["cases"]
    c = parse_run(candidate, "candidate")["cases"]
    regs: list[dict[str, Any]] = []
    for tid in sorted(set(b) & set(c)):
        bd = b[tid]["duration"]
        cd = c[tid]["duration"]
        delta = cd - bd
        pct = ((delta / bd) * 100.0) if bd > 0 else (100.0 if cd > 0 else 0.0)
        if delta >= min_delta_s and pct >= min_pct_increase:
            regs.append({
                "test_id": tid,
                "baseline_s": round(bd, 4),
                "candidate_s": round(cd, 4),
                "delta_s": round(delta, 4),
                "pct_increase": round(pct, 2),
            })
    regs.sort(key=lambda r: r["delta_s"], reverse=True)
    return {"regression_count": len(regs), "regressions": regs}


def diff_runs(baseline: Any, candidate: Any, duration_regression_pct: float = 25.0) -> dict[str, Any]:
    """Compare baseline vs candidate runs for status transitions and duration drift."""
    b_run = parse_run(baseline, "baseline")
    c_run = parse_run(candidate, "candidate")
    b = b_run["cases"]
    c = c_run["cases"]
    b_keys = set(b)
    c_keys = set(c)

    newly_broken: list[str] = []
    newly_fixed: list[str] = []
    persistent_failures: list[str] = []
    for tid in sorted(b_keys & c_keys):
        bo = b[tid]["outcome"]
        co = c[tid]["outcome"]
        b_bad = bo in ("failed", "error")
        c_bad = co in ("failed", "error")
        if not b_bad and c_bad:
            newly_broken.append(tid)
        elif b_bad and co == "passed":
            newly_fixed.append(tid)
        elif b_bad and c_bad:
            persistent_failures.append(tid)

    added = sorted(c_keys - b_keys)
    removed = sorted(b_keys - c_keys)
    dur_regs = find_duration_regressions(baseline, candidate, min_pct_increase=duration_regression_pct)["regressions"]
    pass_delta = round(c_run["summary"]["pass_rate_pct"] - b_run["summary"]["pass_rate_pct"], 2)

    return {
        "baseline_summary": b_run["summary"],
        "candidate_summary": c_run["summary"],
        "pass_rate_delta_pct": pass_delta,
        "newly_broken": newly_broken,
        "newly_fixed": newly_fixed,
        "persistent_failures": persistent_failures,
        "added_tests": added,
        "removed_tests": removed,
        "duration_regressions": dur_regs,
    }


def compute_trend(runs: list[Any]) -> dict[str, Any]:
    """Compute pass-rate trajectory, linear slope, and flapping tests across 2+ runs."""
    if not isinstance(runs, list) or len(runs) < 2:
        raise ValueError("runs must be a list of at least 2 run reports")
    parsed = [parse_run(r, f"run-{i + 1}") for i, r in enumerate(runs)]
    rates = [r["summary"]["pass_rate_pct"] for r in parsed]
    n = len(rates)
    mean_x = (n - 1) / 2.0
    mean_y = sum(rates) / n
    denom = sum((i - mean_x) ** 2 for i in range(n))
    slope = round(sum((i - mean_x) * (rates[i] - mean_y) for i in range(n)) / denom, 3) if denom > 0 else 0.0

    history: dict[str, list[str]] = defaultdict(list)
    for r in parsed:
        for tid, case in r["cases"].items():
            if case["outcome"] != "skipped":
                history[tid].append(case["outcome"])

    flapping: list[str] = []
    for tid, seq in sorted(history.items()):
        norm_seq = [0 if s == "passed" else 1 for s in seq]
        flips = sum(1 for i in range(1, len(norm_seq)) if norm_seq[i] != norm_seq[i - 1])
        if flips >= 1 and 0 in norm_seq and 1 in norm_seq:
            flapping.append(tid)

    direction = "improving" if slope > 0.5 else ("degrading" if slope < -0.5 else "stable")
    return {
        "run_count": n,
        "pass_rate_series": rates,
        "slope_pct_per_run": slope,
        "direction": direction,
        "flapping_count": len(flapping),
        "flapping_tests": flapping,
    }


def evaluate_release_gate(
    baseline: Any,
    candidate: Any,
    max_new_failures: int = 0,
    min_pass_rate_pct: float = 95.0,
    max_duration_regression_count: int = 3,
) -> dict[str, Any]:
    """Evaluate pass/warn/block release-gate verdict between baseline and candidate."""
    diff = diff_runs(baseline, candidate)
    cand_rate = diff["candidate_summary"]["pass_rate_pct"]
    reasons: list[str] = []
    verdict = "pass"

    if len(diff["newly_broken"]) > max_new_failures:
        reasons.append(f"{len(diff['newly_broken'])} newly broken test(s) exceed limit {max_new_failures}")
        verdict = "block"
    if cand_rate < min_pass_rate_pct:
        reasons.append(f"pass_rate {cand_rate}% is below minimum {min_pass_rate_pct}%")
        verdict = "block"
    if len(diff["duration_regressions"]) > max_duration_regression_count:
        reasons.append(f"{len(diff['duration_regressions'])} duration regression(s) exceed limit {max_duration_regression_count}")
        if verdict != "block":
            verdict = "warn"

    return {
        "verdict": verdict,
        "candidate_pass_rate_pct": cand_rate,
        "newly_broken_count": len(diff["newly_broken"]),
        "duration_regression_count": len(diff["duration_regressions"]),
        "reasons": reasons,
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    payload = args if args is not None else {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "parse_run":
            result = parse_run(payload["content"], run_id=payload.get("run_id"))
        elif name == "diff_runs":
            result = diff_runs(
                payload["baseline"],
                payload["candidate"],
                duration_regression_pct=float(payload.get("duration_regression_pct", 25.0)),
            )
        elif name == "compute_trend":
            result = compute_trend(payload["runs"])
        elif name == "find_duration_regressions":
            result = find_duration_regressions(
                payload["baseline"],
                payload["candidate"],
                min_pct_increase=float(payload.get("min_pct_increase", 25.0)),
                min_delta_s=float(payload.get("min_delta_s", 0.05)),
            )
        elif name == "evaluate_release_gate":
            result = evaluate_release_gate(
                payload["baseline"],
                payload["candidate"],
                max_new_failures=int(payload.get("max_new_failures", 0)),
                min_pass_rate_pct=float(payload.get("min_pass_rate_pct", 95.0)),
                max_duration_regression_count=int(payload.get("max_duration_regression_count", 3)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline JUnit/pytest trend comparator")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to run")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments object")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        arguments = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(parsed.tool, arguments)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
