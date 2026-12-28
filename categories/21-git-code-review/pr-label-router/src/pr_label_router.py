"""Diff-Path to PR Auto-Label & Triage Router (pr-label-router).

Pure Python 3.12 stdlib implementation providing:
- Glob-based PR file-path matcher with exclude patterns
- Size label classifier (size/xs .. size/xxl)
- Declarative label-rule conflict and duplicate auditor
- Combined PR triage plan emitting labels, risk level, and reviewer routing
"""

from __future__ import annotations

import argparse
import json
import re
from typing import Any

PLUGIN_ID = "superai-pr-label-router"

DEFAULT_SIZE_THRESHOLDS: list[tuple[str, int]] = [
    ("size/xs", 20),
    ("size/s", 80),
    ("size/m", 250),
    ("size/l", 500),
    ("size/xl", 1000),
]


def _norm_path(path: str) -> str:
    cleaned = str(path).replace("\\", "/").strip()
    while cleaned.startswith("./"):
        cleaned = cleaned[2:]
    return cleaned.lstrip("/")


def _glob_to_regex(pattern: str) -> str:
    raw = pattern.strip().replace("\\", "/").lstrip("/")
    parts: list[str] = []
    idx = 0
    length = len(raw)
    while idx < length:
        ch = raw[idx]
        if ch == "*":
            if idx + 1 < length and raw[idx + 1] == "*":
                if idx + 2 < length and raw[idx + 2] == "/":
                    parts.append("(?:.*/)?")
                    idx += 3
                    continue
                parts.append(".*")
                idx += 2
                continue
            parts.append("[^/]*")
            idx += 1
        elif ch == "?":
            parts.append("[^/]")
            idx += 1
        else:
            parts.append(re.escape(ch))
            idx += 1
    return "^" + "".join(parts) + "$"


def _matches_any(path: str, globs: list[str]) -> bool:
    for g in globs:
        if not str(g).strip():
            continue
        if re.fullmatch(_glob_to_regex(str(g)), path):
            return True
    return False


def assign_size_label(
    lines_changed: int,
    thresholds: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Map total changed line count to a size label."""
    if lines_changed < 0:
        raise ValueError("'lines_changed' cannot be negative.")
    pairs: list[tuple[str, int]] = []
    if thresholds:
        for row in thresholds:
            pairs.append((str(row["label"]), int(row["max_lines"])))
        pairs.sort(key=lambda kv: kv[1])
    else:
        pairs = list(DEFAULT_SIZE_THRESHOLDS)

    chosen = "size/xxl"
    for label, limit in pairs:
        if lines_changed <= limit:
            chosen = label
            break
    return {
        "lines_changed": lines_changed,
        "label": chosen,
        "oversized": chosen in {"size/xl", "size/xxl"},
    }


def evaluate_pr_labels(
    changed_files: list[str],
    rules: list[dict[str, Any]],
    lines_changed: int | None = None,
) -> dict[str, Any]:
    """Evaluate changed file paths against declarative labeling and reviewer rules."""
    if not isinstance(changed_files, list):
        raise ValueError("'changed_files' must be a list of file paths.")
    if not isinstance(rules, list):
        raise ValueError("'rules' must be a list of rule objects.")

    norm_files = [_norm_path(f) for f in changed_files if str(f).strip()]
    matched_labels: list[str] = []
    matched_reviewers: list[str] = []
    rule_hits: list[dict[str, Any]] = []
    high_priority = False

    for rule in rules:
        label = str(rule.get("label", "")).strip()
        globs = [str(g) for g in (rule.get("globs") or []) if str(g).strip()]
        excludes = [str(g) for g in (rule.get("exclude_globs") or []) if str(g).strip()]
        reviewers = [str(r).strip() for r in (rule.get("reviewers") or []) if str(r).strip()]
        require_all = bool(rule.get("require_all", False))
        if not label or not globs:
            continue

        hit_files = [
            f for f in norm_files
            if _matches_any(f, globs) and not _matches_any(f, excludes)
        ]
        matched = (len(hit_files) == len(norm_files) and bool(norm_files)) if require_all else bool(hit_files)
        if matched:
            if label not in matched_labels:
                matched_labels.append(label)
            for rev in reviewers:
                if rev not in matched_reviewers:
                    matched_reviewers.append(rev)
            if str(rule.get("priority", "")).lower() == "high":
                high_priority = True
            rule_hits.append(
                {
                    "label": label,
                    "matched_files": hit_files,
                    "reviewers": reviewers,
                }
            )

    size_info = assign_size_label(lines_changed) if lines_changed is not None else None
    if size_info and size_info["label"] not in matched_labels:
        matched_labels.append(size_info["label"])

    return {
        "labels": matched_labels,
        "reviewers": matched_reviewers,
        "size": size_info,
        "high_priority": high_priority,
        "rule_hits": rule_hits,
    }


def audit_label_rules(rules: list[dict[str, Any]]) -> dict[str, Any]:
    """Audit labeling rules for duplicates, empty globs, and shadowed patterns."""
    if not isinstance(rules, list):
        raise ValueError("'rules' must be a list of rule objects.")

    findings: list[dict[str, str]] = []
    seen_labels: dict[str, list[str]] = {}
    seen_glob_sets: dict[tuple[str, ...], str] = {}

    for idx, rule in enumerate(rules):
        label = str(rule.get("label", "")).strip()
        globs = [str(g).strip() for g in (rule.get("globs") or []) if str(g).strip()]
        if not label:
            findings.append({"rule": f"#{idx + 1}", "kind": "missing_label", "severity": "error", "detail": "Rule is missing 'label'."})
            continue
        if not globs:
            findings.append({"rule": label, "kind": "empty_globs", "severity": "error", "detail": f"Rule '{label}' defines no glob patterns."})
            continue

        if label in seen_labels:
            findings.append({"rule": label, "kind": "duplicate_label", "severity": "warning", "detail": f"Multiple rules emit label '{label}'."})
        seen_labels[label] = globs

        key = tuple(sorted(globs))
        if key in seen_glob_sets and seen_glob_sets[key] != label:
            findings.append(
                {
                    "rule": label,
                    "kind": "overlapping_globs",
                    "severity": "info",
                    "detail": f"Rule '{label}' shares identical globs with '{seen_glob_sets[key]}'.",
                }
            )
        seen_glob_sets[key] = label

    err_count = sum(1 for f in findings if f["severity"] == "error")
    return {
        "rule_count": len(rules),
        "valid": err_count == 0,
        "error_count": err_count,
        "finding_count": len(findings),
        "findings": findings,
    }


def build_triage_plan(
    changed_files: list[str],
    rules: list[dict[str, Any]],
    lines_changed: int = 0,
) -> dict[str, Any]:
    """Build a complete PR triage plan combining labels, risk level, and reviewers."""
    evaluated = evaluate_pr_labels(changed_files, rules, lines_changed=lines_changed)
    audit = audit_label_rules(rules)

    risk_tokens = ("security", "auth", "migration", "billing", "infra")
    has_risk_label = any(tok in lbl.lower() for lbl in evaluated["labels"] for tok in risk_tokens)
    oversized = bool(evaluated["size"] and evaluated["size"]["oversized"])
    if evaluated["high_priority"] or (has_risk_label and oversized):
        risk = "high"
    elif has_risk_label or oversized:
        risk = "medium"
    else:
        risk = "low"

    return {
        "labels": evaluated["labels"],
        "reviewers": evaluated["reviewers"],
        "size_label": evaluated["size"]["label"] if evaluated["size"] else None,
        "risk_level": risk,
        "rules_valid": audit["valid"],
        "matched_rule_count": len(evaluated["rule_hits"]),
        "rule_hits": evaluated["rule_hits"],
        "rule_audit": audit,
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "evaluate_pr_labels",
        "description": "Match changed file globs and diff size against labeling and reviewer rules.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "changed_files": {"type": "array", "items": {"type": "string"}},
                "rules": {"type": "array"},
                "lines_changed": {"type": ["integer", "null"]},
            },
            "required": ["changed_files", "rules"],
        },
    },
    {
        "name": "assign_size_label",
        "description": "Map total changed lines onto size/xs..size/xxl labels.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "lines_changed": {"type": "integer"},
                "thresholds": {"type": ["array", "null"]},
            },
            "required": ["lines_changed"],
        },
    },
    {
        "name": "audit_label_rules",
        "description": "Audit PR labeling rules for duplicates, empty globs, and overlapping patterns.",
        "inputSchema": {
            "type": "object",
            "properties": {"rules": {"type": "array"}},
            "required": ["rules"],
        },
    },
    {
        "name": "build_triage_plan",
        "description": "Produce a combined PR triage plan with labels, reviewers, size, and risk level.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "changed_files": {"type": "array", "items": {"type": "string"}},
                "rules": {"type": "array"},
                "lines_changed": {"type": "integer", "default": 0},
            },
            "required": ["changed_files", "rules"],
        },
    },
]


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")

    if name == "evaluate_pr_labels":
        return evaluate_pr_labels(
            changed_files=args["changed_files"],
            rules=args["rules"],
            lines_changed=args.get("lines_changed"),
        )
    if name == "assign_size_label":
        return assign_size_label(
            lines_changed=int(args["lines_changed"]),
            thresholds=args.get("thresholds"),
        )
    if name == "audit_label_rules":
        return audit_label_rules(rules=args["rules"])
    if name == "build_triage_plan":
        return build_triage_plan(
            changed_files=args["changed_files"],
            rules=args["rules"],
            lines_changed=int(args.get("lines_changed", 0)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool / --args."""
    parser = argparse.ArgumentParser(description="Diff-Path to PR Auto-Label & Triage Router MCP plugin")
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
