"""ReAct Thought-Action-Observation trace grader, grounding checker, parser, and batch ranker."""

from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
import re
import statistics
import sys
from typing import Any

PLUGIN_ID = "superai-react-trace-score"

STOPWORDS = frozenset(
    {
        "the", "and", "for", "with", "that", "this", "from", "are", "was", "were",
        "have", "has", "had", "into", "about", "there", "their", "which", "when",
        "where", "will", "would", "could", "should", "been", "being", "than", "then",
    }
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "grade_react_trace",
        "description": "Grade a ReAct trace for grounding, tool validity, duplicates, observation coverage, and efficiency.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "steps": {"type": "array", "items": {"type": "object"}, "description": "List of {thought, action, args, observation}."},
                "final_answer": {"type": "string"},
                "allowed_tools": {"type": "array", "items": {"type": "string"}},
                "optimal_steps": {"type": "integer"},
            },
            "required": ["steps"],
        },
    },
    {
        "name": "check_grounding",
        "description": "Verify whether numbers, codes, and key terms in final_answer appear in recorded observations.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "final_answer": {"type": "string"},
                "observations": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["final_answer", "observations"],
        },
    },
    {
        "name": "parse_react_text",
        "description": "Parse raw Thought/Action/Observation/Final Answer transcript text into structured steps.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
            },
            "required": ["text"],
        },
    },
    {
        "name": "compare_trace_batch",
        "description": "Grade and rank a batch of ReAct traces by overall quality score and grounding.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "traces": {"type": "array", "items": {"type": "object"}, "description": "List of {id, steps, final_answer}."},
                "allowed_tools": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["traces"],
        },
    },
]


def _extract_numbers(text: str) -> list[str]:
    return re.findall(r"(?<![A-Za-z0-9_])\d+(?:\.\d+)?%?(?![A-Za-z0-9_])", text)


def _extract_content_terms(text: str) -> list[str]:
    ascii_words = [w.lower() for w in re.findall(r"[A-Za-z][A-Za-z0-9_-]{3,}", text) if w.lower() not in STOPWORDS]
    zh_bigrams: list[str] = []
    for run in re.findall(r"[\u4e00-\u9fff]+", text):
        if len(run) >= 2:
            for i in range(len(run) - 1):
                zh_bigrams.append(run[i : i + 2])
    return sorted(set(ascii_words + zh_bigrams))


def check_grounding(final_answer: str, observations: list[str]) -> dict[str, Any]:
    """Check whether factual claims (numbers and key terms) in final_answer are grounded."""
    if not isinstance(final_answer, str):
        raise ValueError("final_answer must be a string")
    if not isinstance(observations, list):
        raise ValueError("observations must be a list")

    obs_blob = "\n".join(str(o) for o in observations)
    obs_lower = obs_blob.lower()

    nums = _extract_numbers(final_answer)
    supported_nums = [n for n in nums if n in obs_blob]
    unsupported_nums = [n for n in nums if n not in obs_blob]

    terms = _extract_content_terms(final_answer)
    supported_terms = [t for t in terms if t in obs_lower]
    unsupported_terms = [t for t in terms if t not in obs_lower]

    num_ratio = (len(supported_nums) / len(nums)) if nums else 1.0
    term_ratio = (len(supported_terms) / len(terms)) if terms else 1.0
    grounding_score = round(0.6 * num_ratio + 0.4 * term_ratio, 4)

    return {
        "plugin_id": PLUGIN_ID,
        "grounding_score": grounding_score,
        "numbers_supported": supported_nums,
        "numbers_unsupported": unsupported_nums,
        "terms_supported_count": len(supported_terms),
        "terms_total_count": len(terms),
        "unsupported_terms_sample": unsupported_terms[:10],
    }


def grade_react_trace(
    steps: list[dict[str, Any]],
    final_answer: str | None = None,
    allowed_tools: list[str] | None = None,
    optimal_steps: int | None = None,
) -> dict[str, Any]:
    """Grade a ReAct trajectory across tool validity, grounding, duplicates, and efficiency."""
    if not isinstance(steps, list) or not steps:
        raise ValueError("steps must be a non-empty list")

    allowed = set(str(t) for t in allowed_tools) if allowed_tools is not None else None
    seen_sigs: Counter[str] = Counter()
    hallucinated_tools: list[str] = []
    missing_thoughts = 0
    missing_observations = 0
    duplicate_calls = 0
    observations: list[str] = []
    issues: list[dict[str, str]] = []

    for idx, step in enumerate(steps, start=1):
        thought = str(step.get("thought", "")).strip()
        action = str(step.get("action", "")).strip()
        args = step.get("args", {})
        obs = step.get("observation")

        if not thought:
            missing_thoughts += 1
            issues.append({"code": "MISSING_THOUGHT", "severity": "low", "step": str(idx), "message": f"Step {idx} has no thought rationale."})
        if allowed is not None and action and action not in allowed:
            hallucinated_tools.append(action)
            issues.append({"code": "HALLUCINATED_TOOL", "severity": "critical", "step": str(idx), "message": f"Step {idx} calls unknown tool '{action}'."})

        if obs is None or (isinstance(obs, str) and not obs.strip()):
            missing_observations += 1
            issues.append({"code": "MISSING_OBSERVATION", "severity": "medium", "step": str(idx), "message": f"Step {idx} lacks an observation."})
        else:
            observations.append(str(obs))

        sig_payload = f"{action}:{json.dumps(args, sort_keys=True, ensure_ascii=False, separators=(',', ':'))}"
        sig = hashlib.sha256(sig_payload.encode("utf-8")).hexdigest()[:12]
        seen_sigs[sig] += 1
        if seen_sigs[sig] > 1:
            duplicate_calls += 1
            issues.append({"code": "DUPLICATE_ACTION", "severity": "medium", "step": str(idx), "message": f"Step {idx} repeats '{action}' with identical arguments."})

    # Sub-scores in [0, 100].
    n_steps = len(steps)
    tool_validity = 100.0 if not hallucinated_tools else max(0.0, 100.0 - 45.0 * len(hallucinated_tools))
    obs_coverage = round(((n_steps - missing_observations) / n_steps) * 100.0, 2)
    thought_coverage = round(((n_steps - missing_thoughts) / n_steps) * 100.0, 2)
    non_redundancy = round(max(0.0, ((n_steps - duplicate_calls) / n_steps) * 100.0), 2)

    if optimal_steps is not None and optimal_steps > 0:
        efficiency = round(min(100.0, (optimal_steps / n_steps) * 100.0), 2)
    else:
        efficiency = round(max(40.0, non_redundancy), 2)

    grounding_res = check_grounding(final_answer, observations) if final_answer is not None else None
    grounding_pct = round(grounding_res["grounding_score"] * 100.0, 2) if grounding_res is not None else obs_coverage
    if grounding_res is not None and grounding_res["numbers_unsupported"]:
        issues.append(
            {
                "code": "UNVERIFIED_NUMBERS",
                "severity": "high",
                "step": "final",
                "message": f"Final answer cites numbers absent from observations: {grounding_res['numbers_unsupported']}.",
            }
        )

    overall = round(
        0.25 * tool_validity
        + 0.30 * grounding_pct
        + 0.15 * obs_coverage
        + 0.15 * non_redundancy
        + 0.10 * efficiency
        + 0.05 * thought_coverage,
        2,
    )
    grade = "A" if overall >= 90 else ("B" if overall >= 75 else ("C" if overall >= 60 else "D"))

    return {
        "plugin_id": PLUGIN_ID,
        "overall_score": overall,
        "grade": grade,
        "step_count": n_steps,
        "dimension_scores": {
            "tool_validity": round(tool_validity, 2),
            "grounding": grounding_pct,
            "observation_coverage": obs_coverage,
            "non_redundancy": non_redundancy,
            "efficiency": efficiency,
            "thought_coverage": thought_coverage,
        },
        "hallucinated_tools": sorted(set(hallucinated_tools)),
        "duplicate_call_count": duplicate_calls,
        "missing_observation_count": missing_observations,
        "grounding_detail": grounding_res,
        "issue_count": len(issues),
        "issues": issues,
    }


def parse_react_text(text: str) -> dict[str, Any]:
    """Parse Thought/Action/Observation/Final Answer lines into structured steps."""
    if not isinstance(text, str) or not text.strip():
        raise ValueError("text must be a non-empty string")
    steps: list[dict[str, Any]] = []
    current: dict[str, Any] = {}
    final_answer = ""

    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        m_thought = re.match(r"^Thought\s*:\s*(.*)$", stripped, re.IGNORECASE)
        m_action = re.match(r"^Action\s*:\s*([A-Za-z0-9_.-]+)(?:\((.*)\))?$", stripped, re.IGNORECASE)
        m_obs = re.match(r"^Observation\s*:\s*(.*)$", stripped, re.IGNORECASE)
        m_final = re.match(r"^Final\s+Answer\s*:\s*(.*)$", stripped, re.IGNORECASE)

        if m_final:
            if current:
                steps.append(current)
                current = {}
            final_answer = m_final.group(1).strip()
        elif m_thought:
            if current and ("action" in current or "observation" in current):
                steps.append(current)
                current = {}
            current["thought"] = m_thought.group(1).strip()
        elif m_action:
            current["action"] = m_action.group(1).strip()
            raw_args = (m_action.group(2) or "").strip()
            args_dict: dict[str, Any] = {}
            if raw_args:
                if raw_args.startswith("{"):
                    try:
                        parsed = json.loads(raw_args)
                        if isinstance(parsed, dict):
                            args_dict = parsed
                    except json.JSONDecodeError:
                        args_dict = {"raw": raw_args}
                else:
                    args_dict = {"raw": raw_args}
            current["args"] = args_dict
        elif m_obs:
            current["observation"] = m_obs.group(1).strip()
            steps.append(current)
            current = {}

    if current:
        steps.append(current)

    return {
        "plugin_id": PLUGIN_ID,
        "step_count": len(steps),
        "steps": steps,
        "final_answer": final_answer,
    }


def compare_trace_batch(
    traces: list[dict[str, Any]],
    allowed_tools: list[str] | None = None,
) -> dict[str, Any]:
    """Grade and rank multiple ReAct traces."""
    if not isinstance(traces, list) or not traces:
        raise ValueError("traces must be a non-empty list")
    rows = []
    for idx, tr in enumerate(traces):
        tid = str(tr.get("id", f"trace_{idx + 1}"))
        graded = grade_react_trace(
            steps=tr["steps"],
            final_answer=tr.get("final_answer"),
            allowed_tools=allowed_tools,
            optimal_steps=tr.get("optimal_steps"),
        )
        rows.append(
            {
                "id": tid,
                "overall_score": graded["overall_score"],
                "grade": graded["grade"],
                "grounding": graded["dimension_scores"]["grounding"],
                "step_count": graded["step_count"],
                "hallucinated_tools": graded["hallucinated_tools"],
                "issue_count": graded["issue_count"],
            }
        )
    rows.sort(key=lambda r: (-r["overall_score"], r["step_count"], r["id"]))
    return {
        "plugin_id": PLUGIN_ID,
        "trace_count": len(rows),
        "mean_score": round(statistics.mean(r["overall_score"] for r in rows), 2),
        "best_trace": rows[0]["id"],
        "ranking": rows,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "grade_react_trace":
        return grade_react_trace(
            steps=args["steps"],
            final_answer=args.get("final_answer"),
            allowed_tools=args.get("allowed_tools"),
            optimal_steps=args.get("optimal_steps"),
        )
    if name == "check_grounding":
        return check_grounding(final_answer=args["final_answer"], observations=args["observations"])
    if name == "parse_react_text":
        return parse_react_text(text=args["text"])
    if name == "compare_trace_batch":
        return compare_trace_batch(traces=args["traces"], allowed_tools=args.get("allowed_tools"))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool invocation."""
    parser = argparse.ArgumentParser(description="ReAct Thought-Action-Observation Grader CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tool specs")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments object for the tool")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>")
    parsed_args = json.loads(ns.args)
    result = handle_tool_call(ns.tool, parsed_args)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
