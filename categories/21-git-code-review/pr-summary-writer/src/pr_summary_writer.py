"""Diff-to-PR-description synthesizer, risk estimator, and test-plan generator.

Pure Python 3.12 standard library implementation suitable for MCP hosting.
Zero network calls, zero external dependencies.
"""

from __future__ import annotations

import argparse
from collections import defaultdict
import json
import re
from typing import Any

PLUGIN_ID = "superai-pr-summary-writer"

DIFF_HEADER_RE = re.compile(r"^diff --git a/(.+?) b/(.+?)$")
SYMBOL_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("function", re.compile(r"^\s*(?:async\s+)?def\s+([A-Za-z_][A-Za-z0-9_]*)\s*\(")),
    ("class", re.compile(r"^\s*class\s+([A-Za-z_][A-Za-z0-9_]*)\s*[:(]")),
    ("function", re.compile(r"^\s*(?:export\s+)?(?:async\s+)?function\s+([A-Za-z_$][A-Za-z0-9_$]*)\s*\(")),
    ("symbol", re.compile(r"^\s*export\s+(?:const|let|class|interface|type)\s+([A-Za-z_$][A-Za-z0-9_$]*)")),
    ("function", re.compile(r"^\s*func\s+(?:\([^)]+\)\s*)?([A-Za-z_][A-Za-z0-9_]*)\s*\(")),
    ("type", re.compile(r"^\s*(?:pub\s+)?(?:struct|enum|trait|fn)\s+([A-Za-z_][A-Za-z0-9_]*)")),
    ("heading", re.compile(r"^#{1,3}\s+(.+?)\s*$")),
)

LAYER_KEYWORDS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("auth-security", re.compile(r"(?:^|/)(?:auth|security|rbac|perm|token|crypto)", re.IGNORECASE)),
    ("database-schema", re.compile(r"(?:^|/)(?:migrations?|schema|sql|db|database|models?)", re.IGNORECASE)),
    ("api-interface", re.compile(r"(?:^|/)(?:api|routes?|controllers?|handlers?|endpoints?|graphql|rpc)", re.IGNORECASE)),
    ("infra-config", re.compile(r"(?:^|/)(?:infra|deploy|helm|terraform|k8s|docker|ci|workflows?)|\.ya?ml$|\.toml$|\.json$", re.IGNORECASE)),
    ("ui-frontend", re.compile(r"(?:^|/)(?:ui|web|frontend|components?|pages?|views?)|\.(?:tsx|jsx|css|scss|vue)$", re.IGNORECASE)),
    ("tests", re.compile(r"(?:^|/)(?:tests?|__tests__|spec)/|(?:^|/)test_[^/]+\.py$|_test\.(?:py|go)$|\.spec\.(?:js|ts|tsx)$", re.IGNORECASE)),
    ("docs", re.compile(r"(?:^|/)docs?/|\.md$|\.rst$", re.IGNORECASE)),
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "extract_diff_symbols",
        "description": "Parse a unified Git diff to extract changed modules, file statuses, churn, and symbols.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "diff": {"type": "string", "description": "Unified git diff text."},
            },
            "required": ["diff"],
        },
    },
    {
        "name": "estimate_change_risk",
        "description": "Estimate PR risk score, risk level, blast radius layers, and rationale from a unified diff.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "diff": {"type": "string", "description": "Unified git diff text."},
            },
            "required": ["diff"],
        },
    },
    {
        "name": "generate_pr_description",
        "description": "Synthesize a structured Markdown PR description with checklist and test plan.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "diff": {"type": "string", "description": "Unified git diff text."},
                "title": {"type": "string", "default": ""},
                "context": {"type": "string", "default": ""},
                "issue_refs": {"type": "array", "items": {"type": "string"}, "default": []},
            },
            "required": ["diff"],
        },
    },
]


def _module_of(path: str) -> str:
    norm = path.replace("\\", "/").lstrip("./")
    if "/" not in norm:
        return "(root)"
    return norm.rsplit("/", 1)[0]


def _detect_layers(path: str) -> list[str]:
    norm = path.replace("\\", "/")
    matched = [name for name, pat in LAYER_KEYWORDS if pat.search(norm)]
    return matched or ["core-logic"]


def extract_diff_symbols(diff: str) -> dict[str, Any]:
    """Extract changed files, modules, and added/removed symbols from unified diff."""
    if not isinstance(diff, str):
        raise ValueError("diff must be a string")

    files: list[dict[str, Any]] = []
    cur: dict[str, Any] | None = None
    in_hunk = False

    def _flush() -> None:
        if cur is not None:
            cur["symbols_added"] = sorted(set(cur["symbols_added"]))
            cur["symbols_removed"] = sorted(set(cur["symbols_removed"]))
            files.append(cur)

    for raw in diff.splitlines():
        m = DIFF_HEADER_RE.match(raw)
        if m:
            _flush()
            new_path = m.group(2)
            cur = {
                "path": new_path,
                "module": _module_of(new_path),
                "status": "modified",
                "additions": 0,
                "deletions": 0,
                "layers": _detect_layers(new_path),
                "symbols_added": [],
                "symbols_removed": [],
            }
            in_hunk = False
            continue
        if cur is None:
            continue
        if raw.startswith("new file mode"):
            cur["status"] = "added"
        elif raw.startswith("deleted file mode"):
            cur["status"] = "deleted"
        elif raw.startswith("rename from "):
            cur["status"] = "renamed"
        elif raw.startswith("@@ "):
            in_hunk = True
        elif in_hunk and raw.startswith("+") and not raw.startswith("+++"):
            cur["additions"] += 1
            text = raw[1:]
            for kind, pat in SYMBOL_PATTERNS:
                sm = pat.match(text)
                if sm:
                    cur["symbols_added"].append(f"{kind}:{sm.group(1)}")
                    break
        elif in_hunk and raw.startswith("-") and not raw.startswith("---"):
            cur["deletions"] += 1
            text = raw[1:]
            for kind, pat in SYMBOL_PATTERNS:
                sm = pat.match(text)
                if sm:
                    cur["symbols_removed"].append(f"{kind}:{sm.group(1)}")
                    break

    _flush()

    modules: dict[str, dict[str, Any]] = defaultdict(lambda: {"files": 0, "additions": 0, "deletions": 0, "symbols": []})
    for f in files:
        mod = modules[f["module"]]
        mod["files"] += 1
        mod["additions"] += f["additions"]
        mod["deletions"] += f["deletions"]
        mod["symbols"].extend(f["symbols_added"])
    for mod in modules.values():
        mod["symbols"] = sorted(set(mod["symbols"]))

    return {
        "files": files,
        "modules": {k: modules[k] for k in sorted(modules.keys())},
        "stats": {
            "files_changed": len(files),
            "modules_changed": len(modules),
            "additions": sum(f["additions"] for f in files),
            "deletions": sum(f["deletions"] for f in files),
        },
    }


def estimate_change_risk(diff: str) -> dict[str, Any]:
    """Estimate PR risk score (0..100), risk level, and blast radius."""
    extracted = extract_diff_symbols(diff)
    files = extracted["files"]
    stats = extracted["stats"]
    churn = stats["additions"] + stats["deletions"]

    all_layers: set[str] = set()
    code_files = 0
    test_files = 0
    deleted_files = 0
    for f in files:
        all_layers.update(f["layers"])
        if "tests" in f["layers"]:
            test_files += 1
        elif "docs" not in f["layers"]:
            code_files += 1
        if f["status"] == "deleted":
            deleted_files += 1

    score = 0
    reasons: list[str] = []

    if churn >= 500:
        score += 30
        reasons.append(f"High line churn ({churn} lines changed).")
    elif churn >= 200:
        score += 18
        reasons.append(f"Moderate line churn ({churn} lines changed).")
    elif churn >= 50:
        score += 8

    if stats["modules_changed"] >= 4:
        score += 18
        reasons.append(f"Spans {stats['modules_changed']} modules, increasing integration surface.")
    elif stats["modules_changed"] >= 2:
        score += 8

    if "auth-security" in all_layers:
        score += 22
        reasons.append("Touches authentication/security layer.")
    if "database-schema" in all_layers:
        score += 20
        reasons.append("Touches database/schema layer.")
    if "infra-config" in all_layers:
        score += 14
        reasons.append("Modifies infrastructure or configuration files.")
    if "api-interface" in all_layers:
        score += 10
        reasons.append("Changes API/interface surface.")
    if deleted_files > 0:
        score += 8
        reasons.append(f"Deletes {deleted_files} file(s).")
    if code_files > 0 and test_files == 0:
        score += 12
        reasons.append("Code changed without accompanying test file changes.")

    if code_files == 0 and test_files == 0 and all_layers == {"docs"}:
        score = min(score, 10)
        reasons = ["Documentation-only change with minimal runtime risk."]

    score = max(0, min(100, score))
    if score >= 70:
        level = "critical"
    elif score >= 45:
        level = "high"
    elif score >= 20:
        level = "medium"
    else:
        level = "low"

    return {
        "risk_score": score,
        "risk_level": level,
        "blast_radius": {
            "files_changed": stats["files_changed"],
            "modules_changed": stats["modules_changed"],
            "layers": sorted(all_layers),
            "churn": churn,
            "code_files": code_files,
            "test_files": test_files,
        },
        "reasons": reasons or ["Small, isolated change with low blast radius."],
    }


def generate_pr_description(
    diff: str,
    title: str = "",
    context: str = "",
    issue_refs: list[str] | None = None,
) -> dict[str, Any]:
    """Synthesize a full Markdown PR description from a unified diff."""
    extracted = extract_diff_symbols(diff)
    risk = estimate_change_risk(diff)
    stats = extracted["stats"]
    layers = risk["blast_radius"]["layers"]

    heading = title.strip() or f"Update {stats['files_changed']} file(s) across {stats['modules_changed']} module(s)"
    lines = [f"# {heading}", "", "## Summary"]
    if context.strip():
        lines.append(context.strip())
    else:
        lines.append(
            f"Changes **{stats['files_changed']}** file(s) across **{stats['modules_changed']}** module(s) "
            f"(+{stats['additions']} / -{stats['deletions']})."
        )
    if issue_refs:
        refs = ", ".join(str(r).strip() for r in issue_refs if str(r).strip())
        if refs:
            lines.extend(["", f"**Related Issues**: {refs}"])

    lines.extend(["", "## Changes by Module"])
    for mod_name, info in extracted["modules"].items():
        lines.append(f"- `{mod_name}` — {info['files']} file(s), +{info['additions']} / -{info['deletions']}")

    all_symbols_added = sorted({s for f in extracted["files"] for s in f["symbols_added"]})
    all_symbols_removed = sorted({s for f in extracted["files"] for s in f["symbols_removed"]})
    if all_symbols_added or all_symbols_removed:
        lines.extend(["", "## Changed Symbols"])
        if all_symbols_added:
            lines.append(f"- **Added/Updated**: {', '.join(f'`{s}`' for s in all_symbols_added[:20])}")
        if all_symbols_removed:
            lines.append(f"- **Removed/Replaced**: {', '.join(f'`{s}`' for s in all_symbols_removed[:20])}")

    lines.extend([
        "",
        "## Risk & Blast Radius",
        f"- **Risk Level**: `{risk['risk_level'].upper()}` (score: {risk['risk_score']}/100)",
        f"- **Layers**: {', '.join(f'`{ly}`' for ly in layers) if layers else '`none`'}",
    ])
    for reason in risk["reasons"]:
        lines.append(f"- {reason}")

    checklist = [
        "[ ] Code follows repository style and type conventions",
        "[ ] Edge cases and error paths are handled explicitly",
    ]
    if "auth-security" in layers:
        checklist.append("[ ] Security & authorization implications reviewed")
    if "database-schema" in layers:
        checklist.append("[ ] Migration rollback & backward compatibility verified")
    if "api-interface" in layers:
        checklist.append("[ ] API contract compatibility documented")
    if "docs" not in layers:
        checklist.append("[ ] Documentation updated if behavior changed")

    test_plan = [
        "[ ] Run unit tests covering modified modules",
    ]
    if risk["blast_radius"]["test_files"] > 0:
        test_plan.append("[ ] Confirm newly added/updated tests pass in CI")
    else:
        test_plan.append("[ ] Add or verify regression tests for modified paths")
    if "api-interface" in layers:
        test_plan.append("[ ] Exercise affected API endpoints with valid and invalid payloads")
    if "ui-frontend" in layers:
        test_plan.append("[ ] Smoke-test UI rendering across primary viewport sizes")

    lines.extend(["", "## Reviewer Checklist", *[f"- {item}" for item in checklist]])
    lines.extend(["", "## Test Plan", *[f"- {item}" for item in test_plan]])

    return {
        "title": heading,
        "stats": stats,
        "risk": risk,
        "checklist": checklist,
        "test_plan": test_plan,
        "markdown": "\n".join(lines).strip(),
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments if isinstance(arguments, dict) else {}
    try:
        if tool_name == "extract_diff_symbols":
            if "diff" not in args:
                return {"ok": False, "error": "Missing required argument: diff"}
            return {"ok": True, "result": extract_diff_symbols(args["diff"])}
        if tool_name == "estimate_change_risk":
            if "diff" not in args:
                return {"ok": False, "error": "Missing required argument: diff"}
            return {"ok": True, "result": estimate_change_risk(args["diff"])}
        if tool_name == "generate_pr_description":
            if "diff" not in args:
                return {"ok": False, "error": "Missing required argument: diff"}
            return {
                "ok": True,
                "result": generate_pr_description(
                    diff=args["diff"],
                    title=str(args.get("title", "")),
                    context=str(args.get("context", "")),
                    issue_refs=args.get("issue_refs"),
                ),
            }
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except (TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Diff-to-PR description synthesizer")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP TOOL_SPEC JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, indent=2, ensure_ascii=False))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    if not isinstance(parsed_args, dict):
        print(json.dumps({"ok": False, "error": "--args must be a JSON object"}))
        return 2
    resp = handle_tool(ns.tool, parsed_args)
    print(json.dumps(resp, indent=2, ensure_ascii=False))
    return 0 if resp.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
