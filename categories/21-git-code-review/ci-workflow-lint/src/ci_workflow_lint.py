"""CI Pipeline YAML Pinning & Cache Auditor (ci-workflow-lint).

Pure Python 3.12 stdlib static YAML-subset auditor providing:
- Action `uses:` commit-SHA pinning verification
- Least-privilege `permissions`, timeout-minutes, and script-interpolation checks
- Concurrency `cancel-in-progress` and cache-key hygiene audits
- Combined workflow health score (0..100) and Markdown summary builder
"""

from __future__ import annotations

import argparse
import json
import re
from typing import Any

PLUGIN_ID = "superai-ci-workflow-lint"

_HEX40_RE = r"^[0-9a-fA-F]{40}$"
_USES_RE = r"^\s*(?:-\s*)?uses[:][ \t]*['\"]?([^'\"\s#]+)['\"]?"
_TIMEOUT_RE = r"^\s*timeout-minutes[:][ \t]*(\d+)"
_PERM_WRITE_ALL_RE = r"^\s*permissions[:][ \t]*write-all\b"
_INTERP_RE = r"\$\{\{\s*(?:github\.event\.pull_request\.title|github\.event\.issue\.title|github\.event\.comment\.body|github\.head_ref)\s*\}\}"


def _require_yaml(workflow_yaml: str) -> list[str]:
    if not isinstance(workflow_yaml, str) or not workflow_yaml.strip():
        raise ValueError("'workflow_yaml' must be a non-empty YAML string.")
    return workflow_yaml.replace("\r\n", "\n").split("\n")


def audit_action_pinning(workflow_yaml: str) -> dict[str, Any]:
    """Check all `uses:` action references for immutable 40-char hex SHA pinning."""
    lines = _require_yaml(workflow_yaml)
    actions: list[dict[str, Any]] = []
    unpinned: list[dict[str, Any]] = []

    for line_no, raw in enumerate(lines, start=1):
        stripped = raw.strip()
        if stripped.startswith("#"):
            continue
        m = re.match(_USES_RE, raw)
        if not m:
            continue
        ref_full = m.group(1)
        if ref_full.startswith("./"):
            actions.append({"line": line_no, "action": ref_full, "ref": "local", "pinned": True})
            continue
        if "@" not in ref_full:
            rec = {"line": line_no, "action": ref_full, "ref": "", "pinned": False}
            actions.append(rec)
            unpinned.append(rec)
            continue
        act_name, ref = ref_full.rsplit("@", 1)
        is_sha = bool(re.fullmatch(_HEX40_RE, ref))
        rec = {"line": line_no, "action": act_name, "ref": ref, "pinned": is_sha}
        actions.append(rec)
        if not is_sha:
            unpinned.append(rec)

    total = len(actions)
    pinned_count = total - len(unpinned)
    pct = round((pinned_count / total) * 100.0, 1) if total else 100.0
    return {
        "total_actions": total,
        "pinned_count": pinned_count,
        "unpinned_count": len(unpinned),
        "pinning_pct": pct,
        "all_pinned": len(unpinned) == 0,
        "unpinned": unpinned,
        "actions": actions,
    }


def audit_workflow_security(workflow_yaml: str) -> dict[str, Any]:
    """Audit least-privilege permissions, timeouts, triggers, and unsafe interpolations."""
    lines = _require_yaml(workflow_yaml)
    findings: list[dict[str, Any]] = []

    has_permissions = any(re.match(r"^\s*permissions[:]", ln) for ln in lines)
    if not has_permissions:
        findings.append(
            {
                "rule": "missing_permissions",
                "severity": "warning",
                "line": 1,
                "detail": "Workflow omits top-level `permissions:` block; defaults may be overbroad.",
            }
        )

    has_timeout = any(re.match(_TIMEOUT_RE, ln) for ln in lines)
    if not has_timeout:
        findings.append(
            {
                "rule": "missing_timeout",
                "severity": "warning",
                "line": 1,
                "detail": "No `timeout-minutes:` specified; hung jobs can consume runner minutes.",
            }
        )

    for line_no, raw in enumerate(lines, start=1):
        if raw.strip().startswith("#"):
            continue
        if re.match(_PERM_WRITE_ALL_RE, raw):
            findings.append(
                {
                    "rule": "write_all_permissions",
                    "severity": "error",
                    "line": line_no,
                    "detail": "`permissions: write-all` grants excessive write scopes.",
                }
            )
        if re.search(r"\bpull_request_target\b", raw):
            findings.append(
                {
                    "rule": "pull_request_target_trigger",
                    "severity": "warning",
                    "line": line_no,
                    "detail": "`pull_request_target` runs with elevated secrets; avoid checking out untrusted forks.",
                }
            )
        if re.search(_INTERP_RE, raw):
            findings.append(
                {
                    "rule": "untrusted_expression_interpolation",
                    "severity": "error",
                    "line": line_no,
                    "detail": "Untrusted event field interpolated directly; pass via environment variable instead.",
                }
            )

    err_count = sum(1 for f in findings if f["severity"] == "error")
    warn_count = sum(1 for f in findings if f["severity"] == "warning")
    return {
        "has_permissions": has_permissions,
        "has_timeout": has_timeout,
        "error_count": err_count,
        "warning_count": warn_count,
        "passed": err_count == 0,
        "findings": findings,
    }


def audit_cache_and_concurrency(workflow_yaml: str) -> dict[str, Any]:
    """Check concurrency cancellation settings and dependency cache configuration."""
    lines = _require_yaml(workflow_yaml)
    joined = "\n".join(lines)
    findings: list[dict[str, str]] = []

    has_concurrency = bool(re.search(r"^\s*concurrency[:]", joined, flags=re.MULTILINE))
    has_cancel = bool(re.search(r"^\s*cancel-in-progress[:][ \t]*true\b", joined, flags=re.MULTILINE))
    if not has_concurrency:
        findings.append(
            {
                "rule": "missing_concurrency",
                "severity": "info",
                "detail": "Add a `concurrency:` group to avoid redundant parallel workflow runs.",
            }
        )
    elif not has_cancel:
        findings.append(
            {
                "rule": "missing_cancel_in_progress",
                "severity": "info",
                "detail": "Set `cancel-in-progress: true` inside `concurrency:` for feature branches.",
            }
        )

    uses_cache_action = bool(re.search(r"cache@", joined))
    uses_setup_cache = bool(re.search(r"^\s*cache[:][ \t]*['\"]?(?:pip|npm|pnpm|yarn|poetry|go)", joined, flags=re.MULTILINE))
    has_hash_files = "hashFiles(" in joined

    if uses_cache_action and not has_hash_files:
        findings.append(
            {
                "rule": "static_cache_key",
                "severity": "warning",
                "detail": "Cache action lacks `hashFiles(...)` lockfile hash in key; cache may go stale.",
            }
        )

    if not uses_cache_action and not uses_setup_cache:
        findings.append(
            {
                "rule": "no_dependency_cache",
                "severity": "info",
                "detail": "No dependency caching directive detected in workflow.",
            }
        )

    return {
        "has_concurrency": has_concurrency,
        "has_cancel_in_progress": has_cancel,
        "has_dependency_cache": uses_cache_action or uses_setup_cache,
        "uses_hash_files_key": has_hash_files,
        "finding_count": len(findings),
        "findings": findings,
    }


def evaluate_ci_workflow(workflow_yaml: str, filename: str = "ci.yml") -> dict[str, Any]:
    """Run pinning, security, and cache/concurrency audits with a 0..100 score."""
    pin = audit_action_pinning(workflow_yaml)
    sec = audit_workflow_security(workflow_yaml)
    cache = audit_cache_and_concurrency(workflow_yaml)

    score = 100
    score -= min(30, pin["unpinned_count"] * 10)
    score -= sec["error_count"] * 25
    score -= sec["warning_count"] * 10
    score -= sum(10 if f["severity"] == "warning" else 5 for f in cache["findings"])
    score = max(0, score)

    passed = sec["error_count"] == 0 and score >= 60
    lines = [
        f"## CI Workflow Audit: `{filename}` — `{'PASS' if passed else 'FAIL'}`",
        "",
        f"- **Score**: `{score}/100` | **Action Pinning**: `{pin['pinning_pct']}%` ({pin['pinned_count']}/{pin['total_actions']})",
        f"- **Security Errors**: {sec['error_count']} | **Warnings**: {sec['warning_count']}",
        f"- **Concurrency Cancel**: `{cache['has_cancel_in_progress']}` | **Caching**: `{cache['has_dependency_cache']}`",
    ]
    if pin["unpinned"]:
        lines.extend(["", "### Unpinned Actions"])
        for act in pin["unpinned"]:
            lines.append(f"- L{act['line']}: `{act['action']}@{act['ref']}`")
    if sec["findings"]:
        lines.extend(["", "### Security Findings"])
        for f in sec["findings"]:
            lines.append(f"- [{f['severity'].upper()}] L{f['line']} (`{f['rule']}`): {f['detail']}")

    return {
        "filename": filename,
        "passed": passed,
        "score": score,
        "pinning": pin,
        "security": sec,
        "cache_concurrency": cache,
        "markdown": "\n".join(lines) + "\n",
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_action_pinning",
        "description": "Verify `uses:` references are pinned to immutable 40-char commit SHAs.",
        "inputSchema": {
            "type": "object",
            "properties": {"workflow_yaml": {"type": "string"}},
            "required": ["workflow_yaml"],
        },
    },
    {
        "name": "audit_workflow_security",
        "description": "Audit permissions, timeout-minutes, trigger safety, and untrusted interpolations.",
        "inputSchema": {
            "type": "object",
            "properties": {"workflow_yaml": {"type": "string"}},
            "required": ["workflow_yaml"],
        },
    },
    {
        "name": "audit_cache_and_concurrency",
        "description": "Check concurrency cancellation and dependency cache key hygiene.",
        "inputSchema": {
            "type": "object",
            "properties": {"workflow_yaml": {"type": "string"}},
            "required": ["workflow_yaml"],
        },
    },
    {
        "name": "evaluate_ci_workflow",
        "description": "Run pinning, security, and cache/concurrency audits with score and Markdown report.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "workflow_yaml": {"type": "string"},
                "filename": {"type": "string", "default": "ci.yml"},
            },
            "required": ["workflow_yaml"],
        },
    },
]


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")

    if name == "audit_action_pinning":
        return audit_action_pinning(workflow_yaml=args["workflow_yaml"])
    if name == "audit_workflow_security":
        return audit_workflow_security(workflow_yaml=args["workflow_yaml"])
    if name == "audit_cache_and_concurrency":
        return audit_cache_and_concurrency(workflow_yaml=args["workflow_yaml"])
    if name == "evaluate_ci_workflow":
        return evaluate_ci_workflow(
            workflow_yaml=args["workflow_yaml"],
            filename=str(args.get("filename", "ci.yml")),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool / --args."""
    parser = argparse.ArgumentParser(description="CI Pipeline YAML Pinning & Cache Auditor MCP plugin")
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
