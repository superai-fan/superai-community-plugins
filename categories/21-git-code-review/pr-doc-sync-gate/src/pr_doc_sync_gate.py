"""Code-change to documentation-update sync gate evaluator (pure stdlib)."""

from __future__ import annotations

import argparse
import fnmatch
import json
import sys
from typing import Any

PLUGIN_ID = "superai-pr-doc-sync-gate"

DEFAULT_RULES: list[dict[str, Any]] = [
    {
        "id": "public_api",
        "code_patterns": ["src/api/*", "api/*", "openapi.*", "schema/*", "schemas/*"],
        "doc_patterns": ["docs/api*", "docs/reference/*", "README.md", "CHANGELOG.md"],
        "severity": "high",
        "label": "Public API / Schema change",
    },
    {
        "id": "cli_interface",
        "code_patterns": ["src/cli/*", "cli/*", "cmd/*"],
        "doc_patterns": ["docs/cli*", "README.md"],
        "severity": "medium",
        "label": "CLI interface change",
    },
    {
        "id": "config_contract",
        "code_patterns": ["config/*", "settings.*", "*.schema.json"],
        "doc_patterns": ["docs/config*", "README.md"],
        "severity": "medium",
        "label": "Configuration contract change",
    },
    {
        "id": "security_module",
        "code_patterns": ["src/auth/*", "auth/*", "security/*"],
        "doc_patterns": ["SECURITY.md", "docs/security*"],
        "severity": "high",
        "label": "Security/auth module change",
    },
]

DEFAULT_EXEMPT_LABELS = ["no-docs-needed", "docs-skip", "internal-refactor", "chore"]

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "resolve_required_docs",
        "description": "Map changed repository paths to required documentation and changelog update targets.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "changed_files": {"type": "array", "items": {"type": "string"}},
                "rules": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["changed_files"],
        },
    },
    {
        "name": "check_doc_sync",
        "description": "Check whether a PR's changed files include required docs updates, honoring exemption labels.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "changed_files": {"type": "array", "items": {"type": "string"}},
                "rules": {"type": "array", "items": {"type": "object"}},
                "labels": {"type": "array", "items": {"type": "string"}},
                "exempt_labels": {"type": "array", "items": {"type": "string"}},
                "require_changelog_on_feat": {"type": "boolean"},
                "pr_title": {"type": "string"},
            },
            "required": ["changed_files"],
        },
    },
    {
        "name": "audit_doc_freshness",
        "description": "Compare module vs doc last-updated day counts to identify stale documentation.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "pairs": {"type": "array", "items": {"type": "object"}},
                "max_lag_days": {"type": "integer"},
            },
            "required": ["pairs"],
        },
    },
    {
        "name": "render_doc_sync_report",
        "description": "Render a Markdown PR documentation sync gate report and checklist.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "changed_files": {"type": "array", "items": {"type": "string"}},
                "rules": {"type": "array", "items": {"type": "object"}},
                "labels": {"type": "array", "items": {"type": "string"}},
                "pr_title": {"type": "string"},
            },
            "required": ["changed_files"],
        },
    },
]


def _norm_path(path: str) -> str:
    cleaned = str(path).strip().replace("\\", "/")
    while cleaned.startswith("./"):
        cleaned = cleaned[2:]
    return cleaned.lstrip("/")


def _matches_any(path: str, patterns: list[str]) -> bool:
    low = path.lower()
    base = low.rsplit("/", 1)[-1]
    for pat in patterns:
        plat = pat.strip().lower()
        if fnmatch.fnmatchcase(low, plat) or fnmatch.fnmatchcase(base, plat):
            return True
    return False


def _validate_rules(rules: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    active = rules if rules is not None else DEFAULT_RULES
    if not isinstance(active, list):
        raise ValueError("'rules' must be a list of rule objects.")
    norm_rules: list[dict[str, Any]] = []
    for raw in active:
        if not isinstance(raw, dict):
            raise ValueError("Each rule must be a JSON object.")
        rid = str(raw.get("id", "")).strip()
        c_pats = [str(p).strip() for p in (raw.get("code_patterns") or []) if str(p).strip()]
        d_pats = [str(p).strip() for p in (raw.get("doc_patterns") or []) if str(p).strip()]
        if not rid or not c_pats or not d_pats:
            raise ValueError("Each rule requires 'id', 'code_patterns', and 'doc_patterns'.")
        norm_rules.append(
            {
                "id": rid,
                "label": str(raw.get("label", rid)).strip(),
                "code_patterns": c_pats,
                "doc_patterns": d_pats,
                "severity": str(raw.get("severity", "medium")).strip().lower() or "medium",
            }
        )
    return norm_rules


def resolve_required_docs(
    changed_files: list[str],
    rules: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """List every doc-sync rule triggered by changed_files."""
    if not isinstance(changed_files, list):
        raise ValueError("'changed_files' must be a list of paths.")
    norm_rules = _validate_rules(rules)
    norm_files = sorted({_norm_path(f) for f in changed_files if _norm_path(f)})
    triggered: list[dict[str, Any]] = []

    for rule in norm_rules:
        hits = [f for f in norm_files if _matches_any(f, rule["code_patterns"])]
        if hits:
            doc_hits = [f for f in norm_files if _matches_any(f, rule["doc_patterns"])]
            triggered.append(
                {
                    "rule_id": rule["id"],
                    "label": rule["label"],
                    "severity": rule["severity"],
                    "matched_code_files": hits,
                    "required_doc_patterns": rule["doc_patterns"],
                    "matched_doc_files": doc_hits,
                    "satisfied": bool(doc_hits),
                }
            )

    return {
        "changed_file_count": len(norm_files),
        "triggered_rule_count": len(triggered),
        "unsatisfied_count": sum(1 for t in triggered if not t["satisfied"]),
        "triggered_rules": triggered,
    }


def check_doc_sync(
    changed_files: list[str],
    rules: list[dict[str, Any]] | None = None,
    labels: list[str] | None = None,
    exempt_labels: list[str] | None = None,
    require_changelog_on_feat: bool = False,
    pr_title: str = "",
) -> dict[str, Any]:
    """Evaluate PR doc-sync compliance with optional label exemption and changelog check."""
    resolved = resolve_required_docs(changed_files, rules=rules)
    pr_labels = [str(lbl).strip().lower() for lbl in (labels or []) if str(lbl).strip()]
    exempt_set = {str(lbl).strip().lower() for lbl in (exempt_labels if exempt_labels is not None else DEFAULT_EXEMPT_LABELS)}
    exempt_hit = [lbl for lbl in pr_labels if lbl in exempt_set]
    norm_files = [_norm_path(f) for f in changed_files if _norm_path(f)]

    missing_rules = [r for r in resolved["triggered_rules"] if not r["satisfied"]]
    changelog_required = bool(require_changelog_on_feat and pr_title.strip().lower().startswith("feat"))
    has_changelog = any(f.lower().rsplit("/", 1)[-1] == "changelog.md" for f in norm_files)
    missing_changelog = changelog_required and not has_changelog

    if exempt_hit:
        status = "exempt"
        passed = True
    elif not missing_rules and not missing_changelog:
        status = "pass"
        passed = True
    else:
        status = "fail"
        passed = False

    return {
        "status": status,
        "passed": passed,
        "exempt_labels_matched": exempt_hit,
        "triggered_rule_count": resolved["triggered_rule_count"],
        "missing_rule_count": len(missing_rules),
        "missing_changelog": missing_changelog,
        "missing_rules": missing_rules,
        "triggered_rules": resolved["triggered_rules"],
    }


def audit_doc_freshness(
    pairs: list[dict[str, Any]],
    max_lag_days: int = 30,
) -> dict[str, Any]:
    """Compare code vs doc age (days ago) to flag stale documentation pairs."""
    if not isinstance(pairs, list):
        raise ValueError("'pairs' must be a list of {code_path, doc_path, code_days_ago, doc_days_ago} objects.")
    cap = max(0, int(max_lag_days))
    results: list[dict[str, Any]] = []
    stale_count = 0

    for raw in pairs:
        if not isinstance(raw, dict):
            raise ValueError("Each pair entry must be a JSON object.")
        code_path = _norm_path(str(raw.get("code_path", "")))
        doc_path = _norm_path(str(raw.get("doc_path", "")))
        if not code_path or not doc_path:
            raise ValueError("Each pair requires 'code_path' and 'doc_path'.")
        code_days = max(0.0, float(raw.get("code_days_ago", 0.0)))
        doc_days = max(0.0, float(raw.get("doc_days_ago", 0.0)))
        lag = round(max(0.0, doc_days - code_days), 1)
        is_stale = lag > cap
        if is_stale:
            stale_count += 1
        results.append(
            {
                "code_path": code_path,
                "doc_path": doc_path,
                "code_days_ago": code_days,
                "doc_days_ago": doc_days,
                "doc_lag_days": lag,
                "stale": is_stale,
            }
        )

    results.sort(key=lambda r: (-r["doc_lag_days"], r["doc_path"]))
    return {
        "pair_count": len(results),
        "stale_count": stale_count,
        "max_lag_days": cap,
        "passed": stale_count == 0,
        "pairs": results,
    }


def render_doc_sync_report(
    changed_files: list[str],
    rules: list[dict[str, Any]] | None = None,
    labels: list[str] | None = None,
    pr_title: str = "Pull Request",
) -> dict[str, Any]:
    """Render a Markdown PR documentation sync gate report."""
    res = check_doc_sync(changed_files, rules=rules, labels=labels, pr_title=pr_title)
    lines = [
        f"# Doc Sync Gate: {pr_title}",
        "",
        f"- Gate verdict: **{res['status'].upper()}** (triggered=**{res['triggered_rule_count']}**, missing=**{res['missing_rule_count']}**)",
    ]
    if res["exempt_labels_matched"]:
        lines.append(f"- Exempted via label(s): {', '.join(f'`{l}`' for l in res['exempt_labels_matched'])}")
    lines.append("")
    if res["triggered_rules"]:
        lines.append("## Rule Checklist / 规则核对")
        lines.append("")
        lines.append("| Rule | Status | Changed Code | Expected Docs |")
        lines.append("| --- | --- | --- | --- |")
        for rule in res["triggered_rules"]:
            st = "synced" if rule["satisfied"] else "missing"
            code_txt = ", ".join(f"`{c}`" for c in rule["matched_code_files"])
            doc_txt = ", ".join(f"`{d}`" for d in rule["required_doc_patterns"])
            lines.append(f"| {rule['label']} | {st} | {code_txt} | {doc_txt} |")
    else:
        lines.append("No doc-sync rules were triggered by this change.")

    return {
        "pr_title": pr_title,
        "status": res["status"],
        "passed": res["passed"],
        "markdown": "\n".join(lines).rstrip() + "\n",
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations for pr-doc-sync-gate."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "resolve_required_docs":
        return resolve_required_docs(changed_files=args.get("changed_files", []), rules=args.get("rules"))
    if name == "check_doc_sync":
        return check_doc_sync(
            changed_files=args.get("changed_files", []),
            rules=args.get("rules"),
            labels=args.get("labels"),
            exempt_labels=args.get("exempt_labels"),
            require_changelog_on_feat=bool(args.get("require_changelog_on_feat", False)),
            pr_title=str(args.get("pr_title", "")),
        )
    if name == "audit_doc_freshness":
        return audit_doc_freshness(
            pairs=args.get("pairs", []),
            max_lag_days=int(args.get("max_lag_days", 30)),
        )
    if name == "render_doc_sync_report":
        return render_doc_sync_report(
            changed_files=args.get("changed_files", []),
            rules=args.get("rules"),
            labels=args.get("labels"),
            pr_title=str(args.get("pr_title", "Pull Request")),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog="pr_doc_sync_gate", description="PR documentation sync gate CLI")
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
