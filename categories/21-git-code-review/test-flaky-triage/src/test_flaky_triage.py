"""CI JUnit XML Flaky-Test Pattern Triager (test-flaky-triage).

Pure Python 3.12 stdlib implementation providing:
- JUnit XML report parser (xml.etree.ElementTree)
- Multi-run flakiness flip-rate analyzer (stable / broken / flaky classification)
- Quarantine priority ranker
- Markdown CI stability trend and triage report builder
"""

from __future__ import annotations

import argparse
import json
from typing import Any
import xml.etree.ElementTree as ET

PLUGIN_ID = "superai-test-flaky-triage"


def parse_junit_xml(xml_text: str) -> dict[str, Any]:
    """Parse a JUnit XML string into normalized testcase outcome records."""
    if not isinstance(xml_text, str) or not xml_text.strip():
        raise ValueError("'xml_text' must be a non-empty JUnit XML string.")
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as exc:
        raise ValueError(f"Invalid JUnit XML: {exc}") from exc

    cases: list[dict[str, Any]] = []
    for tc in root.iter("testcase"):
        classname = str(tc.attrib.get("classname") or "").strip()
        name = str(tc.attrib.get("name") or "").strip()
        full_id = f"{classname}.{name}".strip(".") if classname else name
        duration = float(tc.attrib.get("time") or 0.0)
        message = ""
        if tc.find("failure") is not None:
            status = "failed"
            node = tc.find("failure")
            message = str((node.attrib.get("message") if node is not None else "") or "")
        elif tc.find("error") is not None:
            status = "failed"
            node = tc.find("error")
            message = str((node.attrib.get("message") if node is not None else "") or "")
        elif tc.find("skipped") is not None:
            status = "skipped"
        else:
            status = "passed"
        cases.append(
            {
                "id": full_id,
                "status": status,
                "duration": round(duration, 4),
                "message": message[:160],
            }
        )

    passed = sum(1 for c in cases if c["status"] == "passed")
    failed = sum(1 for c in cases if c["status"] == "failed")
    skipped = sum(1 for c in cases if c["status"] == "skipped")
    return {
        "total": len(cases),
        "passed": passed,
        "failed": failed,
        "skipped": skipped,
        "cases": cases,
    }


def _normalize_runs(runs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(runs, list) or not runs:
        raise ValueError("'runs' must be a non-empty list of CI run objects.")
    normalized: list[dict[str, Any]] = []
    for idx, run in enumerate(runs):
        run_id = str(run.get("run_id") or f"run-{idx + 1}")
        if "junit_xml" in run and run["junit_xml"]:
            cases = parse_junit_xml(str(run["junit_xml"]))["cases"]
        elif isinstance(run.get("results"), list):
            cases = [
                {
                    "id": str(item.get("id", "")).strip(),
                    "status": str(item.get("status", "passed")).strip().lower(),
                    "duration": float(item.get("duration", 0.0) or 0.0),
                    "message": str(item.get("message", "") or "")[:160],
                }
                for item in run["results"]
                if str(item.get("id", "")).strip()
            ]
        else:
            raise ValueError(f"Run '{run_id}' must provide 'junit_xml' or 'results'.")
        normalized.append({"run_id": run_id, "cases": cases})
    return normalized


def analyze_flakiness(runs: list[dict[str, Any]]) -> dict[str, Any]:
    """Analyze test outcomes across ordered CI runs to compute flip rates and trends."""
    norm = _normalize_runs(runs)
    history: dict[str, list[str]] = {}
    durations: dict[str, list[float]] = {}
    messages: dict[str, list[str]] = {}
    run_pass_rates: list[dict[str, Any]] = []

    for run in norm:
        r_pass = 0
        r_exec = 0
        for case in run["cases"]:
            tid = case["id"]
            st = case["status"]
            if st == "skipped":
                continue
            r_exec += 1
            if st == "passed":
                r_pass += 1
            history.setdefault(tid, []).append(st)
            durations.setdefault(tid, []).append(case["duration"])
            if case["message"]:
                messages.setdefault(tid, []).append(case["message"])
        run_pass_rates.append(
            {
                "run_id": run["run_id"],
                "executed": r_exec,
                "passed": r_pass,
                "pass_rate_pct": round((r_pass / r_exec) * 100.0, 1) if r_exec else 100.0,
            }
        )

    tests_out: list[dict[str, Any]] = []
    for tid in sorted(history):
        seq = history[tid]
        total = len(seq)
        fails = sum(1 for s in seq if s == "failed")
        passes = total - fails
        flips = sum(1 for i in range(1, total) if seq[i] != seq[i - 1])
        flip_rate = round(flips / (total - 1), 3) if total > 1 else 0.0
        fail_rate = round(fails / total, 3)

        if fails == 0:
            classification = "stable_pass"
        elif passes == 0:
            classification = "consistently_failing"
        else:
            classification = "flaky"

        avg_dur = round(sum(durations[tid]) / len(durations[tid]), 3)
        tests_out.append(
            {
                "id": tid,
                "classification": classification,
                "runs": total,
                "passed": passes,
                "failed": fails,
                "flips": flips,
                "flip_rate": flip_rate,
                "fail_rate": fail_rate,
                "avg_duration": avg_dur,
                "sample_message": messages.get(tid, [""])[0],
            }
        )

    tests_out.sort(key=lambda item: (0 if item["classification"] == "flaky" else 1, -item["flip_rate"], -item["fail_rate"], item["id"]))
    flaky_list = [t for t in tests_out if t["classification"] == "flaky"]
    broken_list = [t for t in tests_out if t["classification"] == "consistently_failing"]

    trend = "stable"
    if len(run_pass_rates) >= 2:
        delta = run_pass_rates[-1]["pass_rate_pct"] - run_pass_rates[0]["pass_rate_pct"]
        if delta >= 5.0:
            trend = "improving"
        elif delta <= -5.0:
            trend = "degrading"

    return {
        "run_count": len(norm),
        "test_count": len(tests_out),
        "flaky_count": len(flaky_list),
        "broken_count": len(broken_list),
        "stability_trend": trend,
        "run_pass_rates": run_pass_rates,
        "tests": tests_out,
    }


def recommend_quarantine(
    runs: list[dict[str, Any]],
    min_flips: int = 1,
    min_fail_rate: float = 0.1,
) -> dict[str, Any]:
    """Identify and rank flaky tests recommended for CI quarantine."""
    analysis = analyze_flakiness(runs)
    candidates: list[dict[str, Any]] = []
    for item in analysis["tests"]:
        if item["classification"] != "flaky":
            continue
        if item["flips"] < min_flips or item["fail_rate"] < min_fail_rate:
            continue
        severity_score = round(item["flip_rate"] * 6.0 + item["fail_rate"] * 3.0 + min(1.0, item["avg_duration"] / 10.0), 2)
        priority = "high" if severity_score >= 5.0 else ("medium" if severity_score >= 2.5 else "low")
        candidates.append(
            {
                "id": item["id"],
                "priority": priority,
                "score": severity_score,
                "flips": item["flips"],
                "flip_rate": item["flip_rate"],
                "fail_rate": item["fail_rate"],
                "sample_message": item["sample_message"],
            }
        )
    candidates.sort(key=lambda c: (-c["score"], c["id"]))
    return {
        "quarantine_count": len(candidates),
        "stability_trend": analysis["stability_trend"],
        "candidates": candidates,
    }


def render_flaky_report(runs: list[dict[str, Any]]) -> dict[str, Any]:
    """Render a concise Markdown flaky-test triage report."""
    analysis = analyze_flakiness(runs)
    quar = recommend_quarantine(runs)

    lines = [
        "## CI Flaky-Test Triage Report",
        "",
        f"- **Runs Analyzed**: {analysis['run_count']} | **Tests Seen**: {analysis['test_count']}",
        f"- **Flaky**: {analysis['flaky_count']} | **Consistently Failing**: {analysis['broken_count']} | **Trend**: `{analysis['stability_trend']}`",
        "",
    ]
    if quar["candidates"]:
        lines.append("### Quarantine Candidates")
        for c in quar["candidates"]:
            lines.append(
                f"- [{c['priority'].upper()}] `{c['id']}` (flips={c['flips']}, flip_rate={c['flip_rate']}, fail_rate={c['fail_rate']})"
            )
    else:
        lines.append("No flaky tests meet quarantine criteria.")

    return {
        "analysis": analysis,
        "quarantine": quar,
        "markdown": "\n".join(lines).strip() + "\n",
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_junit_xml",
        "description": "Parse a JUnit XML string into normalized testcase outcome and duration records.",
        "inputSchema": {
            "type": "object",
            "properties": {"xml_text": {"type": "string"}},
            "required": ["xml_text"],
        },
    },
    {
        "name": "analyze_flakiness",
        "description": "Compute flakiness flip rates and classify tests across ordered CI runs.",
        "inputSchema": {
            "type": "object",
            "properties": {"runs": {"type": "array"}},
            "required": ["runs"],
        },
    },
    {
        "name": "recommend_quarantine",
        "description": "Rank flaky tests recommended for CI quarantine by flip rate and duration.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "runs": {"type": "array"},
                "min_flips": {"type": "integer", "default": 1},
                "min_fail_rate": {"type": "number", "default": 0.1},
            },
            "required": ["runs"],
        },
    },
    {
        "name": "render_flaky_report",
        "description": "Render a Markdown flaky-test triage report and reliability trend.",
        "inputSchema": {
            "type": "object",
            "properties": {"runs": {"type": "array"}},
            "required": ["runs"],
        },
    },
]


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")

    if name == "parse_junit_xml":
        return parse_junit_xml(xml_text=args["xml_text"])
    if name == "analyze_flakiness":
        return analyze_flakiness(runs=args["runs"])
    if name == "recommend_quarantine":
        return recommend_quarantine(
            runs=args["runs"],
            min_flips=int(args.get("min_flips", 1)),
            min_fail_rate=float(args.get("min_fail_rate", 0.1)),
        )
    if name == "render_flaky_report":
        return render_flaky_report(runs=args["runs"])
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool / --args."""
    parser = argparse.ArgumentParser(description="CI JUnit XML Flaky-Test Pattern Triager MCP plugin")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specifications as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON string of tool arguments.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>.")
    parsed_args = json.loads(ns.args)
    result = handle_tool_call(ns.tool, parsed_args)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
