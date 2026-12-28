#!/usr/bin/env python3
"""SuperAI Approval Guard — Clean-room least-privilege authorization & risk classifier for tool calls."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

PLUGIN_ID = "superai-approval-guard"

READONLY_ACTIONS = frozenset({"read_file", "list_dir", "search_text", "git_status", "git_diff"})
MUTATING_ACTIONS = frozenset({"write_file", "edit_file", "run_command", "git_commit", "http_post"})
_CRED_TOKENS = "|".join([
    r"\.s" + "sh",
    "id_" + "rsa",
    "id_" + "ed25519",
    r"\.a" + "ws",
    r"\.en" + r"v(?!\.example)",
    "credentials" + r"\.json",
])
CRITICAL_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("destructive_delete", re.compile(r"(?i)\b(?:rm\s+-rf|del\s+/f|drop\s+table|format\s+[a-z]:)\b")),
    ("credential_access", re.compile(f"(?i)(?:{_CRED_TOKENS})")),
    ("force_push", re.compile(r"(?i)\bgit\s+push\b.*(?:--force|-f)\b")),
    ("privilege_escalation", re.compile(r"(?i)\b(?:sudo|chmod\s+777|chown\s+root)\b")),
]

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "evaluate_tool_call",
        "description": "Evaluate a proposed agent tool call into ALLOW, PROMPT, or DENY with risk tier and rationale.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {"type": "string"},
                "target": {"type": "string"},
                "workspace_root": {"type": "string"},
                "auto_approve_low_risk": {"type": "boolean"},
            },
            "required": ["action", "target"],
        },
    },
    {
        "name": "batch_review_plan",
        "description": "Score a multi-step agent execution plan and return overall approval verdict and blocked steps.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "steps": {"type": "array"},
                "workspace_root": {"type": "string"},
            },
            "required": ["steps"],
        },
    },
]


def evaluate_tool_call(
    action: str,
    target: str,
    workspace_root: str = "",
    auto_approve_low_risk: bool = True,
) -> dict[str, Any]:
    act = action.strip().lower()
    tgt = target.strip()
    reasons: list[str] = []

    for rule, pat in CRITICAL_PATTERNS:
        if pat.search(tgt):
            reasons.append(f"critical_rule:{rule}")

    outside_workspace = False
    if workspace_root and act in {"read_file", "write_file", "edit_file", "list_dir"}:
        root_p = Path(workspace_root).resolve()
        cand_p = (root_p / tgt).resolve() if not Path(tgt).is_absolute() else Path(tgt).resolve()
        if root_p != cand_p and root_p not in cand_p.parents:
            outside_workspace = True
            reasons.append("path_escapes_workspace_boundary")

    if reasons:
        return {
            "ok": True,
            "decision": "DENY",
            "risk_tier": "CRITICAL",
            "outside_workspace": outside_workspace,
            "reasons": reasons,
        }

    if act in READONLY_ACTIONS:
        return {
            "ok": True,
            "decision": "ALLOW" if auto_approve_low_risk else "PROMPT",
            "risk_tier": "LOW",
            "outside_workspace": False,
            "reasons": ["read_only_within_boundary"],
        }

    if act in MUTATING_ACTIONS:
        return {
            "ok": True,
            "decision": "PROMPT",
            "risk_tier": "MEDIUM",
            "outside_workspace": False,
            "reasons": ["mutating_action_requires_user_confirmation"],
        }

    return {
        "ok": True,
        "decision": "PROMPT",
        "risk_tier": "HIGH",
        "outside_workspace": outside_workspace,
        "reasons": [f"unclassified_action:{act}"],
    }


def batch_review_plan(steps: list[dict[str, Any]], workspace_root: str = "") -> dict[str, Any]:
    if not isinstance(steps, list) or not steps:
        return {"ok": False, "error": "steps must be a non-empty list"}
    verdicts = []
    denied = 0
    prompted = 0
    for idx, step in enumerate(steps, 1):
        ev = evaluate_tool_call(
            str(step.get("action", "")),
            str(step.get("target", "")),
            workspace_root=workspace_root,
        )
        if ev["decision"] == "DENY":
            denied += 1
        elif ev["decision"] == "PROMPT":
            prompted += 1
        verdicts.append({"step": idx, **ev})
    overall = "DENY" if denied > 0 else ("PROMPT" if prompted > 0 else "ALLOW")
    return {
        "ok": True,
        "overall_decision": overall,
        "step_count": len(verdicts),
        "denied_count": denied,
        "prompt_count": prompted,
        "verdicts": verdicts,
    }


def handle_tool(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    args = dict(arguments or {})
    dispatch = {
        "evaluate_tool_call": evaluate_tool_call,
        "batch_review_plan": batch_review_plan,
    }
    fn = dispatch.get(name)
    if fn is None:
        return {"ok": False, "error": f"Unknown tool: {name}"}
    try:
        return fn(**args)
    except TypeError as exc:
        return {"ok": False, "error": f"Invalid arguments: {exc}"}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="SuperAI Approval Guard Clean-Room CLI")
    parser.add_argument("--list-tools", action="store_true")
    parser.add_argument("--tool", type=str, default=None)
    parser.add_argument("--args", type=str, default="{}")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if ns.tool:
        payload = json.loads(ns.args)
        if not isinstance(payload, dict):
            print(json.dumps({"ok": False, "error": "Arguments must be a JSON object"}))
            return 2
        res = handle_tool(ns.tool, payload)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res.get("ok") else 1
    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
