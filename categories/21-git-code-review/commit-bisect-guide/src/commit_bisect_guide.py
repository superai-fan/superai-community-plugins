"""Regression Triage & Bisect Strategy Guide (commit-bisect-guide).

Pure Python 3.12 stdlib implementation providing:
- Commit DAG normalization and reachability range extraction
- Stack-trace, test-name, keyword, and churn-based suspect commit ranking
- Skip-aware binary-search bisect strategy planner with step/cost estimates
- Interactive stateful bisect session tracker (good / bad / skip / reset)
"""

from __future__ import annotations

import argparse
from collections import deque
import json
import math
import re
from typing import Any

PLUGIN_ID = "superai-commit-bisect-guide"


def _norm_path(path: str) -> str:
    cleaned = path.replace("\\", "/").strip()
    while cleaned.startswith("./"):
        cleaned = cleaned[2:]
    return cleaned.lstrip("/")


def _normalize_commits(commits: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    if not isinstance(commits, list) or not commits:
        raise ValueError("'commits' must be a non-empty list of commit objects.")
    commit_map: dict[str, dict[str, Any]] = {}
    for idx, raw in enumerate(commits):
        if not isinstance(raw, dict):
            raise ValueError(f"Commit entry at index {idx} must be an object.")
        sha = str(raw.get("sha", "")).strip()
        if not sha:
            raise ValueError(f"Commit entry at index {idx} is missing 'sha'.")
        parents = [str(p).strip() for p in (raw.get("parents") or []) if str(p).strip()]
        files = [_norm_path(str(f)) for f in (raw.get("files") or []) if str(f).strip()]
        commit_map[sha] = {
            "sha": sha,
            "parents": parents,
            "subject": str(raw.get("subject") or ""),
            "files": files,
            "author": str(raw.get("author") or ""),
            "lines_changed": int(raw.get("lines_changed", 0) or 0),
            "testable": bool(raw.get("testable", True)),
            "timestamp": str(raw.get("timestamp") or ""),
            "order": idx,
        }
    return commit_map


def _ancestors(commit_map: dict[str, dict[str, Any]], start: str) -> set[str]:
    visited: set[str] = set()
    queue: deque[str] = deque([start])
    while queue:
        sha = queue.popleft()
        if sha in visited or sha not in commit_map:
            continue
        visited.add(sha)
        for parent in commit_map[sha]["parents"]:
            if parent not in visited:
                queue.append(parent)
    return visited


def _first_parent_chain(
    commit_map: dict[str, dict[str, Any]],
    good: str,
    bad: str,
) -> list[str]:
    chain: list[str] = []
    cur: str | None = bad
    seen: set[str] = set()
    while cur and cur in commit_map and cur not in seen:
        seen.add(cur)
        chain.append(cur)
        if cur == good:
            break
        parents = commit_map[cur]["parents"]
        cur = parents[0] if parents else None
    chain.reverse()
    return [sha for sha in chain if sha != good]


def _extract_range(
    commit_map: dict[str, dict[str, Any]],
    good: str,
    bad: str,
    first_parent_only: bool = False,
) -> list[str]:
    if good not in commit_map:
        raise ValueError(f"Good commit '{good}' not found in commit list.")
    if bad not in commit_map:
        raise ValueError(f"Bad commit '{bad}' not found in commit list.")
    if good == bad:
        raise ValueError("'good' and 'bad' commits must be distinct.")

    good_anc = _ancestors(commit_map, good)
    bad_anc = _ancestors(commit_map, bad)
    if good not in bad_anc:
        raise ValueError(f"Good commit '{good}' is not an ancestor of bad commit '{bad}'.")

    if first_parent_only:
        chain = _first_parent_chain(commit_map, good, bad)
        if chain:
            return chain

    candidates = [sha for sha in bad_anc if sha not in good_anc]
    order_index: dict[str, int] = {}
    topo: list[str] = []
    cand_set = set(candidates)

    in_degree = {sha: 0 for sha in cand_set}
    children: dict[str, list[str]] = {sha: [] for sha in cand_set}
    for sha in cand_set:
        for parent in commit_map[sha]["parents"]:
            if parent in cand_set:
                in_degree[sha] += 1
                children[parent].append(sha)

    ready = sorted(
        [sha for sha, deg in in_degree.items() if deg == 0],
        key=lambda s: commit_map[s]["order"],
    )
    queue: deque[str] = deque(ready)
    while queue:
        node = queue.popleft()
        order_index[node] = len(topo)
        topo.append(node)
        for ch in sorted(children[node], key=lambda s: commit_map[s]["order"]):
            in_degree[ch] -= 1
            if in_degree[ch] == 0:
                queue.append(ch)

    if len(topo) < len(candidates):
        missing = sorted(cand_set - set(topo), key=lambda s: commit_map[s]["order"])
        topo.extend(missing)
    return topo


def _extract_trace_paths(stack_trace: str) -> list[str]:
    paths: list[str] = []
    for match in re.finditer(r'File "([^"]+)"|([A-Za-z0-9_./-]+\.[A-Za-z0-9]+):\d+', stack_trace):
        raw = match.group(1) or match.group(2)
        norm = _norm_path(raw)
        if norm and norm not in paths:
            paths.append(norm)
    return paths


def _tokenize_keywords(text: str) -> set[str]:
    return {tok for tok in re.findall(r"[A-Za-z0-9_]{3,}", text.lower()) if tok not in {"the", "and", "for", "with", "line", "file", "error"}}


def rank_suspect_commits(
    commits: list[dict[str, Any]],
    stack_trace: str = "",
    error_keywords: list[str] | None = None,
    failing_tests: list[str] | None = None,
    good: str | None = None,
    bad: str | None = None,
) -> dict[str, Any]:
    """Rank commits by likelihood of introducing a regression using trace and metadata signals."""
    commit_map = _normalize_commits(commits)
    if good and bad:
        scope_shas = _extract_range(commit_map, good=good, bad=bad)
    else:
        scope_shas = list(commit_map.keys())

    trace_paths = _extract_trace_paths(stack_trace)
    trace_basenames = {p.rsplit("/", 1)[-1] for p in trace_paths}
    kw_set = {k.lower().strip() for k in (error_keywords or []) if str(k).strip()}
    kw_set |= _tokenize_keywords(stack_trace)
    test_tokens: set[str] = set()
    for tname in failing_tests or []:
        test_tokens |= _tokenize_keywords(str(tname))

    ranked: list[dict[str, Any]] = []
    for sha in scope_shas:
        info = commit_map[sha]
        score = 0.0
        evidence: list[str] = []

        matched_files: list[str] = []
        for fpath in info["files"]:
            fname = fpath.rsplit("/", 1)[-1]
            if any(fpath == tp or fpath.endswith("/" + tp) or tp.endswith("/" + fpath) for tp in trace_paths):
                score += 4.0
                matched_files.append(fpath)
            elif fname in trace_basenames:
                score += 2.0
                matched_files.append(fpath)
        if matched_files:
            evidence.append(f"Touched stack-trace file(s): {', '.join(matched_files[:5])}")

        subject_lower = info["subject"].lower()
        file_blob = " ".join(info["files"]).lower()
        hit_kw = sorted(kw for kw in kw_set if kw in subject_lower or kw in file_blob)
        if hit_kw:
            score += min(3.0, len(hit_kw) * 0.75)
            evidence.append(f"Matched keyword(s): {', '.join(hit_kw[:5])}")

        hit_tests = sorted(tok for tok in test_tokens if tok in subject_lower or tok in file_blob)
        if hit_tests:
            score += min(2.0, len(hit_tests) * 0.6)
            evidence.append(f"Related to failing test token(s): {', '.join(hit_tests[:5])}")

        if info["lines_changed"] >= 200:
            score += 0.8
            evidence.append(f"Large diff ({info['lines_changed']} lines)")
        elif info["lines_changed"] >= 50:
            score += 0.4
            evidence.append(f"Moderate diff ({info['lines_changed']} lines)")

        if len(info["parents"]) > 1:
            score += 0.3
            evidence.append("Merge commit spans multiple parent changes")

        ranked.append(
            {
                "sha": sha,
                "subject": info["subject"],
                "author": info["author"],
                "score": round(score, 3),
                "testable": info["testable"],
                "evidence": evidence,
            }
        )

    ranked.sort(key=lambda item: (-item["score"], item["sha"]))
    max_score = ranked[0]["score"] if ranked else 0.0
    for item in ranked:
        item["confidence"] = round(item["score"] / max_score, 3) if max_score > 0 else 0.0

    return {
        "evaluated_count": len(ranked),
        "trace_paths_detected": trace_paths,
        "top_suspect": ranked[0]["sha"] if ranked else None,
        "suspects": ranked,
    }


def _pick_midpoint(candidates: list[str], skipped: set[str], untestable: set[str]) -> str | None:
    """Choose the testable candidate closest to the center index."""
    if not candidates:
        return None
    if len(candidates) == 1:
        return candidates[0] if candidates[0] not in skipped else None

    target = (len(candidates) - 1) / 2.0
    usable = [
        (abs(idx - target), idx, sha)
        for idx, sha in enumerate(candidates)
        if sha not in skipped and sha not in untestable
    ]
    if not usable:
        usable = [
            (abs(idx - target), idx, sha)
            for idx, sha in enumerate(candidates)
            if sha not in skipped
        ]
    if not usable:
        return None
    usable.sort(key=lambda item: (item[0], item[1]))
    return usable[0][2]


def plan_bisect_strategy(
    commits: list[dict[str, Any]],
    good: str,
    bad: str,
    skip_shas: list[str] | None = None,
    first_parent_only: bool = False,
    seconds_per_test: float = 30.0,
) -> dict[str, Any]:
    """Generate a skip-aware binary-search bisect plan and step/duration estimates."""
    commit_map = _normalize_commits(commits)
    candidates = _extract_range(commit_map, good=good, bad=bad, first_parent_only=first_parent_only)
    skipped_set = set(skip_shas or [])
    untestable_set = {sha for sha in candidates if not commit_map[sha]["testable"]}
    effective_skip = skipped_set | untestable_set

    testable_candidates = [sha for sha in candidates if sha not in effective_skip]
    total_count = len(candidates)
    testable_count = len(testable_candidates)
    worst_case_steps = math.ceil(math.log2(testable_count)) if testable_count > 1 else (1 if testable_count == 1 else 0)
    expected_steps = round(math.log2(testable_count + 1), 2) if testable_count > 0 else 0.0

    first_pick = _pick_midpoint(candidates, skipped_set, untestable_set)
    commands = [
        "git bisect start",
        f"git bisect bad {bad}",
        f"git bisect good {good}",
    ]
    for sha in sorted(skipped_set):
        commands.append(f"git bisect skip {sha}")

    return {
        "good": good,
        "bad": bad,
        "total_commits_in_range": total_count,
        "testable_commits": testable_count,
        "skipped_or_untestable": sorted(effective_skip & set(candidates)),
        "recommended_first_commit": first_pick,
        "first_parent_only": first_parent_only,
        "expected_steps": expected_steps,
        "worst_case_steps": worst_case_steps,
        "estimated_duration_seconds": round(expected_steps * max(seconds_per_test, 0.0), 1),
        "candidates": candidates,
        "suggested_commands": commands,
    }


def create_bisect_session(
    commits: list[dict[str, Any]],
    good: str,
    bad: str,
    skip_shas: list[str] | None = None,
    first_parent_only: bool = False,
) -> dict[str, Any]:
    """Create a stateful interactive bisect session tracking candidates and verdicts."""
    plan = plan_bisect_strategy(
        commits=commits,
        good=good,
        bad=bad,
        skip_shas=skip_shas,
        first_parent_only=first_parent_only,
    )
    commit_map = _normalize_commits(commits)
    untestable = sorted(sha for sha in plan["candidates"] if not commit_map[sha]["testable"])
    current = plan["recommended_first_commit"]
    status = "active" if current is not None else "ambiguous"
    if len(plan["candidates"]) == 1 and current is not None:
        status = "active"

    return {
        "status": status,
        "good": good,
        "bad": bad,
        "candidates": plan["candidates"],
        "untestable": untestable,
        "skipped": sorted(set(skip_shas or [])),
        "tested": {},
        "current": current,
        "culprit": None,
        "step": 0,
        "remaining_steps": plan["worst_case_steps"],
    }


def advance_bisect_session(
    session: dict[str, Any],
    verdict: str,
    commit: str | None = None,
) -> dict[str, Any]:
    """Advance an interactive bisect session using verdict ('good', 'bad', 'skip', 'reset')."""
    if not isinstance(session, dict):
        raise ValueError("'session' must be a dict produced by create_bisect_session.")
    action = str(verdict).strip().lower()
    if action not in {"good", "bad", "skip", "reset"}:
        raise ValueError(f"Unsupported verdict '{verdict}'; expected good, bad, skip, or reset.")

    candidates = list(session.get("candidates") or [])
    skipped = set(session.get("skipped") or [])
    untestable = set(session.get("untestable") or [])
    tested = dict(session.get("tested") or {})
    target = str(commit or session.get("current") or "").strip()
    step = int(session.get("step", 0))

    if action == "reset":
        return {
            **session,
            "status": "reset",
            "current": None,
            "culprit": None,
            "remaining_steps": 0,
        }

    if not target or target not in candidates:
        raise ValueError(f"Commit '{target}' is not in the active candidate range.")

    idx = candidates.index(target)
    step += 1
    tested[target] = action

    if action == "good":
        candidates = candidates[idx + 1 :]
        good_ref = target
        bad_ref = session["bad"]
    elif action == "bad":
        candidates = candidates[: idx + 1]
        good_ref = session["good"]
        bad_ref = target
    else:
        skipped.add(target)
        good_ref = session["good"]
        bad_ref = session["bad"]

    culprit: str | None = None
    if len(candidates) == 1 and candidates[0] in tested and tested[candidates[0]] == "bad":
        status = "found"
        culprit = candidates[0]
        next_commit = None
        remaining_steps = 0
    elif len(candidates) == 1 and action == "good":
        status = "found"
        culprit = candidates[0]
        next_commit = None
        remaining_steps = 0
    elif not candidates:
        status = "inconclusive"
        next_commit = None
        remaining_steps = 0
    else:
        next_commit = _pick_midpoint(candidates, skipped, untestable)
        if next_commit is None:
            status = "ambiguous"
            remaining_steps = 0
        else:
            testable_left = sum(1 for sha in candidates if sha not in skipped and sha not in untestable)
            remaining_steps = math.ceil(math.log2(max(testable_left, 1))) if testable_left > 1 else 1
            status = "active"

    return {
        "status": status,
        "good": good_ref,
        "bad": bad_ref,
        "candidates": candidates,
        "untestable": sorted(untestable),
        "skipped": sorted(skipped),
        "tested": tested,
        "current": next_commit,
        "culprit": culprit,
        "step": step,
        "remaining_steps": remaining_steps,
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "rank_suspect_commits",
        "description": "Rank suspect commits in a DAG using stack-trace paths, keywords, failing tests, and churn.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "commits": {"type": "array"},
                "stack_trace": {"type": "string", "default": ""},
                "error_keywords": {"type": "array", "items": {"type": "string"}},
                "failing_tests": {"type": "array", "items": {"type": "string"}},
                "good": {"type": ["string", "null"]},
                "bad": {"type": ["string", "null"]},
            },
            "required": ["commits"],
        },
    },
    {
        "name": "plan_bisect_strategy",
        "description": "Build a skip-aware binary-search bisect plan between good and bad commits with cost estimates.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "commits": {"type": "array"},
                "good": {"type": "string"},
                "bad": {"type": "string"},
                "skip_shas": {"type": "array", "items": {"type": "string"}},
                "first_parent_only": {"type": "boolean", "default": False},
                "seconds_per_test": {"type": "number", "default": 30.0},
            },
            "required": ["commits", "good", "bad"],
        },
    },
    {
        "name": "create_bisect_session",
        "description": "Initialize an interactive bisect session and pick the optimal first midpoint commit.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "commits": {"type": "array"},
                "good": {"type": "string"},
                "bad": {"type": "string"},
                "skip_shas": {"type": "array", "items": {"type": "string"}},
                "first_parent_only": {"type": "boolean", "default": False},
            },
            "required": ["commits", "good", "bad"],
        },
    },
    {
        "name": "advance_bisect_session",
        "description": "Advance a bisect session with a verdict ('good', 'bad', 'skip', 'reset').",
        "inputSchema": {
            "type": "object",
            "properties": {
                "session": {"type": "object"},
                "verdict": {"type": "string", "enum": ["good", "bad", "skip", "reset"]},
                "commit": {"type": ["string", "null"]},
            },
            "required": ["session", "verdict"],
        },
    },
]


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")

    if name == "rank_suspect_commits":
        return rank_suspect_commits(
            commits=args["commits"],
            stack_trace=str(args.get("stack_trace", "")),
            error_keywords=args.get("error_keywords"),
            failing_tests=args.get("failing_tests"),
            good=args.get("good"),
            bad=args.get("bad"),
        )
    if name == "plan_bisect_strategy":
        return plan_bisect_strategy(
            commits=args["commits"],
            good=args["good"],
            bad=args["bad"],
            skip_shas=args.get("skip_shas"),
            first_parent_only=bool(args.get("first_parent_only", False)),
            seconds_per_test=float(args.get("seconds_per_test", 30.0)),
        )
    if name == "create_bisect_session":
        return create_bisect_session(
            commits=args["commits"],
            good=args["good"],
            bad=args["bad"],
            skip_shas=args.get("skip_shas"),
            first_parent_only=bool(args.get("first_parent_only", False)),
        )
    if name == "advance_bisect_session":
        return advance_bisect_session(
            session=args["session"],
            verdict=args["verdict"],
            commit=args.get("commit"),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool / --args."""
    parser = argparse.ArgumentParser(description="Regression Triage & Bisect Strategy Guide MCP plugin")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specifications as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON string of tool arguments.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>.")
    parsed_args = json.loads(ns.args)
    result = handle_tool_call(ns.tool, parsed_args)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
