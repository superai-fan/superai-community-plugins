"""Retro Action Lint: SMART validator, deduplicator, and systemic balance auditor for retro actions."""

from __future__ import annotations

import argparse
from collections import Counter
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-retro-action-lint"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "lint_action_item",
        "description": "Validate a single retro or postmortem action item on SMART criteria and emit fix hints.",
        "parameters": {
            "type": "object",
            "properties": {
                "item": {"type": ["object", "string"], "description": "Action item dict (text, owner, due, verify_ref) or raw string."},
            },
            "required": ["item"],
        },
    },
    {
        "name": "lint_action_batch",
        "description": "Lint a batch of retro action items and compute dimension pass rates and overall grade.",
        "parameters": {
            "type": "object",
            "properties": {"items": {"type": "array", "description": "List of action item dicts or strings."}},
            "required": ["items"],
        },
    },
    {
        "name": "dedupe_action_items",
        "description": "Cluster overlapping or near-duplicate retro action items and suggest canonical wording.",
        "parameters": {
            "type": "object",
            "properties": {
                "items": {"type": "array", "description": "Action items to deduplicate."},
                "threshold": {"type": "number", "description": "Similarity threshold (default 0.42)."},
            },
            "required": ["items"],
        },
    },
    {
        "name": "check_postmortem_balance",
        "description": "Check systemic automation ratio vs manual reminders and flag owner workload skew.",
        "parameters": {
            "type": "object",
            "properties": {"items": {"type": "array", "description": "List of retro/postmortem action items."}},
            "required": ["items"],
        },
    },
    {
        "name": "render_retro_lint_report",
        "description": "Combine SMART batch linting, deduplication, and balance check into Markdown or JSON.",
        "parameters": {
            "type": "object",
            "properties": {
                "items": {"type": "array", "description": "Action items."},
                "format": {"type": "string", "enum": ["markdown", "json"], "description": "Output format."},
            },
            "required": ["items"],
        },
    },
]

_VERB_RE = re.compile(r"(?:\b(?:add|create|build|automate|configure|enable|deploy|remove|refactor|document|test|monitor|cap|migrate|fix|enforce|publish|write|update|reduce)\b|新增|创建|自动化|配置|启用|部署|移除|重构|补充|测试|监控|限制|迁移|修复|实施|发布|更新|降低)", re.IGNORECASE)
_VAGUE_RE = re.compile(r"(?:\b(?:be\s+more\s+careful|pay\s+attention|look\s+into|try\s+to|maybe|improve\s+things|do\s+better|communicate\s+better|remind\s+team|double[\s-]?check)\b|更小心|注意一下|关注一下|尽量|沟通更好|提醒大家|加强意识|再看看)", re.IGNORECASE)
_MEASURABLE_RE = re.compile(r"(?:\d+\s*(?:%|ms|s|sec|min|h|hr|days?|x|tests?|alerts?|errors?|reqs?)|<\s*\d+|>\s*\d+|\b(?:p95|p99|slo|sla|alert|dashboard|ci\s+check|unit\s+test|runbook|checklist|playbook|metric|gate|zero|100%)\b|指标|告警|看板|单测|演练|门禁|阈值|脚本|手册)", re.IGNORECASE)
_SYSTEMIC_RE = re.compile(r"(?:\b(?:automate\w*|ci|lint|alert|monitor|canary|rollback|circuit|rate\s+limit|schema|test|guardrail|policy|dashboard|runbook|pre[\s-]?commit|timeout|retry)\b|自动化|监控|告警|灰度|回滚|熔断|限流|校验|单测|门禁|策略|看板|脚本|超时|重试)", re.IGNORECASE)
_DATE_RE = re.compile(r"(?:\b20\d{2}-\d{2}-\d{2}\b|\b\d{1,2}/\d{1,2}\b|\b(?:monday|tuesday|wednesday|thursday|friday|tomorrow|eod|eow|next\s+week|sprint\s+\d+)\b|明天|下周[一二三四五六日天]?|周[一二三四五]|月底|本迭代|下个迭代)", re.IGNORECASE)
_VERIFY_RE = re.compile(r"(?:\b(?:PR[-#]?\d+|ISSUE[-#]?\d+|JIRA[-#]?\d+|RFC[-#]?\d+|DR[-#]?\d+|TICKET[-#]?\d+|DASHBOARD|RUNBOOK)\b|https://[a-z0-9.-]*\.(?:test|local|example\.com)/\S+|验收|链接|单号)", re.IGNORECASE)
_TEAM_OWNER_WORDS = {"team", "all", "everyone", "eng", "ops", "tbd", "unassigned", "none", "n/a", "大家", "团队", "全员", "待定", "未分配"}
_TOKEN_RE = re.compile(r"[a-z0-9]+|[\u4e00-\u9fff]")


def _extract_item_fields(raw: Any) -> dict[str, str]:
    if isinstance(raw, str):
        text = raw.strip()
        owner_m = re.search(r"(?:@([A-Za-z0-9_.-]+)|owner\s*[:=]\s*([\w\u4e00-\u9fff,-]+)|负责人\s*[:：]\s*([\w\u4e00-\u9fff，,-]+))", text, re.IGNORECASE)
        owner = (owner_m.group(1) or owner_m.group(2) or owner_m.group(3)).strip() if owner_m else ""
        due_m = _DATE_RE.search(text)
        due = due_m.group(0).strip() if due_m else ""
        ver_m = _VERIFY_RE.search(text)
        verify = ver_m.group(0).strip() if ver_m else ""
        return {"text": text, "owner": owner, "due": due, "verify_ref": verify}
    if isinstance(raw, dict):
        text = str(raw.get("text") or raw.get("title") or raw.get("action") or "").strip()
        owner = str(raw.get("owner") or raw.get("assignee") or "").strip()
        due = str(raw.get("due") or raw.get("due_date") or "").strip()
        verify = str(raw.get("verify_ref") or raw.get("verification") or raw.get("ticket") or raw.get("link") or "").strip()
        return {"text": text, "owner": owner, "due": due, "verify_ref": verify}
    raise ValueError("Each action item must be an object or string.")


def _check_owner(owner: str) -> tuple[bool, str]:
    clean = owner.strip().lstrip("@")
    if not clean or clean.lower() in _TEAM_OWNER_WORDS:
        return False, "missing_single_owner"
    parts = [p.strip() for p in re.split(r"[,;/，、]+|\band\b", clean) if p.strip()]
    if len(parts) > 1:
        return False, "multiple_owners"
    if any(p.lower() in _TEAM_OWNER_WORDS for p in parts):
        return False, "generic_team_owner"
    return True, "ok"


def lint_action_item(item: Any) -> dict[str, Any]:
    fields = _extract_item_fields(item)
    text = fields["text"]
    issues: list[str] = []
    hints: list[str] = []

    has_verb = bool(_VERB_RE.search(text))
    is_vague = bool(_VAGUE_RE.search(text))
    specific = len(text) >= 12 and has_verb and not is_vague
    if not specific:
        issues.append("not_specific")
        hints.append("Start with a concrete verb and target artifact (avoid vague reminder wording).")

    measurable = bool(_MEASURABLE_RE.search(text))
    if not measurable:
        issues.append("not_measurable")
        hints.append("Add a numeric threshold, test, alert, or observable completion check.")

    assignable, owner_status = _check_owner(fields["owner"])
    if not assignable:
        issues.append(owner_status)
        hints.append("Assign exactly one named individual owner.")

    time_bound = bool(fields["due"] and _DATE_RE.search(fields["due"])) or bool(_DATE_RE.search(text))
    if not time_bound:
        issues.append("missing_due_date")
        hints.append("Specify a concrete due date (e.g. 2026-12-31 or Friday).")

    verifiable = bool(fields["verify_ref"]) or bool(_VERIFY_RE.search(text))
    if not verifiable:
        issues.append("missing_verification_ref")
        hints.append("Attach a PR, ticket, runbook, or dashboard reference for verification.")

    score = (
        (25 if specific else 0)
        + (20 if measurable else 0)
        + (25 if assignable else 0)
        + (20 if time_bound else 0)
        + (10 if verifiable else 0)
    )
    grade = "A" if score >= 90 else ("B" if score >= 75 else ("C" if score >= 60 else ("D" if score >= 40 else "F")))
    return {
        "text": text,
        "owner": fields["owner"],
        "due": fields["due"],
        "verify_ref": fields["verify_ref"],
        "checks": {
            "specific": specific,
            "measurable": measurable,
            "assignable": assignable,
            "time_bound": time_bound,
            "verifiable": verifiable,
        },
        "score": float(score),
        "grade": grade,
        "passed": score >= 75,
        "issues": issues,
        "hints": hints,
    }


def lint_action_batch(items: list[Any]) -> dict[str, Any]:
    if not isinstance(items, list) or not items:
        raise ValueError("items must be a non-empty list.")
    results = [lint_action_item(it) for it in items]
    n = len(results)
    dim_rates = {
        dim: round(sum(1 for r in results if r["checks"][dim]) / n, 3)
        for dim in ("specific", "measurable", "assignable", "time_bound", "verifiable")
    }
    avg_score = round(sum(r["score"] for r in results) / n, 1)
    issue_counts = Counter(issue for r in results for issue in r["issues"])
    return {
        "item_count": n,
        "pass_count": sum(1 for r in results if r["passed"]),
        "avg_score": avg_score,
        "dimension_pass_rates": dim_rates,
        "top_issues": dict(issue_counts.most_common(5)),
        "items": results,
    }


def _tokens(text: str) -> set[str]:
    lowered = text.lower()
    out: set[str] = set()
    cjk: list[str] = []
    for tok in _TOKEN_RE.findall(lowered):
        if len(tok) == 1 and "\u4e00" <= tok <= "\u9fff":
            cjk.append(tok)
            continue
        if cjk:
            out.update(cjk[i] + cjk[i + 1] for i in range(len(cjk) - 1))
            cjk.clear()
        if len(tok) >= 2 and tok not in {"the", "and", "for", "with", "this", "that", "to", "of"}:
            out.add(tok)
    if cjk:
        out.update(cjk[i] + cjk[i + 1] for i in range(len(cjk) - 1))
    return out


def dedupe_action_items(items: list[Any], threshold: float = 0.42) -> dict[str, Any]:
    if not isinstance(items, list) or not items:
        raise ValueError("items must be a non-empty list.")
    linted = [lint_action_item(it) for it in items]
    tok_sets = [_tokens(r["text"]) for r in linted]
    parent = list(range(len(linted)))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    pairs: list[dict[str, Any]] = []
    for i in range(len(linted)):
        for j in range(i + 1, len(linted)):
            union = tok_sets[i] | tok_sets[j]
            sim = (len(tok_sets[i] & tok_sets[j]) / len(union)) if union else 0.0
            if sim >= threshold:
                ri, rj = find(i), find(j)
                if ri != rj:
                    parent[rj] = ri
                pairs.append({"left_index": i, "right_index": j, "similarity": round(sim, 3)})

    groups: dict[int, list[int]] = {}
    for idx in range(len(linted)):
        groups.setdefault(find(idx), []).append(idx)

    clusters: list[dict[str, Any]] = []
    for idxs in groups.values():
        if len(idxs) < 2:
            continue
        idxs.sort(key=lambda k: (-linted[k]["score"], -len(linted[k]["text"]), k))
        canon = idxs[0]
        clusters.append({
            "canonical_index": canon,
            "canonical_text": linted[canon]["text"],
            "duplicate_indices": idxs[1:],
            "member_texts": [linted[k]["text"] for k in idxs],
        })
    return {
        "input_count": len(linted),
        "unique_count": len(groups),
        "duplicate_cluster_count": len(clusters),
        "pairs": pairs,
        "clusters": clusters,
    }


def check_postmortem_balance(items: list[Any]) -> dict[str, Any]:
    if not isinstance(items, list) or not items:
        raise ValueError("items must be a non-empty list.")
    linted = [lint_action_item(it) for it in items]
    systemic = sum(1 for r in linted if _SYSTEMIC_RE.search(r["text"]))
    reminder = sum(1 for r in linted if _VAGUE_RE.search(r["text"]))
    owner_counts = Counter(r["owner"].lstrip("@") for r in linted if r["checks"]["assignable"])
    top_owner, top_count = owner_counts.most_common(1)[0] if owner_counts else (None, 0)
    n = len(linted)
    systemic_ratio = round(systemic / n, 3)
    status = "healthy" if systemic_ratio >= 0.6 and reminder == 0 else ("needs_hardening" if systemic_ratio < 0.4 or reminder > 0 else "moderate")
    return {
        "item_count": n,
        "systemic_count": systemic,
        "manual_reminder_count": reminder,
        "systemic_ratio": systemic_ratio,
        "owner_loads": dict(owner_counts),
        "heaviest_owner": top_owner,
        "heaviest_owner_count": top_count,
        "owner_skew_warning": bool(n >= 3 and top_count / n >= 0.6),
        "status": status,
    }


def render_retro_lint_report(items: list[Any], output_format: str = "markdown") -> dict[str, Any]:
    fmt = str(output_format or "markdown").strip().lower()
    if fmt not in {"markdown", "json"}:
        raise ValueError("format must be 'markdown' or 'json'.")
    batch = lint_action_batch(items)
    dedupe = dedupe_action_items(items)
    balance = check_postmortem_balance(items)
    payload = {"batch": batch, "dedupe": dedupe, "balance": balance}
    if fmt == "json":
        return {"format": "json", "report": payload}
    lines = [
        "# Retro Action SMART Lint Report",
        "",
        f"- **Items**: {batch['item_count']} (passed {batch['pass_count']}/{batch['item_count']}, avg score {batch['avg_score']})",
        f"- **Duplicate Clusters**: {dedupe['duplicate_cluster_count']}",
        f"- **Systemic Ratio**: {balance['systemic_ratio']} ({balance['status']})",
        "",
        "## Action Scores",
        "",
        "| Action | Owner | Due | Score | Issues |",
        "| --- | --- | --- | --- | --- |",
    ]
    for r in batch["items"]:
        iss = ", ".join(r["issues"]) or "none"
        lines.append(f"| {r['text'][:48]} | {r['owner'] or '-'} | {r['due'] or '-'} | {r['score']} | {iss} |")
    return {"format": "markdown", "markdown": "\n".join(lines), "summary": payload}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    params = args or {}
    if not isinstance(params, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": "args must be a JSON object."}
    try:
        if name == "lint_action_item":
            res = lint_action_item(params.get("item", ""))
        elif name == "lint_action_batch":
            res = lint_action_batch(params.get("items", []))
        elif name == "dedupe_action_items":
            res = dedupe_action_items(params.get("items", []), float(params.get("threshold", 0.42)))
        elif name == "check_postmortem_balance":
            res = check_postmortem_balance(params.get("items", []))
        elif name == "render_retro_lint_report":
            res = render_retro_lint_report(params.get("items", []), params.get("format", "markdown"))
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (ValueError, TypeError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Retro Action Lint CLI")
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
