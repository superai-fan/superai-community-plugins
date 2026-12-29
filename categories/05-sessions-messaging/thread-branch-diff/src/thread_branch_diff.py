"""Thread Branch Diff: shared prefix, divergent decisions, contradiction checks, and merge summaries."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-thread-branch-diff"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "find_shared_prefix",
        "description": "Locate the shared prefix, fork index, and divergence ratio between two conversation branches.",
        "parameters": {
            "type": "object",
            "properties": {
                "branch_left": {"type": "array", "description": "First branch turns."},
                "branch_right": {"type": "array", "description": "Second branch turns."},
            },
            "required": ["branch_left", "branch_right"],
        },
    },
    {
        "name": "extract_branch_positions",
        "description": "Extract decisions, constraints, risks, and numeric targets from a conversation branch.",
        "parameters": {
            "type": "object",
            "properties": {
                "branch": {"type": "array", "description": "List of turn objects or strings."},
            },
            "required": ["branch"],
        },
    },
    {
        "name": "detect_branch_contradictions",
        "description": "Detect polarity flips and numeric target conflicts between two diverging branches.",
        "parameters": {
            "type": "object",
            "properties": {
                "branch_left": {"type": "array", "description": "First branch turns."},
                "branch_right": {"type": "array", "description": "Second branch turns."},
            },
            "required": ["branch_left", "branch_right"],
        },
    },
    {
        "name": "diff_thread_branches",
        "description": "Compute full structural diff, deltas, contradictions, and convergence readiness score for two branches.",
        "parameters": {
            "type": "object",
            "properties": {
                "branch_left": {"type": "array", "description": "First branch turns."},
                "branch_right": {"type": "array", "description": "Second branch turns."},
                "left_label": {"type": "string", "description": "Optional label for left branch (default left)."},
                "right_label": {"type": "string", "description": "Optional label for right branch (default right)."},
            },
            "required": ["branch_left", "branch_right"],
        },
    },
    {
        "name": "render_branch_merge_summary",
        "description": "Generate a concise Markdown or JSON merge summary highlighting conflicts and shared baseline.",
        "parameters": {
            "type": "object",
            "properties": {
                "branch_left": {"type": "array", "description": "First branch turns."},
                "branch_right": {"type": "array", "description": "Second branch turns."},
                "left_label": {"type": "string", "description": "Optional left branch label."},
                "right_label": {"type": "string", "description": "Optional right branch label."},
                "format": {"type": "string", "enum": ["markdown", "json"], "description": "Output format."},
            },
            "required": ["branch_left", "branch_right"],
        },
    },
]

_WS_RE = re.compile(r"\s+")
_TOKEN_RE = re.compile(r"[a-z0-9]+|[\u4e00-\u9fff]{2}")
_DECISION_RE = re.compile(r"(?:\b(?:decided|decision|agreed|adopt|choose|chosen|approved|will\s+use|keep|set)\b|决定|决策|采用|选择|同意|定为|保留)", re.IGNORECASE)
_CONSTRAINT_RE = re.compile(r"(?:\b(?:must|require[sd]?|cannot|forbid\w*|at\s+most|at\s+least|max(?:imum)?|min(?:imum)?|limit|cap|sla|timeout|budget)\b|必须|禁止|严禁|不能|至少|最多|上限|下限|超时|预算)", re.IGNORECASE)
_RISK_RE = re.compile(r"(?:\b(?:risk|blocker|caveat|concern|warning|downtime|regression)\b|风险|阻塞|隐患|警告|停机|回退)", re.IGNORECASE)
_METRIC_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(ms|s|sec|seconds|m|min|minutes|h|hr|hours|d|days|kb|mb|gb|%|usd|dollars)", re.IGNORECASE)
_POS_POLARITY_RE = re.compile(r"(?:\b(?:allow|enable|keep|adopt|approve|include|use|require)\b|允许|启用|保留|采用|批准|必须)", re.IGNORECASE)
_NEG_POLARITY_RE = re.compile(r"(?:\b(?:forbid|disable|drop|reject|exclude|remove|avoid|never|block)\b|禁止|禁用|放弃|拒绝|移除|严禁|不能)", re.IGNORECASE)
_STOP = {"the", "and", "for", "with", "that", "this", "from", "will", "use", "set", "keep", "decision", "decided", "agreed", "must", "should", "are", "was", "have"}


def _norm_turn(entry: Any) -> tuple[str, str]:
    if isinstance(entry, dict):
        role = str(entry.get("role") or entry.get("speaker") or "unknown").strip().lower()
        text = str(entry.get("text") or entry.get("content") or "").strip()
    else:
        role = "unknown"
        text = str(entry).strip()
    return role, _WS_RE.sub(" ", text)


def _norm_key(entry: Any) -> tuple[str, str]:
    role, text = _norm_turn(entry)
    cleaned = re.sub(r"[^a-z0-9\u4e00-\u9fff]+", " ", text.lower()).strip()
    return role, _WS_RE.sub(" ", cleaned)


def _keywords(text: str) -> set[str]:
    lowered = text.lower()
    words = {tok for tok in _TOKEN_RE.findall(lowered) if len(tok) >= 2 and tok not in _STOP and not tok.isdigit()}
    cjk = re.findall(r"[\u4e00-\u9fff]", text)
    for i in range(len(cjk) - 1):
        words.add(cjk[i] + cjk[i + 1])
    return words


def _unit_group(unit: str) -> tuple[str, float]:
    u = unit.lower()
    if u in {"ms"}:
        return "time", 0.001
    if u in {"s", "sec", "seconds"}:
        return "time", 1.0
    if u in {"m", "min", "minutes"}:
        return "time", 60.0
    if u in {"h", "hr", "hours"}:
        return "time", 3600.0
    if u in {"d", "days"}:
        return "time", 86400.0
    if u == "kb":
        return "size", 1.0
    if u == "mb":
        return "size", 1024.0
    if u == "gb":
        return "size", 1024.0 * 1024.0
    if u == "%":
        return "percent", 1.0
    return "currency", 1.0


def find_shared_prefix(branch_left: list[Any], branch_right: list[Any]) -> dict[str, Any]:
    if not isinstance(branch_left, list) or not isinstance(branch_right, list):
        raise ValueError("branch_left and branch_right must be lists.")
    shared_len = 0
    limit = min(len(branch_left), len(branch_right))
    shared_preview: list[str] = []
    for i in range(limit):
        if _norm_key(branch_left[i]) == _norm_key(branch_right[i]):
            shared_len += 1
            _, txt = _norm_turn(branch_left[i])
            shared_preview.append(txt[:80])
        else:
            break
    longest = max(len(branch_left), len(branch_right), 1)
    div_ratio = round(1.0 - (shared_len / longest), 4)
    return {
        "shared_prefix_len": shared_len,
        "fork_index": shared_len,
        "left_len": len(branch_left),
        "right_len": len(branch_right),
        "left_divergent_count": len(branch_left) - shared_len,
        "right_divergent_count": len(branch_right) - shared_len,
        "divergence_ratio": div_ratio,
        "identical": shared_len == len(branch_left) == len(branch_right),
        "shared_preview": shared_preview,
    }


def extract_branch_positions(branch: list[Any]) -> dict[str, Any]:
    if not isinstance(branch, list):
        raise ValueError("branch must be a list.")
    decisions: list[dict[str, Any]] = []
    constraints: list[dict[str, Any]] = []
    risks: list[dict[str, Any]] = []
    metrics: list[dict[str, Any]] = []

    for idx, entry in enumerate(branch, start=1):
        role, text = _norm_turn(entry)
        if not text:
            continue
        clauses = [c.strip() for c in re.split(r"[.;。；\n]+", text) if c.strip()]
        for clause in clauses:
            kw = sorted(_keywords(clause))[:8]
            pos = bool(_POS_POLARITY_RE.search(clause))
            neg = bool(_NEG_POLARITY_RE.search(clause))
            polarity = "negative" if (neg and not pos) else ("positive" if (pos and not neg) else "neutral")
            rec = {"turn_index": idx, "role": role, "text": clause, "polarity": polarity, "keywords": kw}
            if _DECISION_RE.search(clause):
                decisions.append(rec)
            if _CONSTRAINT_RE.search(clause):
                constraints.append(rec)
            if _RISK_RE.search(clause):
                risks.append(rec)
            for num_s, unit in _METRIC_RE.findall(clause):
                grp, mult = _unit_group(unit)
                metrics.append({
                    "turn_index": idx, "raw": f"{num_s}{unit}", "unit_group": grp,
                    "normalized": round(float(num_s) * mult, 4), "context": clause[:100], "keywords": kw,
                })

    return {
        "decision_count": len(decisions),
        "constraint_count": len(constraints),
        "risk_count": len(risks),
        "metric_count": len(metrics),
        "decisions": decisions,
        "constraints": constraints,
        "risks": risks,
        "metrics": metrics,
    }


def _jaccard(left: set[str], right: set[str]) -> float:
    if not left or not right:
        return 0.0
    union = left | right
    return len(left & right) / len(union) if union else 0.0


def detect_branch_contradictions(branch_left: list[Any], branch_right: list[Any]) -> dict[str, Any]:
    prefix = find_shared_prefix(branch_left, branch_right)
    left_tail = branch_left[prefix["shared_prefix_len"] :]
    right_tail = branch_right[prefix["shared_prefix_len"] :]
    lp = extract_branch_positions(left_tail)
    rp = extract_branch_positions(right_tail)

    contradictions: list[dict[str, Any]] = []
    seen: set[tuple[str, str, str]] = set()

    left_stmts = lp["decisions"] + lp["constraints"]
    right_stmts = rp["decisions"] + rp["constraints"]
    for ls in left_stmts:
        lkw = set(ls["keywords"])
        for rs in right_stmts:
            if ls["polarity"] == "neutral" or rs["polarity"] == "neutral" or ls["polarity"] == rs["polarity"]:
                continue
            overlap = _jaccard(lkw, set(rs["keywords"]))
            if overlap >= 0.25:
                key = ("polarity", ls["text"], rs["text"])
                if key not in seen:
                    seen.add(key)
                    contradictions.append({
                        "type": "polarity_conflict",
                        "topic_overlap": round(overlap, 3),
                        "shared_terms": sorted(lkw & set(rs["keywords"]))[:5],
                        "left_text": ls["text"],
                        "right_text": rs["text"],
                    })

    for lm in lp["metrics"]:
        lkw = set(lm["keywords"])
        for rm in rp["metrics"]:
            if lm["unit_group"] != rm["unit_group"] or lm["normalized"] == rm["normalized"]:
                continue
            overlap = _jaccard(lkw, set(rm["keywords"]))
            if overlap >= 0.25:
                key = ("metric", lm["context"], rm["context"])
                if key not in seen:
                    seen.add(key)
                    contradictions.append({
                        "type": "numeric_mismatch",
                        "unit_group": lm["unit_group"],
                        "left_value": lm["raw"],
                        "right_value": rm["raw"],
                        "topic_overlap": round(overlap, 3),
                        "left_text": lm["context"],
                        "right_text": rm["context"],
                    })

    return {
        "contradiction_count": len(contradictions),
        "has_conflicts": len(contradictions) > 0,
        "contradictions": contradictions,
    }


def diff_thread_branches(
    branch_left: list[Any],
    branch_right: list[Any],
    left_label: str = "left",
    right_label: str = "right",
) -> dict[str, Any]:
    prefix = find_shared_prefix(branch_left, branch_right)
    left_tail = branch_left[prefix["shared_prefix_len"] :]
    right_tail = branch_right[prefix["shared_prefix_len"] :]
    left_pos = extract_branch_positions(left_tail)
    right_pos = extract_branch_positions(right_tail)
    conflicts = detect_branch_contradictions(branch_left, branch_right)

    penalty = conflicts["contradiction_count"] * 22.0 + prefix["divergence_ratio"] * 25.0
    readiness = round(max(0.0, min(100.0, 100.0 - penalty)), 1)
    return {
        "labels": {"left": left_label, "right": right_label},
        "prefix": prefix,
        "left_only_decisions": [d["text"] for d in left_pos["decisions"]],
        "right_only_decisions": [d["text"] for d in right_pos["decisions"]],
        "left_only_constraints": [c["text"] for c in left_pos["constraints"]],
        "right_only_constraints": [c["text"] for c in right_pos["constraints"]],
        "contradictions": conflicts["contradictions"],
        "contradiction_count": conflicts["contradiction_count"],
        "convergence_score": readiness,
        "merge_status": "clean" if not conflicts["has_conflicts"] else "requires_resolution",
    }


def render_branch_merge_summary(
    branch_left: list[Any],
    branch_right: list[Any],
    left_label: str = "left",
    right_label: str = "right",
    output_format: str = "markdown",
) -> dict[str, Any]:
    fmt = str(output_format or "markdown").strip().lower()
    if fmt not in {"markdown", "json"}:
        raise ValueError("format must be 'markdown' or 'json'.")
    diff = diff_thread_branches(branch_left, branch_right, left_label=left_label, right_label=right_label)
    if fmt == "json":
        return {"format": "json", "report": diff}

    lines = [
        f"# Branch Merge Summary: {left_label} vs {right_label}",
        "",
        f"- **Merge Status**: {diff['merge_status']} (convergence score {diff['convergence_score']})",
        f"- **Shared Prefix**: {diff['prefix']['shared_prefix_len']} turns (divergence ratio {diff['prefix']['divergence_ratio']})",
        f"- **Contradictions**: {diff['contradiction_count']}",
    ]
    if diff["left_only_decisions"]:
        lines.extend(["", f"## Decisions in `{left_label}`", ""])
        lines.extend(f"- {d}" for d in diff["left_only_decisions"])
    if diff["right_only_decisions"]:
        lines.extend(["", f"## Decisions in `{right_label}`", ""])
        lines.extend(f"- {d}" for d in diff["right_only_decisions"])
    if diff["contradictions"]:
        lines.extend(["", "## Conflicts Requiring Sign-Off", ""])
        for c in diff["contradictions"]:
            lines.append(f"- **{c['type']}**: `{c['left_text']}` vs `{c['right_text']}`")
    return {"format": "markdown", "markdown": "\n".join(lines), "summary": diff}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    params = args or {}
    if not isinstance(params, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": "args must be a JSON object."}
    try:
        if name == "find_shared_prefix":
            res = find_shared_prefix(params.get("branch_left", []), params.get("branch_right", []))
        elif name == "extract_branch_positions":
            res = extract_branch_positions(params.get("branch", []))
        elif name == "detect_branch_contradictions":
            res = detect_branch_contradictions(params.get("branch_left", []), params.get("branch_right", []))
        elif name == "diff_thread_branches":
            res = diff_thread_branches(
                params.get("branch_left", []), params.get("branch_right", []),
                params.get("left_label", "left"), params.get("right_label", "right"),
            )
        elif name == "render_branch_merge_summary":
            res = render_branch_merge_summary(
                params.get("branch_left", []), params.get("branch_right", []),
                params.get("left_label", "left"), params.get("right_label", "right"),
                params.get("format", "markdown"),
            )
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (ValueError, TypeError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Thread Branch Diff CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available tools as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.print_help(sys.stderr)
        return 2
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "plugin_id": PLUGIN_ID, "error": f"Invalid JSON args: {exc}"}))
        return 1
    out = handle_tool(ns.tool, parsed_args)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
