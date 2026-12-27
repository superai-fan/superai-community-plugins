"""CI dependency cache key design and hit-rate auditor (pure stdlib)."""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from typing import Any

PLUGIN_ID = "superai-ci-cache-key-qa"

VOLATILE_TOKENS = ("sha", "commit", "timestamp", "date", "run_id", "run_number", "build_id", "random", "uuid")
OS_TOKENS = ("runner.os", "${os}", "os-", "matrix.os", "platform", "linux", "macos", "windows")
HASH_TOKENS = ("hashfiles(", "checksum", "hash(", "sha256", "lock_hash")
RUNTIME_TOKENS = ("python", "node", "go-", "rust", "rustc", "jdk", "java", "ruby", "dotnet")

ECOSYSTEM_TEMPLATES: dict[str, dict[str, Any]] = {
    "python": {
        "lockfiles": ["uv.lock", "poetry.lock", "requirements.txt"],
        "runtime_token": "py${PYTHON_VERSION}",
        "cache_path": ".cache/pip",
    },
    "node": {
        "lockfiles": ["pnpm-lock.yaml", "package-lock.json", "yarn.lock"],
        "runtime_token": "node${NODE_VERSION}",
        "cache_path": ".cache/npm",
    },
    "go": {
        "lockfiles": ["go.sum"],
        "runtime_token": "go${GO_VERSION}",
        "cache_path": ".cache/go-mod",
    },
    "rust": {
        "lockfiles": ["Cargo.lock"],
        "runtime_token": "rust${RUST_VERSION}",
        "cache_path": "target/registry",
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_cache_keys",
        "description": "Audit CI cache step definitions for lockfile hash, volatile keys, OS scoping, and restore keys.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "caches": {"type": "array", "items": {"type": "object"}},
                "multi_os": {"type": "boolean"},
            },
            "required": ["caches"],
        },
    },
    {
        "name": "analyze_cache_hit_rates",
        "description": "Compute exact hit, partial restore, and miss rates plus wasted CI minutes from cache logs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["events"],
        },
    },
    {
        "name": "suggest_cache_key",
        "description": "Generate a recommended cache key and restore_keys template for a package ecosystem.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ecosystem": {"type": "string", "enum": ["python", "node", "go", "rust"]},
                "os_matrix": {"type": "boolean"},
                "prefix": {"type": "string"},
            },
            "required": ["ecosystem"],
        },
    },
    {
        "name": "render_cache_audit_report",
        "description": "Render a Markdown audit report covering cache key issues and optional hit-rate metrics.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "caches": {"type": "array", "items": {"type": "object"}},
                "events": {"type": "array", "items": {"type": "object"}},
                "multi_os": {"type": "boolean"},
                "repo_name": {"type": "string"},
            },
            "required": ["caches"],
        },
    },
]


def audit_cache_keys(
    caches: list[dict[str, Any]],
    multi_os: bool = True,
) -> dict[str, Any]:
    """Audit declarative CI cache specs for common key anti-patterns."""
    if not isinstance(caches, list):
        raise ValueError("'caches' must be a list of cache step objects.")
    findings: list[dict[str, Any]] = []
    seen_keys: dict[str, str] = {}

    for raw in caches:
        if not isinstance(raw, dict):
            raise ValueError("Each cache entry must be a JSON object.")
        name = str(raw.get("name", raw.get("id", "unnamed"))).strip() or "unnamed"
        key = str(raw.get("key", "")).strip()
        key_low = key.lower()
        restore_keys = [str(rk).strip() for rk in (raw.get("restore_keys") or []) if str(rk).strip()]
        path = str(raw.get("path", "")).strip()
        ecosystem = str(raw.get("ecosystem", "")).strip().lower()

        if not key:
            findings.append(
                {
                    "cache": name,
                    "rule": "missing_cache_key",
                    "severity": "high",
                    "message": f"Cache '{name}' defines no key expression.",
                }
            )
            continue

        if key in seen_keys:
            findings.append(
                {
                    "cache": name,
                    "rule": "duplicate_cache_key",
                    "severity": "high",
                    "message": f"Cache '{name}' collides with '{seen_keys[key]}' using identical key.",
                }
            )
        else:
            seen_keys[key] = name

        if any(tok in key_low for tok in VOLATILE_TOKENS):
            findings.append(
                {
                    "cache": name,
                    "rule": "volatile_key_token",
                    "severity": "high",
                    "message": f"Cache '{name}' key includes a volatile token (SHA/timestamp/run_id), causing constant misses.",
                }
            )

        if not any(tok in key_low for tok in HASH_TOKENS):
            findings.append(
                {
                    "cache": name,
                    "rule": "missing_lockfile_hash",
                    "severity": "high",
                    "message": f"Cache '{name}' key omits a lockfile hash expression; stale deps may be served.",
                }
            )

        if multi_os and not any(tok in key_low for tok in OS_TOKENS):
            findings.append(
                {
                    "cache": name,
                    "rule": "missing_os_scope",
                    "severity": "medium",
                    "message": f"Cache '{name}' omits OS identifier; multi-OS runners may collide.",
                }
            )

        if ecosystem in ECOSYSTEM_TEMPLATES and not any(tok in key_low for tok in RUNTIME_TOKENS):
            findings.append(
                {
                    "cache": name,
                    "rule": "missing_runtime_version",
                    "severity": "low",
                    "message": f"Cache '{name}' ({ecosystem}) does not scope by runtime version.",
                }
            )

        if not restore_keys:
            findings.append(
                {
                    "cache": name,
                    "rule": "missing_restore_keys",
                    "severity": "low",
                    "message": f"Cache '{name}' lacks restore_keys fallback prefixes for partial cache reuse.",
                }
            )

        if not path:
            findings.append(
                {
                    "cache": name,
                    "rule": "missing_cache_path",
                    "severity": "medium",
                    "message": f"Cache '{name}' does not specify a target cache directory path.",
                }
            )

    sev_counts = Counter(f["severity"] for f in findings)
    return {
        "cache_count": len(caches),
        "finding_count": len(findings),
        "severity_counts": {
            "high": sev_counts["high"],
            "medium": sev_counts["medium"],
            "low": sev_counts["low"],
        },
        "passed": sev_counts["high"] == 0,
        "findings": findings,
    }


def analyze_cache_hit_rates(events: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute exact hit, partial restore, miss rates, and wasted install seconds per cache."""
    if not isinstance(events, list):
        raise ValueError("'events' must be a list of cache telemetry events.")
    pools: dict[str, dict[str, Any]] = {}
    for raw in events:
        if not isinstance(raw, dict):
            raise ValueError("Each event entry must be a JSON object.")
        cache = str(raw.get("cache", "default")).strip() or "default"
        outcome = str(raw.get("outcome", "miss")).strip().lower()
        install_s = max(0.0, float(raw.get("install_seconds", 0.0)))
        rec = pools.setdefault(cache, {"exact": 0, "partial": 0, "miss": 0, "waste_s": 0.0})
        if outcome in {"exact", "hit"}:
            rec["exact"] += 1
        elif outcome in {"partial", "restored"}:
            rec["partial"] += 1
            rec["waste_s"] += install_s * 0.4
        else:
            rec["miss"] += 1
            rec["waste_s"] += install_s

    rows: list[dict[str, Any]] = []
    tot_runs = 0
    tot_exact = 0
    tot_waste_s = 0.0
    for cname in sorted(pools):
        rec = pools[cname]
        runs = rec["exact"] + rec["partial"] + rec["miss"]
        tot_runs += runs
        tot_exact += rec["exact"]
        tot_waste_s += rec["waste_s"]
        exact_pct = round((rec["exact"] / runs) * 100.0, 1) if runs else 0.0
        usable_pct = round(((rec["exact"] + rec["partial"]) / runs) * 100.0, 1) if runs else 0.0
        rows.append(
            {
                "cache": cname,
                "runs": runs,
                "exact_hits": rec["exact"],
                "partial_restores": rec["partial"],
                "misses": rec["miss"],
                "exact_hit_pct": exact_pct,
                "usable_hit_pct": usable_pct,
                "estimated_waste_min": round(rec["waste_s"] / 60.0, 2),
                "health": "good" if exact_pct >= 75 else ("warn" if usable_pct >= 60 else "poor"),
            }
        )

    rows.sort(key=lambda r: (r["exact_hit_pct"], -r["estimated_waste_min"], r["cache"]))
    overall_exact = round((tot_exact / tot_runs) * 100.0, 1) if tot_runs else 0.0
    return {
        "pool_count": len(rows),
        "total_runs": tot_runs,
        "overall_exact_hit_pct": overall_exact,
        "total_estimated_waste_min": round(tot_waste_s / 60.0, 2),
        "pools": rows,
    }


def suggest_cache_key(
    ecosystem: str,
    os_matrix: bool = True,
    prefix: str = "deps",
) -> dict[str, Any]:
    """Generate a best-practice cache key and restore_keys list for an ecosystem."""
    eco = str(ecosystem).strip().lower()
    if eco not in ECOSYSTEM_TEMPLATES:
        raise ValueError(f"Unsupported ecosystem '{ecosystem}'; choose from {sorted(ECOSYSTEM_TEMPLATES)}.")
    tpl = ECOSYSTEM_TEMPLATES[eco]
    clean_prefix = str(prefix).strip() or "deps"
    base_parts = [clean_prefix, eco]
    if os_matrix:
        base_parts.append("${OS_NAME}")
    base_parts.append(tpl["runtime_token"])
    base_prefix = "-".join(base_parts)
    lock_expr = "hashFiles(" + ", ".join(f"'{lf}'" for lf in tpl["lockfiles"]) + ")"
    key = f"{base_prefix}-{lock_expr}"
    restore_keys = [
        f"{base_prefix}-",
        f"{clean_prefix}-{eco}-",
    ]
    return {
        "ecosystem": eco,
        "recommended_path": tpl["cache_path"],
        "key": key,
        "restore_keys": restore_keys,
        "lockfiles": tpl["lockfiles"],
    }


def render_cache_audit_report(
    caches: list[dict[str, Any]],
    events: list[dict[str, Any]] | None = None,
    multi_os: bool = True,
    repo_name: str = "repository",
) -> dict[str, Any]:
    """Render a Markdown CI cache key audit and hit-rate report."""
    audit = audit_cache_keys(caches, multi_os=multi_os)
    lines = [
        f"# CI Cache Audit: {repo_name}",
        "",
        f"- Caches audited: **{audit['cache_count']}** | Status: **{'PASS' if audit['passed'] else 'FAIL'}**",
        f"- Findings: high=**{audit['severity_counts']['high']}**, medium=**{audit['severity_counts']['medium']}**, low=**{audit['severity_counts']['low']}**",
        "",
    ]
    if audit["findings"]:
        lines.append("## Key Findings / 缓存键问题")
        lines.append("")
        lines.append("| Cache | Severity | Rule | Message |")
        lines.append("| --- | --- | --- | --- |")
        for item in audit["findings"]:
            lines.append(f"| `{item['cache']}` | {item['severity']} | {item['rule']} | {item['message']} |")
        lines.append("")

    if events:
        rates = analyze_cache_hit_rates(events)
        lines.append("## Hit-Rate Summary / 命中率统计")
        lines.append("")
        lines.append(f"- Overall exact hit rate: **{rates['overall_exact_hit_pct']}%** | Waste: **{rates['total_estimated_waste_min']} min**")
        lines.append("")
        lines.append("| Pool | Runs | Exact % | Usable % | Waste (min) | Health |")
        lines.append("| --- | ---: | ---: | ---: | ---: | --- |")
        for row in rates["pools"]:
            lines.append(
                f"| `{row['cache']}` | {row['runs']} | {row['exact_hit_pct']}% | {row['usable_hit_pct']}% | {row['estimated_waste_min']} | {row['health']} |"
            )

    return {
        "repo_name": repo_name,
        "passed": audit["passed"],
        "finding_count": audit["finding_count"],
        "markdown": "\n".join(lines).rstrip() + "\n",
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations for ci-cache-key-qa."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "audit_cache_keys":
        return audit_cache_keys(
            caches=args.get("caches", []),
            multi_os=bool(args.get("multi_os", True)),
        )
    if name == "analyze_cache_hit_rates":
        return analyze_cache_hit_rates(events=args.get("events", []))
    if name == "suggest_cache_key":
        return suggest_cache_key(
            ecosystem=str(args.get("ecosystem", "")),
            os_matrix=bool(args.get("os_matrix", True)),
            prefix=str(args.get("prefix", "deps")),
        )
    if name == "render_cache_audit_report":
        return render_cache_audit_report(
            caches=args.get("caches", []),
            events=args.get("events"),
            multi_os=bool(args.get("multi_os", True)),
            repo_name=str(args.get("repo_name", "repository")),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog="ci_cache_key_qa", description="CI cache key auditor CLI")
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
