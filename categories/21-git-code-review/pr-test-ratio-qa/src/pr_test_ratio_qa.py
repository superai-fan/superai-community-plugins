"""PR source-vs-test churn ratio calculator and gate evaluator (pure stdlib)."""

from __future__ import annotations

import argparse
import fnmatch
import json
import sys
from collections import defaultdict
from typing import Any

PLUGIN_ID = "superai-pr-test-ratio-qa"

DEFAULT_EXEMPT_PATTERNS = [
    "*.md",
    "*.rst",
    "*.txt",
    "*.json",
    "*.yaml",
    "*.yml",
    "*.toml",
    "*.ini",
    "*.cfg",
    "*.lock",
    "docs/*",
    "*.svg",
    "*.png",
    "*.jpg",
    "LICENSE",
    "NOTICE",
]

TEST_EXTENSIONS = (".py", ".ts", ".tsx", ".js", ".jsx", ".go", ".rs", ".java", ".kt")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_test_ratio",
        "description": "Compute source, test, and exempt churn counts plus test-to-source ratio from diff_text or files.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "diff_text": {"type": "string"},
                "files": {"type": "array", "items": {"type": "object"}},
                "exempt_patterns": {"type": "array", "items": {"type": "string"}},
            },
        },
    },
    {
        "name": "breakdown_module_ratios",
        "description": "Compute source-vs-test churn ratios grouped by module.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "diff_text": {"type": "string"},
                "files": {"type": "array", "items": {"type": "object"}},
                "exempt_patterns": {"type": "array", "items": {"type": "string"}},
            },
        },
    },
    {
        "name": "evaluate_test_gate",
        "description": "Evaluate PR source-vs-test churn against minimum ratio and large-untested-PR thresholds.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "diff_text": {"type": "string"},
                "files": {"type": "array", "items": {"type": "object"}},
                "min_ratio": {"type": "number"},
                "min_src_lines_for_gate": {"type": "integer"},
                "exempt_patterns": {"type": "array", "items": {"type": "string"}},
            },
        },
    },
    {
        "name": "render_ratio_report",
        "description": "Render a Markdown PR test-ratio and gate verdict report.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "diff_text": {"type": "string"},
                "files": {"type": "array", "items": {"type": "object"}},
                "min_ratio": {"type": "number"},
                "min_src_lines_for_gate": {"type": "integer"},
                "pr_label": {"type": "string"},
            },
        },
    },
]


def _parse_diff(diff_text: str) -> list[dict[str, Any]]:
    if not isinstance(diff_text, str):
        raise ValueError("'diff_text' must be a string.")
    items: list[dict[str, Any]] = []
    cur: dict[str, Any] | None = None
    for line in diff_text.splitlines():
        if line.startswith("diff --git "):
            if cur is not None:
                items.append(cur)
            parts = line.split()
            path = parts[-1][2:] if len(parts) >= 4 and parts[-1].startswith("b/") else (parts[-1] if parts else "unknown")
            cur = {"path": path, "additions": 0, "deletions": 0}
        elif cur is not None:
            if line.startswith("+++ "):
                target = line[4:].strip()
                if target != "/dev/null":
                    cur["path"] = target[2:] if target.startswith("b/") else target
            elif line.startswith("+") and not line.startswith("+++"):
                cur["additions"] += 1
            elif line.startswith("-") and not line.startswith("---"):
                cur["deletions"] += 1
    if cur is not None:
        items.append(cur)
    return items


def _normalize_entries(diff_text: str | None = None, files: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    if diff_text and diff_text.strip():
        return _parse_diff(diff_text)
    if files is None:
        return []
    if not isinstance(files, list):
        raise ValueError("'files' must be a list of file-change objects.")
    out: list[dict[str, Any]] = []
    for raw in files:
        if not isinstance(raw, dict):
            raise ValueError("Each file entry must be a JSON object.")
        path = str(raw.get("path", "")).strip().replace("\\", "/").lstrip("/")
        if not path:
            raise ValueError("Each file entry requires a non-empty 'path'.")
        out.append(
            {
                "path": path,
                "additions": max(0, int(raw.get("additions", 0))),
                "deletions": max(0, int(raw.get("deletions", 0))),
            }
        )
    return out


def _classify_path(path: str, exempt_patterns: list[str]) -> str:
    low = path.lower()
    base = low.rsplit("/", 1)[-1]
    if (
        low.startswith(("tests/", "test/", "spec/", "__tests__/"))
        or "/tests/" in f"/{low}"
        or "/__tests__/" in f"/{low}"
        or base.startswith("test_")
        or base.endswith(("_test.py", ".test.ts", ".spec.ts", ".test.js", ".spec.js", "_test.go"))
    ):
        return "test"
    for pat in exempt_patterns:
        plat = pat.lower()
        if fnmatch.fnmatchcase(low, plat) or fnmatch.fnmatchcase(base, plat):
            return "exempt"
    if not low.endswith(TEST_EXTENSIONS) and ("." in base):
        return "exempt"
    return "source"


def _module_name(path: str) -> str:
    low = path.replace("\\", "/").lstrip("/")
    parts = low.split("/")
    if parts[0] in {"tests", "test", "spec", "__tests__"}:
        if len(parts) >= 2:
            stem = parts[-1]
            if stem.startswith("test_") and stem.endswith(".py"):
                return stem[5:-3]
            return parts[1].rsplit(".", 1)[0]
        return "root"
    if parts[0] in {"src", "lib", "pkg", "packages", "apps"} and len(parts) >= 2:
        tail = parts[1]
        if len(parts) >= 3:
            return tail
        return tail.rsplit(".", 1)[0]
    return parts[0].rsplit(".", 1)[0]


def compute_test_ratio(
    diff_text: str | None = None,
    files: list[dict[str, Any]] | None = None,
    exempt_patterns: list[str] | None = None,
) -> dict[str, Any]:
    """Classify changed files and compute overall test-to-source churn ratio."""
    patterns = list(exempt_patterns) if exempt_patterns is not None else list(DEFAULT_EXEMPT_PATTERNS)
    entries = _normalize_entries(diff_text=diff_text, files=files)
    src_lines = 0
    test_lines = 0
    exempt_lines = 0
    classified: list[dict[str, Any]] = []

    for entry in entries:
        bucket = _classify_path(entry["path"], patterns)
        churn = entry["additions"] + entry["deletions"]
        if bucket == "source":
            src_lines += churn
        elif bucket == "test":
            test_lines += churn
        else:
            exempt_lines += churn
        classified.append({**entry, "churn": churn, "bucket": bucket, "module": _module_name(entry["path"])})

    ratio = round(test_lines / src_lines, 2) if src_lines > 0 else (1.0 if test_lines > 0 else 0.0)
    return {
        "file_count": len(classified),
        "source_file_count": sum(1 for c in classified if c["bucket"] == "source"),
        "test_file_count": sum(1 for c in classified if c["bucket"] == "test"),
        "exempt_file_count": sum(1 for c in classified if c["bucket"] == "exempt"),
        "source_lines": src_lines,
        "test_lines": test_lines,
        "exempt_lines": exempt_lines,
        "test_to_source_ratio": ratio,
        "files": classified,
    }


def breakdown_module_ratios(
    diff_text: str | None = None,
    files: list[dict[str, Any]] | None = None,
    exempt_patterns: list[str] | None = None,
) -> dict[str, Any]:
    """Group source and test churn by inferred module name."""
    summary = compute_test_ratio(diff_text=diff_text, files=files, exempt_patterns=exempt_patterns)
    mods: dict[str, dict[str, int]] = defaultdict(lambda: {"source_lines": 0, "test_lines": 0, "source_files": 0, "test_files": 0})
    for entry in summary["files"]:
        if entry["bucket"] == "exempt":
            continue
        rec = mods[entry["module"]]
        if entry["bucket"] == "source":
            rec["source_lines"] += entry["churn"]
            rec["source_files"] += 1
        elif entry["bucket"] == "test":
            rec["test_lines"] += entry["churn"]
            rec["test_files"] += 1

    rows: list[dict[str, Any]] = []
    for mod, rec in mods.items():
        s_lines = rec["source_lines"]
        t_lines = rec["test_lines"]
        ratio = round(t_lines / s_lines, 2) if s_lines > 0 else (1.0 if t_lines > 0 else 0.0)
        untested = s_lines > 0 and t_lines == 0
        rows.append(
            {
                "module": mod,
                "source_lines": s_lines,
                "test_lines": t_lines,
                "source_files": rec["source_files"],
                "test_files": rec["test_files"],
                "ratio": ratio,
                "untested": untested,
            }
        )
    rows.sort(key=lambda r: (not r["untested"], -r["source_lines"], r["module"]))
    return {
        "module_count": len(rows),
        "untested_module_count": sum(1 for r in rows if r["untested"]),
        "overall_ratio": summary["test_to_source_ratio"],
        "modules": rows,
    }


def evaluate_test_gate(
    diff_text: str | None = None,
    files: list[dict[str, Any]] | None = None,
    min_ratio: float = 0.4,
    min_src_lines_for_gate: int = 30,
    exempt_patterns: list[str] | None = None,
) -> dict[str, Any]:
    """Enforce PR test-ratio gate policies with small-PR and config exemptions."""
    req_ratio = max(0.0, float(min_ratio))
    gate_floor = max(0, int(min_src_lines_for_gate))
    summary = compute_test_ratio(diff_text=diff_text, files=files, exempt_patterns=exempt_patterns)
    mod_bd = breakdown_module_ratios(diff_text=diff_text, files=files, exempt_patterns=exempt_patterns)

    exempt_reason: str | None = None
    if summary["source_lines"] == 0:
        passed = True
        status = "exempt"
        exempt_reason = "No non-exempt source code changed."
    elif summary["source_lines"] < gate_floor:
        passed = True
        status = "exempt"
        exempt_reason = f"Source churn ({summary['source_lines']} lines) below gate floor ({gate_floor})."
    elif summary["test_to_source_ratio"] >= req_ratio:
        passed = True
        status = "pass"
    else:
        passed = False
        status = "fail"

    untested_mods = [m["module"] for m in mod_bd["modules"] if m["untested"]]
    return {
        "status": status,
        "passed": passed,
        "source_lines": summary["source_lines"],
        "test_lines": summary["test_lines"],
        "exempt_lines": summary["exempt_lines"],
        "test_to_source_ratio": summary["test_to_source_ratio"],
        "required_ratio": req_ratio,
        "gate_floor_lines": gate_floor,
        "exempt_reason": exempt_reason,
        "untested_modules": untested_mods,
    }


def render_ratio_report(
    diff_text: str | None = None,
    files: list[dict[str, Any]] | None = None,
    min_ratio: float = 0.4,
    min_src_lines_for_gate: int = 30,
    pr_label: str = "Pull Request",
) -> dict[str, Any]:
    """Render a Markdown PR test-ratio and gate report."""
    gate = evaluate_test_gate(
        diff_text=diff_text,
        files=files,
        min_ratio=min_ratio,
        min_src_lines_for_gate=min_src_lines_for_gate,
    )
    mod_bd = breakdown_module_ratios(diff_text=diff_text, files=files)
    lines = [
        f"# Test Ratio Gate: {pr_label}",
        "",
        f"- Gate verdict: **{gate['status'].upper()}** (ratio=**{gate['test_to_source_ratio']}**, required>=**{gate['required_ratio']}**)",
        f"- Lines changed: source=**{gate['source_lines']}**, test=**{gate['test_lines']}**, exempt=**{gate['exempt_lines']}**",
    ]
    if gate["exempt_reason"]:
        lines.append(f"- Note: {gate['exempt_reason']}")
    lines.append("")
    if mod_bd["modules"]:
        lines.append("## Module Breakdown / 模块测代比")
        lines.append("")
        lines.append("| Module | Source Lines | Test Lines | Ratio | Status |")
        lines.append("| --- | ---: | ---: | ---: | --- |")
        for row in mod_bd["modules"]:
            st = "untested" if row["untested"] else "covered"
            lines.append(f"| `{row['module']}` | {row['source_lines']} | {row['test_lines']} | {row['ratio']} | {st} |")

    return {
        "pr_label": pr_label,
        "status": gate["status"],
        "passed": gate["passed"],
        "test_to_source_ratio": gate["test_to_source_ratio"],
        "markdown": "\n".join(lines).rstrip() + "\n",
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations for pr-test-ratio-qa."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "compute_test_ratio":
        return compute_test_ratio(
            diff_text=args.get("diff_text"),
            files=args.get("files"),
            exempt_patterns=args.get("exempt_patterns"),
        )
    if name == "breakdown_module_ratios":
        return breakdown_module_ratios(
            diff_text=args.get("diff_text"),
            files=args.get("files"),
            exempt_patterns=args.get("exempt_patterns"),
        )
    if name == "evaluate_test_gate":
        return evaluate_test_gate(
            diff_text=args.get("diff_text"),
            files=args.get("files"),
            min_ratio=float(args.get("min_ratio", 0.4)),
            min_src_lines_for_gate=int(args.get("min_src_lines_for_gate", 30)),
            exempt_patterns=args.get("exempt_patterns"),
        )
    if name == "render_ratio_report":
        return render_ratio_report(
            diff_text=args.get("diff_text"),
            files=args.get("files"),
            min_ratio=float(args.get("min_ratio", 0.4)),
            min_src_lines_for_gate=int(args.get("min_src_lines_for_gate", 30)),
            pr_label=str(args.get("pr_label", "Pull Request")),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog="pr_test_ratio_qa", description="PR test-ratio gate CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specifications as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for --tool")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>.")
    try:
        parsed_args = json.loads(ns.args)
        result = handle_tool_call(ns.tool, parsed_args)
    except (ValueError, json.JSONDecodeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
