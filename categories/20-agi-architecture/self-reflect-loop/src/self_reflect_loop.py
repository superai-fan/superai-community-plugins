"""Iterative draft-critique-revise self-reflection loop engine (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import difflib
import json
import re
import sys
from typing import Any, Callable

PLUGIN_ID = "superai-self-reflect-loop"
TOKEN_RE = re.compile(r"[\w\u4e00-\u9fff]+")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "run_reflection_loop",
        "description": "Execute draft-critique-revise iterations with rubric gates, convergence/plateau detection, diff tracking, and max-step budget guard.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "initial_draft": {"type": "string"},
                "revisions": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "critique": {"type": "string"},
                            "draft": {"type": "string"},
                        },
                        "required": ["draft"],
                    },
                },
                "rubric": {"type": "object"},
                "pass_threshold": {"type": "number", "minimum": 0.0, "maximum": 1.0},
                "max_steps": {"type": "integer", "minimum": 1, "maximum": 50},
                "plateau_patience": {"type": "integer", "minimum": 1, "maximum": 10},
                "min_delta": {"type": "number", "minimum": 0.0, "maximum": 1.0},
                "similarity_stop": {"type": "number", "minimum": 0.5, "maximum": 1.0},
            },
            "required": ["initial_draft"],
        },
    },
    {
        "name": "evaluate_rubric_gate",
        "description": "Evaluate a draft against configurable rubric rules and return weighted score and actionable feedback.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "rubric": {"type": "object"},
                "pass_threshold": {"type": "number", "minimum": 0.0, "maximum": 1.0},
            },
            "required": ["text"],
        },
    },
    {
        "name": "compute_revision_diff",
        "description": "Compute unified diff, added/removed line counts, and Jaccard token similarity between two drafts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "before": {"type": "string"},
                "after": {"type": "string"},
                "context_lines": {"type": "integer", "minimum": 0, "maximum": 10},
            },
            "required": ["before", "after"],
        },
    },
]


def _tokenize(text: str) -> list[str]:
    return [t.lower() for t in TOKEN_RE.findall(text)]


def _compute_diff_impl(before: str, after: str, context_lines: int = 2) -> dict[str, Any]:
    before_lines = before.splitlines()
    after_lines = after.splitlines()
    diff_lines = list(
        difflib.unified_diff(
            before_lines,
            after_lines,
            fromfile="previous",
            tofile="revised",
            lineterm="",
            n=context_lines,
        )
    )
    added = sum(1 for ln in diff_lines if ln.startswith("+") and not ln.startswith("+++"))
    removed = sum(1 for ln in diff_lines if ln.startswith("-") and not ln.startswith("---"))
    toks_a = set(_tokenize(before))
    toks_b = set(_tokenize(after))
    if not toks_a and not toks_b:
        similarity = 1.0
    else:
        similarity = len(toks_a & toks_b) / max(len(toks_a | toks_b), 1)
    return {
        "unified_diff": "\n".join(diff_lines),
        "lines_added": added,
        "lines_removed": removed,
        "word_delta": len(_tokenize(after)) - len(_tokenize(before)),
        "jaccard_similarity": round(similarity, 4),
        "unchanged": before == after,
    }


def _evaluate_rubric_impl(
    text: str,
    rubric: dict[str, Any] | None = None,
    pass_threshold: float = 0.8,
) -> dict[str, Any]:
    cfg = rubric if isinstance(rubric, dict) else {}
    lowered = text.lower()
    words = _tokenize(text)
    checks: list[dict[str, Any]] = []
    feedback: list[str] = []

    def add_check(name: str, passed: bool, weight: float, detail: str, tip: str) -> None:
        checks.append({"name": name, "passed": passed, "weight": weight, "detail": detail})
        if not passed:
            feedback.append(tip)

    if "min_words" in cfg:
        min_w = int(cfg["min_words"])
        ok = len(words) >= min_w
        add_check("min_words", ok, 1.0, f"{len(words)}/{min_w}", f"Expand draft to at least {min_w} words.")
    if "max_words" in cfg:
        max_w = int(cfg["max_words"])
        ok = len(words) <= max_w
        add_check("max_words", ok, 1.0, f"{len(words)}/{max_w}", f"Trim draft to at most {max_w} words.")
    if cfg.get("required_terms"):
        terms = [str(t) for t in cfg["required_terms"]]
        missing = [t for t in terms if t.lower() not in lowered]
        ratio = (len(terms) - len(missing)) / max(len(terms), 1)
        checks.append({
            "name": "required_terms",
            "passed": not missing,
            "weight": 2.0,
            "score": round(ratio, 4),
            "detail": f"missing={missing}",
        })
        if missing:
            feedback.append(f"Include required terms: {', '.join(missing)}.")
    if cfg.get("forbidden_terms"):
        bad = [str(t) for t in cfg["forbidden_terms"] if str(t).lower() in lowered]
        add_check("forbidden_terms", not bad, 1.5, f"found={bad}", f"Remove forbidden terms: {', '.join(bad)}.")
    if cfg.get("require_heading"):
        has_h = any(ln.lstrip().startswith("#") for ln in text.splitlines())
        add_check("require_heading", has_h, 1.0, f"has_heading={has_h}", "Add at least one Markdown heading.")
    if cfg.get("require_list"):
        has_l = bool(re.search(r"^\s*(?:[-*+]|\d+\.)\s+", text, re.MULTILINE))
        add_check("require_list", has_l, 1.0, f"has_list={has_l}", "Add bullet or numbered list items.")
    if cfg.get("require_json"):
        try:
            json.loads(text)
            valid_json = True
        except json.JSONDecodeError:
            valid_json = False
        add_check("require_json", valid_json, 2.0, f"valid_json={valid_json}", "Format output as valid JSON.")

    if not checks:
        non_empty = len(words) > 0
        add_check("non_empty", non_empty, 1.0, f"words={len(words)}", "Provide non-empty draft text.")

    total_weight = sum(float(c["weight"]) for c in checks)
    earned = sum(float(c["weight"]) * float(c.get("score", 1.0 if c["passed"] else 0.0)) for c in checks)
    score = round(earned / max(total_weight, 1e-9), 4)
    return {
        "score": score,
        "pass_threshold": pass_threshold,
        "passed": score >= pass_threshold,
        "word_count": len(words),
        "checks": checks,
        "feedback": feedback,
    }


def _run_loop_impl(args: dict[str, Any]) -> dict[str, Any]:
    initial = str(args.get("initial_draft", ""))
    revisions = args.get("revisions") or []
    if not isinstance(revisions, list):
        raise ValueError("revisions must be a list")
    rubric = args.get("rubric")
    pass_threshold = float(args.get("pass_threshold", 0.85))
    max_steps = int(args.get("max_steps", 5))
    plateau_patience = int(args.get("plateau_patience", 2))
    min_delta = float(args.get("min_delta", 0.01))
    similarity_stop = float(args.get("similarity_stop", 0.98))

    if max_steps < 1:
        raise ValueError("max_steps must be >= 1")
    if plateau_patience < 1:
        raise ValueError("plateau_patience must be >= 1")

    current_draft = initial
    eval_cur = _evaluate_rubric_impl(current_draft, rubric, pass_threshold)
    steps: list[dict[str, Any]] = [{
        "step": 0,
        "critique": "",
        "score": eval_cur["score"],
        "score_delta": 0.0,
        "passed": eval_cur["passed"],
        "feedback": eval_cur["feedback"],
        "diff": None,
    }]

    stop_reason = "revisions_exhausted"
    plateau_count = 0
    best_score = eval_cur["score"]
    best_draft = current_draft
    best_step = 0

    if eval_cur["passed"]:
        stop_reason = "rubric_passed"
    else:
        for idx, rev in enumerate(revisions, start=1):
            if idx > max_steps:
                stop_reason = "max_steps_reached"
                break
            if not isinstance(rev, dict) or "draft" not in rev:
                raise ValueError(f"revision {idx} must be an object containing 'draft'")
            next_draft = str(rev["draft"])
            critique = str(rev.get("critique") or "; ".join(eval_cur["feedback"]))
            diff = _compute_diff_impl(current_draft, next_draft)
            eval_next = _evaluate_rubric_impl(next_draft, rubric, pass_threshold)
            delta = round(eval_next["score"] - eval_cur["score"], 4)

            steps.append({
                "step": idx,
                "critique": critique,
                "score": eval_next["score"],
                "score_delta": delta,
                "passed": eval_next["passed"],
                "feedback": eval_next["feedback"],
                "diff": diff,
            })

            if eval_next["score"] > best_score:
                best_score = eval_next["score"]
                best_draft = next_draft
                best_step = idx

            current_draft = next_draft
            eval_cur = eval_next

            if eval_cur["passed"]:
                stop_reason = "rubric_passed"
                break
            if diff["unchanged"] or diff["jaccard_similarity"] >= similarity_stop:
                stop_reason = "converged_text"
                break
            if delta < min_delta:
                plateau_count += 1
                if plateau_count >= plateau_patience:
                    stop_reason = "plateau_detected"
                    break
            else:
                plateau_count = 0
        else:
            if len(revisions) >= max_steps:
                stop_reason = "max_steps_reached"

    return {
        "stop_reason": stop_reason,
        "converged": stop_reason in ("rubric_passed", "converged_text"),
        "iterations_run": len(steps) - 1,
        "final_score": eval_cur["score"],
        "final_passed": eval_cur["passed"],
        "final_draft": current_draft,
        "best_step": best_step,
        "best_score": best_score,
        "best_draft": best_draft,
        "history": steps,
    }


def run_callback_loop(
    initial_draft: str,
    rubric: dict[str, Any],
    revise_fn: Callable[[str, list[str], int], str],
    max_steps: int = 5,
    pass_threshold: float = 0.85,
) -> dict[str, Any]:
    """Run a callback-driven reflection loop using a Python revision callable."""
    draft = initial_draft
    revisions: list[dict[str, str]] = []
    for step in range(1, max_steps + 1):
        ev = _evaluate_rubric_impl(draft, rubric, pass_threshold)
        if ev["passed"]:
            break
        revised = revise_fn(draft, ev["feedback"], step)
        revisions.append({"critique": "; ".join(ev["feedback"]), "draft": revised})
        draft = revised
    return _run_loop_impl({
        "initial_draft": initial_draft,
        "revisions": revisions,
        "rubric": rubric,
        "pass_threshold": pass_threshold,
        "max_steps": max_steps,
    })


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call for self-reflect-loop."""
    args = arguments if isinstance(arguments, dict) else {}
    try:
        if tool_name == "run_reflection_loop":
            return {"ok": True, "result": _run_loop_impl(args)}
        if tool_name == "evaluate_rubric_gate":
            return {
                "ok": True,
                "result": _evaluate_rubric_impl(
                    str(args.get("text", "")),
                    args.get("rubric"),
                    float(args.get("pass_threshold", 0.8)),
                ),
            }
        if tool_name == "compute_revision_diff":
            return {
                "ok": True,
                "result": _compute_diff_impl(
                    str(args.get("before", "")),
                    str(args.get("after", "")),
                    int(args.get("context_lines", 2)),
                ),
            }
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except (ValueError, TypeError, KeyError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Self-Reflect Loop MCP plugin")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for --tool")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Specify --list-tools or --tool")
    try:
        call_args = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON for --args: {exc}"}))
        return 1
    response = handle_tool(parsed.tool, call_args)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
