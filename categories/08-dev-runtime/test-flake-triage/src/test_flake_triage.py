"""Pure-stdlib offline CI test flakiness analyzer and JUnit/pytest report parser."""

from __future__ import annotations

import argparse
import json
import math
import re
import statistics
import sys
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from typing import Any

PLUGIN_ID = "superai-test-flake-triage"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_junit_xml",
        "description": "Parse JUnit XML content into a normalized CI test run object.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "xml_content": {"type": "string", "description": "Raw JUnit XML document."},
                "run_id": {"type": "string", "description": "Optional CI run identifier."},
            },
            "required": ["xml_content"],
        },
    },
    {
        "name": "parse_pytest_report",
        "description": "Parse pytest JSON report or verbose text output into a normalized CI test run.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "report_content": {"type": "string"},
                "format_hint": {"type": "string", "enum": ["auto", "json", "text"]},
                "run_id": {"type": "string"},
            },
            "required": ["report_content"],
        },
    },
    {
        "name": "analyze_flakiness",
        "description": "Analyze multiple CI runs for flip rate, entropy, burstiness, MAD/z-score outliers, and quarantine rank.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "runs": {"type": "array", "description": "List of normalized run dicts or JUnit XML strings."},
                "min_runs": {"type": "integer"},
                "quarantine_threshold": {"type": "number"},
            },
            "required": ["runs"],
        },
    },
    {
        "name": "cluster_failures",
        "description": "Normalize and cluster failure messages or tracebacks by Jaccard token similarity.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "failures": {"type": "array", "description": "List of failure dicts or message strings."},
                "similarity_threshold": {"type": "number"},
            },
            "required": ["failures"],
        },
    },
    {
        "name": "recommend_remediation",
        "description": "Produce prioritized quarantine and deterministic remediation plans from CI runs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "runs": {"type": "array"},
                "min_runs": {"type": "integer"},
                "quarantine_threshold": {"type": "number"},
            },
            "required": ["runs"],
        },
    },
]

_PYTEST_LINE_RE = re.compile(
    r"^(\S+::\S+)\s+(PASSED|FAILED|ERROR|SKIPPED|XFAIL|XPASS)(?:\s+\[\s*\d+%?\])?(?:\s+\(([\d.]+)s\))?",
    re.MULTILINE,
)
_HEX_RE = re.compile(r"0x[0-9a-fA-F]+")
_UUID_RE = re.compile(r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b")
_ISO_TS_RE = re.compile(r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?Z?")
_LINE_NUM_RE = re.compile(r"\bline\s+\d+\b", re.IGNORECASE)
_NUM_RE = re.compile(r"\b\d+(?:\.\d+)?\b")
_TOKEN_RE = re.compile(r"[a-zA-Z_][a-zA-Z0-9_]{2,}")

_CATEGORY_KEYWORDS: dict[str, tuple[str, ...]] = {
    "timing": ("timeout", "timed out", "deadline", "sleep", "race", "latency", "expired", "slow", "clock", "async"),
    "order": ("order", "sorted", "unsorted", "sequence", "index", "unexpected position", "hash seed", "nondeterministic"),
    "state": ("dirty", "leaked", "already exists", "cache", "global", "singleton", "leftover", "stale", "pollution", "duplicate key"),
    "io": ("connection", "broken pipe", "eof", "permission", "disk", "lock", "busy", "network", "port", "refused", "reset", "file not found"),
}

_PLAYBOOKS: dict[str, list[str]] = {
    "timing": [
        "Replace fixed sleeps with event/condition polling using monotonic deadlines.",
        "Freeze or inject deterministic fake clocks for timestamp assertions.",
        "Increase async wait margins only after eliminating busy-wait races.",
    ],
    "order": [
        "Sort collection outputs or compare canonical sets where ordering is unspecified.",
        "Seed PRNG and hash randomization consistently inside test fixtures.",
        "Assert explicit item keys instead of fragile positional indices.",
    ],
    "state": [
        "Isolate mutable globals, caches, and database rows per test via fixture teardown.",
        "Use unique per-test namespaces or temporary directories instead of shared paths.",
        "Run targeted subset under randomized order plugin to uncover hidden coupling.",
    ],
    "io": [
        "Bind ephemeral port 0 in local integration tests instead of hard-coded ports.",
        "Mock unreliable external boundaries with deterministic in-memory fakes.",
        "Ensure file handles and locks are released via context managers.",
    ],
    "unknown": [
        "Capture full structured logs and seed values on failure.",
        "Re-run the test repeatedly in isolation to distinguish environment noise from logic bugs.",
    ],
}


def _summarize_cases(run_id: str, cases: list[dict[str, Any]], fmt: str) -> dict[str, Any]:
    counts = Counter(c["outcome"] for c in cases)
    total_dur = round(sum(float(c.get("duration", 0.0)) for c in cases), 4)
    return {
        "run_id": run_id,
        "format": fmt,
        "summary": {
            "total": len(cases),
            "passed": counts.get("passed", 0),
            "failed": counts.get("failed", 0),
            "error": counts.get("error", 0),
            "skipped": counts.get("skipped", 0),
            "duration": total_dur,
        },
        "cases": cases,
    }


def parse_junit_xml(xml_content: str, run_id: str | None = None) -> dict[str, Any]:
    """Safely parse JUnit XML into a normalized run dict."""
    if not isinstance(xml_content, str) or not xml_content.strip():
        raise ValueError("xml_content must be a non-empty string")
    if "<!DOCTYPE" in xml_content.upper() or "<!ENTITY" in xml_content.upper():
        raise ValueError("DOCTYPE and ENTITY declarations are rejected for safe XML parsing")
    try:
        root = ET.fromstring(xml_content)
    except ET.ParseError as exc:
        raise ValueError(f"Invalid JUnit XML: {exc}") from exc

    cases: list[dict[str, Any]] = []
    suites = list(root.findall(".//testsuite"))
    if root.tag == "testsuite":
        suites = [root]
    elif not suites and root.tag == "testsuites":
        suites = []
    elif not suites:
        raise ValueError("XML root must be <testsuites> or <testsuite>")

    for suite in suites:
        for tc in suite.findall("testcase"):
            cls_name = (tc.attrib.get("classname") or "").strip()
            name = (tc.attrib.get("name") or "unnamed").strip()
            test_id = f"{cls_name}::{name}" if cls_name else name
            duration = float(tc.attrib.get("time") or 0.0)
            failure = tc.find("failure")
            error = tc.find("error")
            skipped = tc.find("skipped")
            if failure is not None:
                outcome = "failed"
                message = failure.attrib.get("message") or ""
                traceback = (failure.text or "").strip()
            elif error is not None:
                outcome = "error"
                message = error.attrib.get("message") or ""
                traceback = (error.text or "").strip()
            elif skipped is not None:
                outcome = "skipped"
                message = skipped.attrib.get("message") or ""
                traceback = (skipped.text or "").strip()
            else:
                outcome = "passed"
                message = ""
                traceback = ""
            cases.append({
                "test_id": test_id,
                "outcome": outcome,
                "duration": round(duration, 6),
                "message": message.strip(),
                "traceback": traceback,
            })
    return _summarize_cases(run_id or "junit-run", cases, "junit_xml")


def _parse_pytest_json(report_content: str, run_id: str | None) -> dict[str, Any]:
    try:
        data = json.loads(report_content)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid pytest JSON report: {exc}") from exc
    if not isinstance(data, dict) or not isinstance(data.get("tests"), list):
        raise ValueError("pytest JSON report must contain a 'tests' array")
    cases: list[dict[str, Any]] = []
    for item in data["tests"]:
        if not isinstance(item, dict):
            continue
        nodeid = str(item.get("nodeid") or item.get("name") or "unnamed")
        raw_out = str(item.get("outcome") or "passed").lower()
        outcome = raw_out if raw_out in ("passed", "failed", "error", "skipped") else "failed"
        call = item.get("call") if isinstance(item.get("call"), dict) else {}
        duration = float(call.get("duration") or item.get("duration") or 0.0)
        crash = call.get("crash") if isinstance(call.get("crash"), dict) else {}
        message = str(crash.get("message") or item.get("message") or "").strip()
        traceback = str(call.get("longrepr") or item.get("longrepr") or "").strip()
        cases.append({
            "test_id": nodeid,
            "outcome": outcome,
            "duration": round(duration, 6),
            "message": message,
            "traceback": traceback,
        })
    return _summarize_cases(run_id or "pytest-json-run", cases, "pytest_json")


def _parse_pytest_text(report_content: str, run_id: str | None) -> dict[str, Any]:
    cases: list[dict[str, Any]] = []
    failures_map: dict[str, str] = {}
    current_fail: str | None = None
    buf: list[str] = []

    for line in report_content.splitlines():
        hdr = re.match(r"^_{3,}\s+(.+?)\s+_{3,}$", line.strip())
        if hdr:
            if current_fail and buf:
                failures_map[current_fail] = "\n".join(buf).strip()
            current_fail = hdr.group(1).strip()
            buf = []
            continue
        if current_fail is not None:
            if line.startswith("="):
                failures_map[current_fail] = "\n".join(buf).strip()
                current_fail = None
                buf = []
            else:
                buf.append(line)
    if current_fail and buf:
        failures_map[current_fail] = "\n".join(buf).strip()

    for match in _PYTEST_LINE_RE.finditer(report_content):
        nodeid, raw_status, dur_str = match.group(1), match.group(2), match.group(3)
        status_map = {
            "PASSED": "passed",
            "FAILED": "failed",
            "ERROR": "error",
            "SKIPPED": "skipped",
            "XFAIL": "skipped",
            "XPASS": "passed",
        }
        outcome = status_map.get(raw_status, "failed")
        short_name = nodeid.rsplit("::", 1)[-1]
        tb = failures_map.get(nodeid) or failures_map.get(short_name) or ""
        msg = tb.splitlines()[-1].strip() if tb else ""
        cases.append({
            "test_id": nodeid,
            "outcome": outcome,
            "duration": float(dur_str) if dur_str else 0.0,
            "message": msg,
            "traceback": tb,
        })
    return _summarize_cases(run_id or "pytest-text-run", cases, "pytest_text")


def parse_pytest_report(
    report_content: str,
    format_hint: str = "auto",
    run_id: str | None = None,
) -> dict[str, Any]:
    """Parse pytest JSON or verbose text output into a normalized run dict."""
    if not isinstance(report_content, str) or not report_content.strip():
        raise ValueError("report_content must be a non-empty string")
    hint = format_hint.lower().strip()
    if hint not in ("auto", "json", "text"):
        raise ValueError("format_hint must be 'auto', 'json', or 'text'")
    if hint == "json" or (hint == "auto" and report_content.lstrip().startswith("{")):
        return _parse_pytest_json(report_content, run_id)
    return _parse_pytest_text(report_content, run_id)


def _normalize_signature(text: str) -> str:
    cleaned = _ISO_TS_RE.sub("<TS>", text)
    cleaned = _UUID_RE.sub("<UUID>", cleaned)
    cleaned = _HEX_RE.sub("<HEX>", cleaned)
    cleaned = _LINE_NUM_RE.sub("line <N>", cleaned)
    cleaned = _NUM_RE.sub("<NUM>", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip().lower()
    return cleaned


def _tokenize_signature(text: str) -> set[str]:
    norm = _normalize_signature(text)
    return {t for t in _TOKEN_RE.findall(norm) if t not in {"num", "hex", "uuid", "line", "file", "assert"}}


def _classify_remediation(text: str) -> dict[str, Any]:
    low = text.lower()
    best_cat = "unknown"
    best_hits: list[str] = []
    for cat, words in _CATEGORY_KEYWORDS.items():
        hits = [w for w in words if w in low]
        if len(hits) > len(best_hits):
            best_cat = cat
            best_hits = hits
    return {"category": best_cat, "matched_signals": best_hits}


def _shannon_binary_entropy(p: float) -> float:
    if p <= 0.0 or p >= 1.0:
        return 0.0
    return round(-(p * math.log2(p) + (1.0 - p) * math.log2(1.0 - p)), 4)


def _burstiness(fail_indices: list[int]) -> float:
    if len(fail_indices) < 2:
        return 0.0
    gaps = [fail_indices[i] - fail_indices[i - 1] for i in range(1, len(fail_indices))]
    if len(gaps) == 1:
        return 0.0
    mean_gap = statistics.fmean(gaps)
    std_gap = statistics.pstdev(gaps)
    denom = std_gap + mean_gap
    return round((std_gap - mean_gap) / denom, 4) if denom > 0 else 0.0


def _duration_stats(durations: list[tuple[str, float]]) -> dict[str, Any]:
    if not durations:
        return {"mean": 0.0, "median": 0.0, "std": 0.0, "mad": 0.0, "max_mod_z": 0.0, "outliers": []}
    vals = [d for _, d in durations]
    med = statistics.median(vals)
    mean = statistics.fmean(vals)
    std = statistics.pstdev(vals) if len(vals) > 1 else 0.0
    abs_devs = [abs(v - med) for v in vals]
    mad = statistics.median(abs_devs)
    outliers: list[dict[str, Any]] = []
    max_z = 0.0
    if mad > 0:
        for rid, v in durations:
            mz = 0.6745 * (v - med) / mad
            if abs(mz) > max_z:
                max_z = abs(mz)
            if abs(mz) >= 3.5:
                outliers.append({"run_id": rid, "duration": round(v, 4), "modified_z": round(mz, 3)})
    return {
        "mean": round(mean, 4),
        "median": round(med, 4),
        "std": round(std, 4),
        "mad": round(mad, 4),
        "max_mod_z": round(max_z, 3),
        "outliers": outliers,
    }


def _normalize_run(item: Any, idx: int) -> dict[str, Any]:
    if isinstance(item, str):
        stripped = item.lstrip()
        if stripped.startswith("<"):
            return parse_junit_xml(item, run_id=f"run-{idx + 1}")
        return parse_pytest_report(item, run_id=f"run-{idx + 1}")
    if isinstance(item, dict) and isinstance(item.get("cases"), list):
        return {"run_id": str(item.get("run_id") or f"run-{idx + 1}"), "cases": item["cases"]}
    raise ValueError(f"Run at index {idx} must be a normalized run object or XML/report string")


def analyze_flakiness(
    runs: list[Any],
    min_runs: int = 2,
    quarantine_threshold: float = 0.55,
) -> dict[str, Any]:
    """Analyze CI test runs for flakiness metrics and quarantine rankings."""
    if not isinstance(runs, list) or not runs:
        raise ValueError("runs must be a non-empty list")
    normalized = [_normalize_run(r, i) for i, r in enumerate(runs)]

    history: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for run in normalized:
        for case in run["cases"]:
            history[str(case["test_id"])].append({
                "run_id": run["run_id"],
                "outcome": str(case.get("outcome", "passed")).lower(),
                "duration": float(case.get("duration", 0.0)),
                "message": str(case.get("message", "")),
                "traceback": str(case.get("traceback", "")),
            })

    tests_report: list[dict[str, Any]] = []
    quarantine: list[dict[str, Any]] = []

    for test_id, records in sorted(history.items()):
        total = len(records)
        non_skip = [r for r in records if r["outcome"] != "skipped"]
        pass_cnt = sum(1 for r in non_skip if r["outcome"] == "passed")
        fail_cnt = sum(1 for r in non_skip if r["outcome"] == "failed")
        err_cnt = sum(1 for r in non_skip if r["outcome"] == "error")
        skip_cnt = total - len(non_skip)
        effective = len(non_skip)
        fail_total = fail_cnt + err_cnt

        binary_seq = [0 if r["outcome"] == "passed" else 1 for r in non_skip]
        flips = sum(1 for i in range(1, len(binary_seq)) if binary_seq[i] != binary_seq[i - 1])
        flip_rate = round(flips / (len(binary_seq) - 1), 4) if len(binary_seq) > 1 else 0.0
        fail_rate = round(fail_total / effective, 4) if effective > 0 else 0.0
        entropy = _shannon_binary_entropy(fail_rate)
        fail_indices = [i for i, b in enumerate(binary_seq) if b == 1]
        burst = _burstiness(fail_indices)
        dur_stats = _duration_stats([(r["run_id"], r["duration"]) for r in non_skip])
        dur_factor = min(1.0, dur_stats["max_mod_z"] / 10.0) if dur_stats["outliers"] else 0.0

        raw_score = 0.45 * flip_rate + 0.35 * entropy + 0.10 * max(0.0, burst) + 0.10 * dur_factor
        flake_score = round(min(1.0, raw_score), 4)

        if effective < min_runs:
            classification = "insufficient_data"
        elif fail_total == 0:
            classification = "duration_unstable" if dur_stats["outliers"] else "stable_pass"
        elif pass_cnt == 0:
            classification = "deterministic_fail"
        else:
            classification = "intermittent_flake"

        combined_text = " ".join(
            f"{r['message']} {r['traceback']}" for r in non_skip if r["outcome"] in ("failed", "error")
        )
        remediation = _classify_remediation(combined_text) if combined_text else {"category": "unknown", "matched_signals": []}
        is_quarantine = classification == "intermittent_flake" and flake_score >= quarantine_threshold

        entry = {
            "test_id": test_id,
            "total_runs": total,
            "passed": pass_cnt,
            "failed": fail_cnt,
            "error": err_cnt,
            "skipped": skip_cnt,
            "fail_rate": fail_rate,
            "flip_rate": flip_rate,
            "failure_entropy": entropy,
            "burstiness": burst,
            "flake_score": flake_score,
            "classification": classification,
            "duration_stats": dur_stats,
            "remediation_category": remediation["category"],
            "matched_signals": remediation["matched_signals"],
            "quarantine_candidate": is_quarantine,
        }
        tests_report.append(entry)
        if is_quarantine:
            quarantine.append(entry)

    quarantine.sort(key=lambda x: x["flake_score"], reverse=True)
    tests_report.sort(key=lambda x: (x["flake_score"], x["fail_rate"]), reverse=True)
    cls_counts = Counter(t["classification"] for t in tests_report)

    return {
        "run_count": len(normalized),
        "test_count": len(tests_report),
        "classification_counts": dict(cls_counts),
        "quarantine_candidates": [
            {
                "test_id": q["test_id"],
                "flake_score": q["flake_score"],
                "flip_rate": q["flip_rate"],
                "remediation_category": q["remediation_category"],
            }
            for q in quarantine
        ],
        "tests": tests_report,
    }


def cluster_failures(failures: list[Any], similarity_threshold: float = 0.45) -> dict[str, Any]:
    """Normalize and cluster failure messages or tracebacks using Jaccard similarity."""
    if not isinstance(failures, list):
        raise ValueError("failures must be a list")
    clusters: list[dict[str, Any]] = []

    for idx, item in enumerate(failures):
        if isinstance(item, str):
            test_id = f"case-{idx + 1}"
            text = item
        elif isinstance(item, dict):
            test_id = str(item.get("test_id") or f"case-{idx + 1}")
            text = f"{item.get('message', '')} {item.get('traceback', '')}".strip()
        else:
            continue
        if not text:
            continue
        tokens = _tokenize_signature(text)
        norm = _normalize_signature(text)
        placed = False
        for cl in clusters:
            ref_tokens = cl["_tokens"]
            union = ref_tokens | tokens
            sim = (len(ref_tokens & tokens) / len(union)) if union else (1.0 if norm == cl["signature"] else 0.0)
            if sim >= similarity_threshold or norm == cl["signature"]:
                cl["count"] += 1
                if test_id not in cl["affected_tests"]:
                    cl["affected_tests"].append(test_id)
                placed = True
                break
        if not placed:
            cat_info = _classify_remediation(text)
            clusters.append({
                "cluster_id": f"CL-{len(clusters) + 1:02d}",
                "signature": norm[:220],
                "representative": text[:300],
                "count": 1,
                "affected_tests": [test_id],
                "remediation_category": cat_info["category"],
                "matched_signals": cat_info["matched_signals"],
                "_tokens": tokens,
            })

    out_clusters = []
    for cl in sorted(clusters, key=lambda x: x["count"], reverse=True):
        out_clusters.append({k: v for k, v in cl.items() if k != "_tokens"})
    return {"total_failures": len(failures), "cluster_count": len(out_clusters), "clusters": out_clusters}


def recommend_remediation(
    runs: list[Any],
    min_runs: int = 2,
    quarantine_threshold: float = 0.55,
) -> dict[str, Any]:
    """Generate prioritized quarantine actions and category-specific remediation playbooks."""
    analysis = analyze_flakiness(runs, min_runs=min_runs, quarantine_threshold=quarantine_threshold)
    normalized = [_normalize_run(r, i) for i, r in enumerate(runs)]
    raw_failures: list[dict[str, str]] = []
    for run in normalized:
        for case in run["cases"]:
            if case.get("outcome") in ("failed", "error"):
                raw_failures.append({
                    "test_id": str(case["test_id"]),
                    "message": str(case.get("message", "")),
                    "traceback": str(case.get("traceback", "")),
                })
    clusters = cluster_failures(raw_failures)

    recommendations: list[dict[str, Any]] = []
    for test in analysis["tests"]:
        if test["classification"] not in ("intermittent_flake", "duration_unstable"):
            continue
        cat = test["remediation_category"]
        recommendations.append({
            "test_id": test["test_id"],
            "priority": "high" if test["quarantine_candidate"] else "medium",
            "action": "quarantine_and_fix" if test["quarantine_candidate"] else "monitor_and_harden",
            "flake_score": test["flake_score"],
            "category": cat,
            "playbook": _PLAYBOOKS.get(cat, _PLAYBOOKS["unknown"]),
        })

    return {
        "run_count": analysis["run_count"],
        "quarantine_count": len(analysis["quarantine_candidates"]),
        "quarantine_candidates": analysis["quarantine_candidates"],
        "failure_clusters": clusters["clusters"],
        "recommendations": recommendations,
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool invocation."""
    payload = args if args is not None else {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "parse_junit_xml":
            result = parse_junit_xml(payload["xml_content"], run_id=payload.get("run_id"))
        elif name == "parse_pytest_report":
            result = parse_pytest_report(
                payload["report_content"],
                format_hint=str(payload.get("format_hint", "auto")),
                run_id=payload.get("run_id"),
            )
        elif name == "analyze_flakiness":
            result = analyze_flakiness(
                payload["runs"],
                min_runs=int(payload.get("min_runs", 2)),
                quarantine_threshold=float(payload.get("quarantine_threshold", 0.55)),
            )
        elif name == "cluster_failures":
            result = cluster_failures(
                payload["failures"],
                similarity_threshold=float(payload.get("similarity_threshold", 0.45)),
            )
        elif name == "recommend_remediation":
            result = recommend_remediation(
                payload["runs"],
                min_runs=int(payload.get("min_runs", 2)),
                quarantine_threshold=float(payload.get("quarantine_threshold", 0.55)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline CI test flakiness analyzer")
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
