"""PR binary, minified bundle, sourcemap, and oversized fixture gate (pure stdlib)."""

from __future__ import annotations

import argparse
import fnmatch
import json
import sys
from collections import Counter
from typing import Any

PLUGIN_ID = "superai-pr-binary-guard"

BINARY_EXTENSIONS = {
    ".exe", ".dll", ".so", ".dylib", ".bin", ".o", ".obj", ".a", ".lib",
    ".class", ".pyc", ".pyo", ".wasm", ".pt", ".pth", ".onnx", ".safetensors",
    ".gguf", ".ckpt", ".sqlite", ".db", ".zip", ".tar", ".gz", ".7z", ".rar",
}

MINIFIED_SUFFIXES = (".min.js", ".min.css", ".bundle.js", ".chunk.js", ".js.map", ".css.map")

DEFAULT_POLICY: dict[str, Any] = {
    "max_file_bytes": 1 * 1024 * 1024,       # 1 MiB
    "max_fixture_bytes": 512 * 1024,         # 512 KiB
    "allowlist_patterns": [],
    "allow_lfs": True,
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "check_pr_binaries",
        "description": "Block accidental binaries, sourcemaps, minified bundles, and oversized files in PR manifests.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "files": {"type": "array", "items": {"type": "object"}},
                "policy": {"type": "object"},
            },
            "required": ["files"],
        },
    },
    {
        "name": "detect_minified_snippet",
        "description": "Heuristically detect whether a text snippet looks minified or bundled.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string"},
                "filename": {"type": "string"},
                "avg_line_threshold": {"type": "integer"},
            },
            "required": ["content"],
        },
    },
    {
        "name": "generate_ignore_advice",
        "description": "Generate .gitignore and LFS remediation entries for blocked files.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "files": {"type": "array", "items": {"type": "object"}},
                "policy": {"type": "object"},
            },
            "required": ["files"],
        },
    },
    {
        "name": "render_binary_gate_md",
        "description": "Render a Markdown PR binary-guard gate verdict and remediation report.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "files": {"type": "array", "items": {"type": "object"}},
                "policy": {"type": "object"},
                "pr_label": {"type": "string"},
            },
            "required": ["files"],
        },
    },
]


def _merge_policy(policy: dict[str, Any] | None) -> dict[str, Any]:
    cfg = {
        "max_file_bytes": int(DEFAULT_POLICY["max_file_bytes"]),
        "max_fixture_bytes": int(DEFAULT_POLICY["max_fixture_bytes"]),
        "allowlist_patterns": list(DEFAULT_POLICY["allowlist_patterns"]),
        "allow_lfs": bool(DEFAULT_POLICY["allow_lfs"]),
    }
    if not policy:
        return cfg
    for key in ("max_file_bytes", "max_fixture_bytes"):
        if key in policy:
            val = int(policy[key])
            if val <= 0:
                raise ValueError(f"Policy '{key}' must be positive.")
            cfg[key] = val
    if "allowlist_patterns" in policy:
        cfg["allowlist_patterns"] = [str(p).strip() for p in policy["allowlist_patterns"] if str(p).strip()]
    if "allow_lfs" in policy:
        cfg["allow_lfs"] = bool(policy["allow_lfs"])
    return cfg


def _norm_path(path: str) -> str:
    cleaned = str(path).strip().replace("\\", "/")
    while cleaned.startswith("./"):
        cleaned = cleaned[2:]
    return cleaned.lstrip("/")


def _ext_of(path: str) -> str:
    base = path.rsplit("/", 1)[-1].lower()
    if "." not in base:
        return ""
    return "." + base.rsplit(".", 1)[-1]


def _is_allowlisted(path: str, patterns: list[str]) -> bool:
    low = path.lower()
    base = low.rsplit("/", 1)[-1]
    return any(fnmatch.fnmatchcase(low, pat.lower()) or fnmatch.fnmatchcase(base, pat.lower()) for pat in patterns)


def _format_bytes(size: int) -> str:
    if size >= 1024 * 1024:
        return f"{size / (1024 * 1024):.2f} MiB"
    if size >= 1024:
        return f"{size / 1024:.1f} KiB"
    return f"{size} B"


def check_pr_binaries(
    files: list[dict[str, Any]],
    policy: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Evaluate PR file changes against binary, minified, sourcemap, and size policies."""
    if not isinstance(files, list):
        raise ValueError("'files' must be a list of file-change objects.")
    cfg = _merge_policy(policy)
    findings: list[dict[str, Any]] = []
    exempted: list[str] = []

    for raw in files:
        if not isinstance(raw, dict):
            raise ValueError("Each file entry must be a JSON object.")
        path = _norm_path(str(raw.get("path", "")))
        if not path:
            raise ValueError("Each file entry requires a non-empty 'path'.")
        status = str(raw.get("status", "modified")).strip().lower()
        if status == "deleted":
            continue
        size = max(0, int(raw.get("size_bytes", 0)))
        is_binary = bool(raw.get("is_binary", False))
        tracked_lfs = bool(raw.get("tracked_lfs", False))
        low = path.lower()
        ext = _ext_of(path)

        if _is_allowlisted(path, cfg["allowlist_patterns"]) or (cfg["allow_lfs"] and tracked_lfs):
            exempted.append(path)
            continue

        if is_binary or ext in BINARY_EXTENSIONS:
            findings.append(
                {
                    "path": path,
                    "size_bytes": size,
                    "size_human": _format_bytes(size),
                    "severity": "high",
                    "rule": "blocked_binary",
                    "message": f"Binary or archive file '{path}' should not be committed directly.",
                }
            )
            continue

        if low.endswith((".js.map", ".css.map")):
            findings.append(
                {
                    "path": path,
                    "size_bytes": size,
                    "size_human": _format_bytes(size),
                    "severity": "medium",
                    "rule": "committed_sourcemap",
                    "message": f"Sourcemap '{path}' is a build artifact; exclude via .gitignore.",
                }
            )
        elif low.endswith(MINIFIED_SUFFIXES):
            findings.append(
                {
                    "path": path,
                    "size_bytes": size,
                    "size_human": _format_bytes(size),
                    "severity": "high",
                    "rule": "minified_bundle",
                    "message": f"Minified/bundled artifact '{path}' should be built in CI, not tracked.",
                }
            )

        is_fixture = "fixture" in low or low.startswith(("tests/data/", "test/data/"))
        limit = cfg["max_fixture_bytes"] if is_fixture else cfg["max_file_bytes"]
        if size > limit:
            rule = "oversized_fixture" if is_fixture else "oversized_file"
            findings.append(
                {
                    "path": path,
                    "size_bytes": size,
                    "size_human": _format_bytes(size),
                    "severity": "medium" if is_fixture else "high",
                    "rule": rule,
                    "message": f"File size {_format_bytes(size)} exceeds limit {_format_bytes(limit)}.",
                }
            )

    sev_counts = Counter(f["severity"] for f in findings)
    return {
        "file_count": len(files),
        "exempted_count": len(exempted),
        "exempted_files": exempted,
        "finding_count": len(findings),
        "severity_counts": {
            "high": sev_counts["high"],
            "medium": sev_counts["medium"],
            "low": sev_counts["low"],
        },
        "passed": sev_counts["high"] == 0,
        "findings": findings,
    }


def detect_minified_snippet(
    content: str,
    filename: str = "<snippet>",
    avg_line_threshold: int = 200,
) -> dict[str, Any]:
    """Heuristically classify text content as likely minified/bundled."""
    if not isinstance(content, str):
        raise ValueError("'content' must be a string.")
    threshold = max(40, int(avg_line_threshold))
    lines = [ln for ln in content.splitlines() if ln.strip()]
    if not lines:
        return {"filename": filename, "is_minified": False, "avg_line_len": 0.0, "max_line_len": 0, "reasons": []}

    avg_len = sum(len(ln) for ln in lines) / len(lines)
    max_len = max(len(ln) for ln in lines)
    semi_density = content.count(";") / max(1, len(content))
    reasons: list[str] = []

    if avg_len >= threshold:
        reasons.append(f"average line length {round(avg_len, 1)} >= {threshold}")
    if max_len >= threshold * 3:
        reasons.append(f"single line length {max_len} >= {threshold * 3}")
    if len(lines) <= 3 and len(content) >= 300 and semi_density >= 0.02:
        reasons.append("high semicolon density on very few lines")

    return {
        "filename": filename,
        "is_minified": bool(reasons),
        "line_count": len(lines),
        "avg_line_len": round(avg_len, 1),
        "max_line_len": max_len,
        "reasons": reasons,
    }


def generate_ignore_advice(
    files: list[dict[str, Any]],
    policy: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Produce .gitignore and .gitattributes LFS recommendations for blocked PR files."""
    checked = check_pr_binaries(files, policy=policy)
    gitignore_lines: set[str] = set()
    lfs_lines: set[str] = set()

    for item in checked["findings"]:
        path = item["path"]
        ext = _ext_of(path)
        rule = item["rule"]
        if rule == "committed_sourcemap":
            gitignore_lines.add("*.map")
        elif rule == "minified_bundle":
            gitignore_lines.add("*.min.js")
            gitignore_lines.add("*.min.css")
            gitignore_lines.add("dist/")
        elif rule == "blocked_binary":
            if ext in {".pyc", ".pyo", ".o", ".obj", ".class", ".exe", ".dll", ".so"}:
                gitignore_lines.add(f"*{ext}")
            elif ext:
                lfs_lines.add(f"*{ext} filter=lfs diff=lfs merge=lfs -text")
            else:
                lfs_lines.add(f"{path} filter=lfs diff=lfs merge=lfs -text")
        elif rule in {"oversized_file", "oversized_fixture"}:
            lfs_lines.add(f"{path} filter=lfs diff=lfs merge=lfs -text")

    return {
        "finding_count": checked["finding_count"],
        "gitignore_suggestions": sorted(gitignore_lines),
        "gitattributes_lfs_suggestions": sorted(lfs_lines),
    }


def render_binary_gate_md(
    files: list[dict[str, Any]],
    policy: dict[str, Any] | None = None,
    pr_label: str = "Pull Request",
) -> dict[str, Any]:
    """Render a Markdown binary-guard gate verdict and remediation report."""
    checked = check_pr_binaries(files, policy=policy)
    advice = generate_ignore_advice(files, policy=policy)
    lines = [
        f"# Binary & Bundle Gate: {pr_label}",
        "",
        f"- Verdict: **{'PASS' if checked['passed'] else 'BLOCKED'}** (high={checked['severity_counts']['high']}, medium={checked['severity_counts']['medium']}, exempted={checked['exempted_count']})",
        "",
    ]
    if checked["findings"]:
        lines.append("## Blocked / Flagged Files / 异常文件")
        lines.append("")
        lines.append("| Severity | Rule | Path | Size | Message |")
        lines.append("| --- | --- | --- | ---: | --- |")
        for item in checked["findings"]:
            lines.append(
                f"| {item['severity']} | {item['rule']} | `{item['path']}` | {item['size_human']} | {item['message']} |"
            )
        lines.append("")
    if advice["gitignore_suggestions"]:
        lines.append("## Suggested `.gitignore`")
        lines.append("```text")
        lines.extend(advice["gitignore_suggestions"])
        lines.append("```")
        lines.append("")
    if advice["gitattributes_lfs_suggestions"]:
        lines.append("## Suggested `.gitattributes` (LFS)")
        lines.append("```text")
        lines.extend(advice["gitattributes_lfs_suggestions"])
        lines.append("```")

    return {
        "pr_label": pr_label,
        "passed": checked["passed"],
        "finding_count": checked["finding_count"],
        "markdown": "\n".join(lines).rstrip() + "\n",
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations for pr-binary-guard."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "check_pr_binaries":
        return check_pr_binaries(files=args.get("files", []), policy=args.get("policy"))
    if name == "detect_minified_snippet":
        return detect_minified_snippet(
            content=args.get("content", ""),
            filename=str(args.get("filename", "<snippet>")),
            avg_line_threshold=int(args.get("avg_line_threshold", 200)),
        )
    if name == "generate_ignore_advice":
        return generate_ignore_advice(files=args.get("files", []), policy=args.get("policy"))
    if name == "render_binary_gate_md":
        return render_binary_gate_md(
            files=args.get("files", []),
            policy=args.get("policy"),
            pr_label=str(args.get("pr_label", "Pull Request")),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog="pr_binary_guard", description="PR binary & minified gate CLI")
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
