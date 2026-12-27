"""Multi-signal regression commit suspect ranker and weighted bisect pivot guide (pure stdlib)."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-git-bisect-score"

RISKY_PATH_TOKENS = ("auth", "token", "parser", "sql", "migration", "cache", "billing", "config", "lock", "core")
RISKY_TITLE_TOKENS = ("refactor", "rewrite", "upgrade", "bump", "migrate", "hotfix", "perf", "async")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "extract_trace_hints",
        "description": "Extract file paths and identifier tokens from a stack trace or failure log.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "stack_trace": {"type": "string"},
            },
            "required": ["stack_trace"],
        },
    },
    {
        "name": "rank_suspect_commits",
        "description": "Rank candidate regression commits using stack-trace hits, keyword overlap, churn, and test gaps.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "commits": {"type": "array", "items": {"type": "object"}},
                "stack_trace": {"type": "string"},
                "failing_files": {"type": "array", "items": {"type": "string"}},
                "error_keywords": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["commits"],
        },
    },
    {
        "name": "suggest_bisect_pivot",
        "description": "Choose the optimal probability-weighted bisect pivot commit splitting cumulative suspect weight near 50%.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "commits": {"type": "array", "items": {"type": "object"}},
                "stack_trace": {"type": "string"},
                "failing_files": {"type": "array", "items": {"type": "string"}},
                "error_keywords": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["commits"],
        },
    },
    {
        "name": "render_suspect_report",
        "description": "Render a Markdown regression suspect ranking and bisect pivot report.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "commits": {"type": "array", "items": {"type": "object"}},
                "stack_trace": {"type": "string"},
                "failing_files": {"type": "array", "items": {"type": "string"}},
                "error_keywords": {"type": "array", "items": {"type": "string"}},
                "incident_label": {"type": "string"},
            },
            "required": ["commits"],
        },
    },
]


def _norm_path(path: str) -> str:
    return str(path).strip().replace("\\", "/").lstrip("/")


def extract_trace_hints(stack_trace: str) -> dict[str, Any]:
    """Extract likely source file paths and function names from a traceback string."""
    if not isinstance(stack_trace, str):
        raise ValueError("'stack_trace' must be a string.")
    files: set[str] = set()
    functions: set[str] = set()

    for match in re.finditer(r'File\s+"([^"]+)"(?:\s*,\s*line\s+\d+)?(?:\s*,\s*in\s+([A-Za-z_][A-Za-z0-9_]*))?', stack_trace):
        files.add(_norm_path(match.group(1)))
        if match.group(2):
            functions.add(match.group(2))

    for match in re.finditer(r"([A-Za-z0-9_./-]+\.(?:py|ts|tsx|js|go|rs|java))(?::\d+)?", stack_trace):
        files.add(_norm_path(match.group(1)))

    keywords = sorted(
        {
            tok.lower()
            for tok in re.findall(r"[A-Za-z_][A-Za-z0-9_]{3,}", stack_trace)
            if tok.lower() not in {"file", "line", "traceback", "most", "recent", "call", "last", "none", "true", "false"}
        }
    )[:20]

    return {
        "files": sorted(files),
        "functions": sorted(functions),
        "keywords": keywords,
    }


def _file_matches_any(commit_file: str, target_files: set[str]) -> bool:
    cf = _norm_path(commit_file).lower()
    cf_base = cf.rsplit("/", 1)[-1]
    for tgt in target_files:
        tl = tgt.lower()
        tl_base = tl.rsplit("/", 1)[-1]
        if cf == tl or cf.endswith("/" + tl) or tl.endswith("/" + cf) or (cf_base == tl_base and "." in cf_base):
            return True
    return False


def rank_suspect_commits(
    commits: list[dict[str, Any]],
    stack_trace: str = "",
    failing_files: list[str] | None = None,
    error_keywords: list[str] | None = None,
) -> dict[str, Any]:
    """Rank candidate commits by multi-signal regression suspect probability."""
    if not isinstance(commits, list):
        raise ValueError("'commits' must be a list of commit objects.")
    hints = extract_trace_hints(stack_trace) if stack_trace else {"files": [], "functions": [], "keywords": []}
    target_files = set(hints["files"]) | {_norm_path(f) for f in (failing_files or []) if str(f).strip()}
    kw_set = {str(k).strip().lower() for k in (error_keywords or []) if str(k).strip()} | set(hints["functions"])

    scored: list[dict[str, Any]] = []
    for order_idx, raw in enumerate(commits):
        if not isinstance(raw, dict):
            raise ValueError("Each commit entry must be a JSON object.")
        sha = str(raw.get("sha", "")).strip()
        if not sha:
            raise ValueError("Each commit entry requires a non-empty 'sha'.")
        title = str(raw.get("title", "")).strip()
        title_low = title.lower()
        files = [_norm_path(f) for f in (raw.get("files") or []) if str(f).strip()]
        churn = max(0, int(raw.get("churn", int(raw.get("additions", 0)) + int(raw.get("deletions", 0)))))
        has_tests = bool(raw.get("has_tests", any("test" in f.lower() for f in files)))

        score = 5.0  # Baseline prior.
        signals: list[dict[str, Any]] = []

        trace_hits = [f for f in files if _file_matches_any(f, target_files)]
        if trace_hits:
            pts = min(45.0, 28.0 + (len(trace_hits) - 1) * 8.0)
            score += pts
            signals.append({"signal": "trace_file_hit", "points": round(pts, 1), "detail": ", ".join(trace_hits[:3])})

        kw_hits = sorted(kw for kw in kw_set if kw and (kw in title_low or any(kw in f.lower() for f in files)))
        if kw_hits:
            pts = min(20.0, 8.0 * len(kw_hits))
            score += pts
            signals.append({"signal": "keyword_overlap", "points": round(pts, 1), "detail": ", ".join(kw_hits[:4])})

        if churn >= 300:
            score += 18.0
            signals.append({"signal": "large_churn", "points": 18.0, "detail": f"{churn} lines"})
        elif churn >= 80:
            score += 10.0
            signals.append({"signal": "moderate_churn", "points": 10.0, "detail": f"{churn} lines"})

        if any(any(tok in f.lower() for tok in RISKY_PATH_TOKENS) for f in files):
            score += 8.0
            signals.append({"signal": "sensitive_module", "points": 8.0, "detail": "touches core/sensitive path"})

        if any(tok in title_low for tok in RISKY_TITLE_TOKENS):
            score += 7.0
            signals.append({"signal": "risky_change_type", "points": 7.0, "detail": title[:40]})

        if not has_tests and files and not all(f.lower().endswith(".md") for f in files):
            score += 8.0
            signals.append({"signal": "missing_tests", "points": 8.0, "detail": "no test file touched"})

        if files and all(f.lower().endswith((".md", ".rst", ".txt")) for f in files):
            score = max(1.0, score - 4.0)
            signals.append({"signal": "docs_only_dampener", "points": -4.0, "detail": "documentation only"})

        final_score = round(min(100.0, score), 1)
        scored.append(
            {
                "order_index": order_idx,
                "sha": sha,
                "short_sha": sha[:10],
                "title": title,
                "author": str(raw.get("author", "unknown")).strip() or "unknown",
                "file_count": len(files),
                "churn": churn,
                "score": final_score,
                "signals": signals,
            }
        )

    total_w = sum(item["score"] for item in scored)
    for item in scored:
        item["probability_pct"] = round((item["score"] / total_w) * 100.0, 1) if total_w > 0 else 0.0

    ranked = sorted(scored, key=lambda x: (-x["score"], x["order_index"]))
    return {
        "commit_count": len(ranked),
        "trace_files_used": sorted(target_files),
        "top_suspect": ranked[0]["short_sha"] if ranked else None,
        "suspects": ranked,
    }


def suggest_bisect_pivot(
    commits: list[dict[str, Any]],
    stack_trace: str = "",
    failing_files: list[str] | None = None,
    error_keywords: list[str] | None = None,
) -> dict[str, Any]:
    """Select the chronological commit whose cumulative suspect weight is closest to 50%."""
    ranked = rank_suspect_commits(
        commits,
        stack_trace=stack_trace,
        failing_files=failing_files,
        error_keywords=error_keywords,
    )
    if not ranked["suspects"]:
        return {"commit_count": 0, "pivot": None, "reason": "No candidate commits provided."}

    chrono = sorted(ranked["suspects"], key=lambda x: x["order_index"])
    total = sum(item["score"] for item in chrono)
    cumulative = 0.0
    best_item = chrono[0]
    best_diff = float("inf")
    best_left_pct = 0.0

    for item in chrono:
        cumulative += item["score"]
        left_pct = (cumulative / total) * 100.0 if total > 0 else 0.0
        diff = abs(left_pct - 50.0)
        if diff < best_diff:
            best_diff = diff
            best_item = item
            best_left_pct = left_pct

    return {
        "commit_count": len(chrono),
        "pivot_sha": best_item["sha"],
        "pivot_short_sha": best_item["short_sha"],
        "pivot_title": best_item["title"],
        "pivot_order_index": best_item["order_index"],
        "left_probability_pct": round(best_left_pct, 1),
        "right_probability_pct": round(100.0 - best_left_pct, 1),
        "top_suspect_short_sha": ranked["top_suspect"],
        "reason": f"Splits cumulative suspect weight {round(best_left_pct, 1)}% / {round(100.0 - best_left_pct, 1)}%.",
    }


def render_suspect_report(
    commits: list[dict[str, Any]],
    stack_trace: str = "",
    failing_files: list[str] | None = None,
    error_keywords: list[str] | None = None,
    incident_label: str = "Regression Triage",
) -> dict[str, Any]:
    """Render a Markdown suspect ranking and bisect pivot guide."""
    ranked = rank_suspect_commits(
        commits,
        stack_trace=stack_trace,
        failing_files=failing_files,
        error_keywords=error_keywords,
    )
    pivot = suggest_bisect_pivot(
        commits,
        stack_trace=stack_trace,
        failing_files=failing_files,
        error_keywords=error_keywords,
    )
    lines = [
        f"# {incident_label}",
        "",
        f"- Candidate commits: **{ranked['commit_count']}**",
        f"- Top suspect: **`{ranked['top_suspect'] or 'none'}`**",
    ]
    if pivot.get("pivot_short_sha"):
        lines.append(f"- Recommended bisect pivot: **`{pivot['pivot_short_sha']}`** ({pivot['reason']})")
    lines.append("")
    if ranked["suspects"]:
        lines.append("## Ranked Suspects / 嫌疑提交排行")
        lines.append("")
        lines.append("| Commit | Score | Prob | Title | Signals |")
        lines.append("| --- | ---: | ---: | --- | --- |")
        for item in ranked["suspects"]:
            sigs = ", ".join(s["signal"] for s in item["signals"]) or "prior_only"
            lines.append(
                f"| `{item['short_sha']}` | {item['score']} | {item['probability_pct']}% | {item['title']} | {sigs} |"
            )

    return {
        "incident_label": incident_label,
        "top_suspect": ranked["top_suspect"],
        "pivot_short_sha": pivot.get("pivot_short_sha"),
        "markdown": "\n".join(lines).rstrip() + "\n",
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations for git-bisect-score."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "extract_trace_hints":
        return extract_trace_hints(stack_trace=args.get("stack_trace", ""))
    if name == "rank_suspect_commits":
        return rank_suspect_commits(
            commits=args.get("commits", []),
            stack_trace=str(args.get("stack_trace", "")),
            failing_files=args.get("failing_files"),
            error_keywords=args.get("error_keywords"),
        )
    if name == "suggest_bisect_pivot":
        return suggest_bisect_pivot(
            commits=args.get("commits", []),
            stack_trace=str(args.get("stack_trace", "")),
            failing_files=args.get("failing_files"),
            error_keywords=args.get("error_keywords"),
        )
    if name == "render_suspect_report":
        return render_suspect_report(
            commits=args.get("commits", []),
            stack_trace=str(args.get("stack_trace", "")),
            failing_files=args.get("failing_files"),
            error_keywords=args.get("error_keywords"),
            incident_label=str(args.get("incident_label", "Regression Triage")),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog="git_bisect_score", description="Regression suspect ranker CLI")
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
