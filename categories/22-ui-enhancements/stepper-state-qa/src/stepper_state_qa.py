"""Pure-stdlib checkout and multi-step UI stepper state-machine auditor and HTML renderer."""

from __future__ import annotations

import argparse
import html
import json
import sys
from typing import Any

PLUGIN_ID = "superai-stepper-state-qa"

_VALID_STATES = {"complete", "current", "upcoming", "skipped", "error"}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_stepper_states",
        "description": "Audit linear or non-linear stepper state machines for validity and transition safety.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "steps": {"type": "array", "items": {"type": "object"}},
                "linear": {"type": "boolean", "default": True},
            },
            "required": ["steps"],
        },
    },
    {
        "name": "transition_stepper",
        "description": "Apply next, back, jump, skip, or complete transition to a stepper state list.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "steps": {"type": "array", "items": {"type": "object"}},
                "action": {"type": "string", "enum": ["next", "back", "jump", "skip", "complete"]},
                "target_id": {"type": "string"},
                "linear": {"type": "boolean", "default": True},
            },
            "required": ["steps", "action"],
        },
    },
    {
        "name": "compute_stepper_progress",
        "description": "Compute completion ratio, remaining required steps, and EN/ZH ARIA announcements.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "steps": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["steps"],
        },
    },
    {
        "name": "render_stepper_html",
        "description": "Render an accessible zero-CDN HTML5 stepper with aria-current='step'.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "steps": {"type": "array", "items": {"type": "object"}},
                "aria_label": {"type": "string", "default": "Progress"},
                "linear": {"type": "boolean", "default": True},
            },
            "required": ["steps"],
        },
    },
]


def _normalize_steps(steps: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(steps, list) or not steps:
        raise ValueError("steps must be a non-empty list")
    out: list[dict[str, Any]] = []
    for idx, raw in enumerate(steps):
        if not isinstance(raw, dict) or "id" not in raw:
            raise ValueError(f"Step at index {idx} must be an object with 'id'")
        out.append(
            {
                "id": str(raw["id"]).strip(),
                "label": str(raw.get("label") or raw["id"]),
                "state": str(raw.get("state", "upcoming")).lower().strip(),
                "optional": bool(raw.get("optional", False)),
                "editable": bool(raw.get("editable", True)),
            }
        )
    return out


def audit_stepper_states(steps: list[dict[str, Any]], linear: bool = True) -> dict[str, Any]:
    """Validate stepper state invariants, optional skip rules, and linear progression."""
    norm = _normalize_steps(steps)
    issues: list[dict[str, str]] = []
    seen_ids: set[str] = set()
    current_indices: list[int] = []

    for idx, step in enumerate(norm):
        sid = step["id"]
        if sid in seen_ids:
            issues.append({"severity": "error", "rule": "duplicate-step-id", "step": sid, "message": f"Duplicate step id '{sid}'."})
        seen_ids.add(sid)
        if step["state"] not in _VALID_STATES:
            issues.append({"severity": "error", "rule": "invalid-state", "step": sid, "message": f"Invalid state '{step['state']}'."})
        if step["state"] == "current":
            current_indices.append(idx)
        if step["state"] == "skipped" and not step["optional"]:
            issues.append({"severity": "error", "rule": "required-step-skipped", "step": sid, "message": f"Non-optional step '{sid}' cannot be skipped."})

    if len(current_indices) > 1:
        issues.append({"severity": "error", "rule": "multiple-current-steps", "step": norm[current_indices[1]]["id"], "message": f"Expected at most 1 current step, found {len(current_indices)}."})

    all_done = all(s["state"] in {"complete", "skipped"} for s in norm)
    if len(current_indices) == 0 and not all_done:
        issues.append({"severity": "warning", "rule": "no-current-step", "step": "stepper", "message": "No step is marked 'current' while incomplete steps remain."})

    if linear and len(current_indices) == 1:
        cur = current_indices[0]
        for idx, step in enumerate(norm):
            if idx < cur and step["state"] == "upcoming":
                issues.append({"severity": "error", "rule": "linear-order-gap", "step": step["id"], "message": f"Step '{step['id']}' precedes current step but is still 'upcoming'."})
            if idx > cur and step["state"] == "complete":
                issues.append({"severity": "warning", "rule": "future-step-complete", "step": step["id"], "message": f"Future step '{step['id']}' is marked complete ahead of current step."})

    if len(norm) > 7:
        issues.append({"severity": "warning", "rule": "too-many-steps", "step": "stepper", "message": f"Stepper has {len(norm)} steps (>7); consider consolidating."})

    penalty = sum(20 if i["severity"] == "error" else 10 for i in issues)
    return {
        "step_count": len(norm),
        "linear": linear,
        "score": max(0, 100 - penalty),
        "valid": not any(i["severity"] == "error" for i in issues),
        "issue_count": len(issues),
        "issues": issues,
    }


def transition_stepper(
    steps: list[dict[str, Any]],
    action: str,
    target_id: str | None = None,
    linear: bool = True,
) -> dict[str, Any]:
    """Apply a deterministic state transition to a stepper."""
    norm = _normalize_steps(steps)
    act = action.strip().lower()
    if act not in {"next", "back", "jump", "skip", "complete"}:
        raise ValueError(f"Unsupported action '{action}'")

    cur_idx = next((i for i, s in enumerate(norm) if s["state"] == "current"), 0)
    if act == "next":
        norm[cur_idx]["state"] = "complete"
        if cur_idx + 1 < len(norm):
            norm[cur_idx + 1]["state"] = "current"
            cur_idx += 1
    elif act == "back":
        if cur_idx == 0:
            raise ValueError("Already at the first step")
        prev = norm[cur_idx - 1]
        if not prev["editable"]:
            raise ValueError(f"Previous step '{prev['id']}' is not editable")
        norm[cur_idx]["state"] = "upcoming"
        prev["state"] = "current"
        cur_idx -= 1
    elif act == "skip":
        if not norm[cur_idx]["optional"]:
            raise ValueError(f"Step '{norm[cur_idx]['id']}' is required and cannot be skipped")
        norm[cur_idx]["state"] = "skipped"
        if cur_idx + 1 < len(norm):
            norm[cur_idx + 1]["state"] = "current"
            cur_idx += 1
    elif act == "complete":
        norm[cur_idx]["state"] = "complete"
    elif act == "jump":
        if not target_id:
            raise ValueError("target_id is required for 'jump' action")
        tgt_idx = next((i for i, s in enumerate(norm) if s["id"] == target_id), None)
        if tgt_idx is None:
            raise ValueError(f"Target step '{target_id}' not found")
        if linear and tgt_idx > cur_idx:
            raise ValueError("Linear stepper forbids jumping forward past current step")
        if tgt_idx < cur_idx and not norm[tgt_idx]["editable"]:
            raise ValueError(f"Target step '{target_id}' is not editable")
        norm[cur_idx]["state"] = "upcoming" if tgt_idx < cur_idx else "complete"
        norm[tgt_idx]["state"] = "current"
        cur_idx = tgt_idx

    return {
        "action": act,
        "current_step": norm[cur_idx]["id"] if norm[cur_idx]["state"] == "current" else None,
        "all_complete": all(s["state"] in {"complete", "skipped"} for s in norm),
        "steps": norm,
    }


def compute_stepper_progress(steps: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute completion percentage and bilingual screen-reader announcements."""
    norm = _normalize_steps(steps)
    total = len(norm)
    done = sum(1 for s in norm if s["state"] in {"complete", "skipped"})
    remaining_req = sum(1 for s in norm if not s["optional"] and s["state"] not in {"complete", "skipped"})
    cur_idx = next((i for i, s in enumerate(norm) if s["state"] == "current"), None)
    pct = round((done / total) * 100.0, 1)

    if cur_idx is not None:
        cur_label = norm[cur_idx]["label"]
        aria_en = f"Step {cur_idx + 1} of {total}: {cur_label} ({pct}% complete)"
        aria_zh = f"第 {cur_idx + 1}/{total} 步：{cur_label}（已完成 {pct}%）"
    else:
        aria_en = f"Progress complete ({done} of {total} steps finished)"
        aria_zh = f"流程已完成（共 {done}/{total} 步）"

    return {
        "total_steps": total,
        "completed_or_skipped": done,
        "remaining_required": remaining_req,
        "completion_pct": pct,
        "current_index": cur_idx,
        "aria_en": aria_en,
        "aria_zh": aria_zh,
    }


def render_stepper_html(
    steps: list[dict[str, Any]],
    aria_label: str = "Progress",
    linear: bool = True,
) -> dict[str, Any]:
    """Render a semantic zero-CDN HTML5 stepper component."""
    norm = _normalize_steps(steps)
    cur_idx = next((i for i, s in enumerate(norm) if s["state"] == "current"), -1)
    items: list[str] = []
    for idx, step in enumerate(norm):
        st = step["state"]
        safe_lbl = html.escape(step["label"])
        marker = "✓" if st == "complete" else ("!" if st == "error" else ("–" if st == "skipped" else str(idx + 1)))
        color = {
            "complete": "#047857",
            "current": "#1d4ed8",
            "error": "#b91c1c",
            "skipped": "#64748b",
            "upcoming": "#475569",
        }.get(st, "#475569")
        cur_attr = ' aria-current="step"' if st == "current" else ""
        opt_tag = ' <small>(optional)</small>' if step["optional"] else ""
        locked = linear and cur_idx != -1 and idx > cur_idx
        dis_attr = " disabled" if (locked or (st == "complete" and not step["editable"])) else ""
        items.append(
            f'<li data-state="{st}"{cur_attr} style="display:flex;align-items:center;gap:6px;color:{color}">'
            f'<button type="button"{dis_attr} style="display:inline-flex;align-items:center;gap:6px;border:none;background:none;color:inherit;font-weight:{"700" if st == "current" else "500"};cursor:{"not-allowed" if dis_attr else "pointer"}">'
            f'<span aria-hidden="true" style="display:inline-flex;align-items:center;justify-content:center;width:24px;height:24px;border-radius:999px;border:2px solid {color};font-size:12px">{marker}</span>'
            f"<span>{safe_lbl}{opt_tag}</span></button></li>"
        )
    nav = (
        f'<nav aria-label="{html.escape(aria_label, quote=True)}">'
        f'<ol style="display:flex;flex-wrap:wrap;gap:14px;list-style:none;margin:0;padding:0;font-family:system-ui,sans-serif;font-size:13px">'
        + "".join(items)
        + "</ol></nav>"
    )
    return {
        "step_count": len(norm),
        "linear": linear,
        "html": nav,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for superai-stepper-state-qa."""
    args = arguments or {}
    if name == "audit_stepper_states":
        if "steps" not in args:
            raise ValueError("Missing required argument: steps")
        return audit_stepper_states(args["steps"], linear=bool(args.get("linear", True)))
    if name == "transition_stepper":
        if "steps" not in args or "action" not in args:
            raise ValueError("Missing required arguments: steps, action")
        return transition_stepper(
            args["steps"],
            str(args["action"]),
            target_id=args.get("target_id"),
            linear=bool(args.get("linear", True)),
        )
    if name == "compute_stepper_progress":
        if "steps" not in args:
            raise ValueError("Missing required argument: steps")
        return compute_stepper_progress(args["steps"])
    if name == "render_stepper_html":
        if "steps" not in args:
            raise ValueError("Missing required argument: steps")
        return render_stepper_html(
            args["steps"],
            aria_label=str(args.get("aria_label", "Progress")),
            linear=bool(args.get("linear", True)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Checkout & Multi-Step Progress State QA")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specification as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide either --list-tools or --tool <name>")
    args = json.loads(parsed.args)
    if not isinstance(args, dict):
        parser.error("--args must decode to a JSON object")
    result = handle_tool_call(parsed.tool, args)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
