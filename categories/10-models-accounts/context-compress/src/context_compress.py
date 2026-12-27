"""Pure-stdlib extractive structural context compressor for logs, Markdown, and docs."""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-context-compress"

_TOKEN_RE = re.compile(r"[\u4e00-\u9fff]|[A-Za-z0-9_]+|[^\s\w]")
_TIMESTAMP_RE = re.compile(r"\b\d{4}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?Z?)?\b")
_HEX_NUM_RE = re.compile(r"\b0x[0-9a-fA-F]+\b|\b[0-9a-fA-F]{12,}\b")
_HEADING_RE = re.compile(r"^\s{0,3}#{1,6}\s+\S")
_ERROR_RE = re.compile(r"\b(?:error|exception|traceback|fatal|panic|critical|failed|timeout|oom)\b|错误|异常|失败|超时", re.IGNORECASE)
_WARN_RE = re.compile(r"\b(?:warn|warning|deprecated|retry|slow)\b|告警|警告|重试", re.IGNORECASE)
_METRIC_RE = re.compile(r"\b\d+(?:\.\d+)?\s*(?:%|ms|s|kb|mb|gb|qps|rps|tok|tokens)\b", re.IGNORECASE)
_FRAME_RE = re.compile(r"^\s+(?:at\s+|File\s+\")")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compress_context",
        "description": "Compress logs, Markdown, or docs within target_tokens preserving headers, errors, and metrics.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "target_tokens": {"type": "integer"},
                "fold_repeats": {"type": "boolean"},
                "keep_stack_edge": {"type": "integer"},
            },
            "required": ["text", "target_tokens"],
        },
    },
    {
        "name": "fold_logs",
        "description": "Collapse repeated log lines and intermediate stack-trace boilerplate frames.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "keep_stack_edge": {"type": "integer"},
            },
            "required": ["text"],
        },
    },
    {
        "name": "extract_signals",
        "description": "Extract outline headings, error/warning lines, and numeric metric lines.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
            },
            "required": ["text"],
        },
    },
    {
        "name": "measure_compression",
        "description": "Compute byte, line, and token compression telemetry for original vs compressed text.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "original": {"type": "string"},
                "compressed": {"type": "string"},
            },
            "required": ["original", "compressed"],
        },
    },
]


def _est_tokens(text: str) -> int:
    if not text:
        return 0
    return max(1, math.ceil(len(_TOKEN_RE.findall(text)) * 0.85))


def _log_signature(line: str) -> str:
    norm = _TIMESTAMP_RE.sub("<TS>", line.strip())
    norm = _HEX_NUM_RE.sub("<HEX>", norm)
    return re.sub(r"\s+", " ", norm)


def measure_compression(original: str, compressed: str) -> dict[str, Any]:
    """Compute byte, line, and token reduction metrics."""
    if not isinstance(original, str) or not isinstance(compressed, str):
        raise ValueError("original and compressed must be strings")
    orig_tok = _est_tokens(original)
    comp_tok = _est_tokens(compressed)
    saved_tok = max(0, orig_tok - comp_tok)
    orig_lines = len(original.splitlines())
    comp_lines = len(compressed.splitlines())
    return {
        "original_tokens": orig_tok,
        "compressed_tokens": comp_tok,
        "tokens_saved": saved_tok,
        "token_reduction_pct": round((saved_tok / orig_tok * 100.0) if orig_tok else 0.0, 2),
        "original_lines": orig_lines,
        "compressed_lines": comp_lines,
        "lines_removed": max(0, orig_lines - comp_lines),
        "original_bytes": len(original.encode("utf-8")),
        "compressed_bytes": len(compressed.encode("utf-8")),
    }


def fold_logs(text: str, keep_stack_edge: int = 2) -> dict[str, Any]:
    """Collapse consecutive duplicate log lines and long stack-trace middle frames."""
    if not isinstance(text, str):
        raise ValueError("text must be a string")
    if keep_stack_edge < 1:
        raise ValueError("keep_stack_edge must be >= 1")

    lines = text.splitlines()
    # Pass 1: Collapse consecutive identical normalized log lines.
    deduped: list[str] = []
    repeated_collapsed = 0
    i = 0
    while i < len(lines):
        cur = lines[i]
        sig = _log_signature(cur)
        run = 1
        while i + run < len(lines) and _log_signature(lines[i + run]) == sig and sig:
            run += 1
        if run >= 2:
            deduped.append(f"{cur} [repeated {run}x]")
            repeated_collapsed += run - 1
        else:
            deduped.append(cur)
        i += run

    # Pass 2: Collapse verbose intermediate stack-trace frames.
    folded: list[str] = []
    frames_collapsed = 0
    j = 0
    while j < len(deduped):
        if _FRAME_RE.match(deduped[j]):
            end = j
            while end < len(deduped) and _FRAME_RE.match(deduped[end]):
                end += 1
            block = deduped[j:end]
            if len(block) > keep_stack_edge * 2:
                omitted = len(block) - keep_stack_edge * 2
                folded.extend(block[:keep_stack_edge])
                folded.append(f"    ... [{omitted} stack frames folded] ...")
                folded.extend(block[-keep_stack_edge:])
                frames_collapsed += omitted
            else:
                folded.extend(block)
            j = end
        else:
            folded.append(deduped[j])
            j += 1

    out_text = "\n".join(folded)
    return {
        "folded_text": out_text,
        "repeated_lines_collapsed": repeated_collapsed,
        "stack_frames_folded": frames_collapsed,
        "telemetry": measure_compression(text, out_text),
    }


def extract_signals(text: str) -> dict[str, Any]:
    """Extract headings, error lines, warning lines, and metric lines."""
    if not isinstance(text, str):
        raise ValueError("text must be a string")
    headings: list[str] = []
    errors: list[str] = []
    warnings: list[str] = []
    metrics: list[str] = []

    for line in text.splitlines():
        s = line.strip()
        if not s:
            continue
        if _HEADING_RE.match(line):
            headings.append(s)
        elif _ERROR_RE.search(s):
            errors.append(s)
        elif _WARN_RE.search(s):
            warnings.append(s)
        if _METRIC_RE.search(s):
            metrics.append(s)

    return {
        "heading_count": len(headings),
        "error_count": len(errors),
        "warning_count": len(warnings),
        "metric_count": len(metrics),
        "headings": headings,
        "errors": errors,
        "warnings": warnings,
        "metrics": metrics,
    }


def _line_salience(line: str, idx: int, total: int) -> float:
    s = line.strip()
    if not s:
        return 0.0
    score = 1.0
    if _HEADING_RE.match(line):
        score += 10.0
    if _ERROR_RE.search(s):
        score += 9.0
    if _WARN_RE.search(s):
        score += 5.0
    if _METRIC_RE.search(s):
        score += 4.5
    if "[repeated " in s or "frames folded" in s:
        score += 3.0
    if s.startswith(("- ", "* ")) or re.match(r"^\d+\.\s", s):
        score += 1.5
    if idx == 0 or idx == total - 1:
        score += 2.0
    return score


def compress_context(
    text: str,
    target_tokens: int,
    fold_repeats: bool = True,
    keep_stack_edge: int = 2,
) -> dict[str, Any]:
    """Compress logs/Markdown/docs under target_tokens preserving high-salience lines."""
    if not isinstance(text, str):
        raise ValueError("text must be a string")
    if target_tokens < 10:
        raise ValueError("target_tokens must be >= 10")

    fold_info = fold_logs(text, keep_stack_edge=keep_stack_edge) if fold_repeats else None
    working = fold_info["folded_text"] if fold_info else text

    if _est_tokens(working) <= target_tokens:
        return {
            "compressed_text": working,
            "target_tokens": target_tokens,
            "within_budget": True,
            "dropped_lines": 0,
            "repeated_lines_collapsed": fold_info["repeated_lines_collapsed"] if fold_info else 0,
            "stack_frames_folded": fold_info["stack_frames_folded"] if fold_info else 0,
            "telemetry": measure_compression(text, working),
        }

    lines = working.splitlines()
    scored = [
        {"idx": i, "line": ln, "tokens": _est_tokens(ln), "score": _line_salience(ln, i, len(lines))}
        for i, ln in enumerate(lines)
        if ln.strip()
    ]
    # Greedily select highest-salience lines until token budget is exhausted.
    scored.sort(key=lambda item: (-item["score"], item["idx"]))
    selected_idx: set[int] = set()
    used = 0
    for item in scored:
        if used + item["tokens"] <= target_tokens:
            selected_idx.add(item["idx"])
            used += item["tokens"]

    # Reassemble in original chronological order with omission markers.
    out_lines: list[str] = []
    omitted_run = 0
    for i, ln in enumerate(lines):
        if i in selected_idx:
            if omitted_run > 0:
                out_lines.append(f"... [{omitted_run} lines omitted] ...")
                omitted_run = 0
            out_lines.append(ln)
        elif ln.strip():
            omitted_run += 1
    if omitted_run > 0:
        out_lines.append(f"... [{omitted_run} lines omitted] ...")

    compressed = "\n".join(out_lines)
    tel = measure_compression(text, compressed)
    return {
        "compressed_text": compressed,
        "target_tokens": target_tokens,
        "within_budget": tel["compressed_tokens"] <= target_tokens + 12,
        "dropped_lines": len([ln for ln in lines if ln.strip()]) - len(selected_idx),
        "repeated_lines_collapsed": fold_info["repeated_lines_collapsed"] if fold_info else 0,
        "stack_frames_folded": fold_info["stack_frames_folded"] if fold_info else 0,
        "telemetry": tel,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "compress_context":
            result = compress_context(
                text=args["text"],
                target_tokens=int(args["target_tokens"]),
                fold_repeats=bool(args.get("fold_repeats", True)),
                keep_stack_edge=int(args.get("keep_stack_edge", 2)),
            )
        elif tool_name == "fold_logs":
            result = fold_logs(args["text"], keep_stack_edge=int(args.get("keep_stack_edge", 2)))
        elif tool_name == "extract_signals":
            result = extract_signals(args["text"])
        elif tool_name == "measure_compression":
            result = measure_compression(args["original"], args["compressed"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Extractive structural context compressor")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        payload = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(parsed.tool, payload)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
