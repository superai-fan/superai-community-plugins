"""Structured multi-agent debate and judge framework (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
from collections import defaultdict
import json
import re
import sys
from typing import Any, Callable

PLUGIN_ID = "superai-multi-agent-debate"
DEFAULT_RUBRIC_WEIGHTS: dict[str, float] = {
    "clarity": 0.25,
    "evidence": 0.30,
    "coherence": 0.20,
    "rebuttal_strength": 0.25,
}
VALID_ROLES = ("proponent", "opponent", "critic")
VALID_RELATIONS = ("supports", "rebuts", "concedes")
EVIDENCE_MARKERS = re.compile(
    r"\b(data|metric|benchmark|study|evidence|percent|measured|because|therefore|since|source)\b|\d+%",
    re.IGNORECASE,
)
REBUTTAL_MARKERS = re.compile(
    r"\b(however|nevertheless|conversely|rebut|counter|refute|flaw|overlooks|contradicts|yet|instead)\b",
    re.IGNORECASE,
)
COHERENCE_MARKERS = re.compile(
    r"\b(first|second|third|therefore|thus|consequently|finally|in summary|moreover|furthermore)\b",
    re.IGNORECASE,
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "run_debate",
        "description": "Orchestrate proponent/opponent/critic rounds, build the claim graph, score rubrics, and synthesize a verdict.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "topic": {"type": "string", "minLength": 1},
                "rounds": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "round": {"type": "integer", "minimum": 1},
                            "role": {"type": "string", "enum": list(VALID_ROLES)},
                            "agent": {"type": "string"},
                            "statement": {"type": "string"},
                            "claims": {"type": "array", "items": {"type": "object"}},
                            "scores": {"type": "object"},
                        },
                        "required": ["role", "statement"],
                    },
                },
                "rubric_weights": {"type": "object"},
                "max_rounds": {"type": "integer", "minimum": 1, "maximum": 20},
                "tie_threshold": {"type": "number", "minimum": 0.0, "maximum": 10.0},
            },
            "required": ["topic", "rounds"],
        },
    },
    {
        "name": "build_claim_graph",
        "description": "Validate debate claims and relations, detect cycles, dangling references, and unrebutted claims.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "claims": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["claims"],
        },
    },
    {
        "name": "score_debate_verdict",
        "description": "Score proponent and opponent statements against weighted rubrics and return a judge verdict.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "topic": {"type": "string"},
                "proponent_statements": {"type": "array", "items": {"type": "string"}},
                "opponent_statements": {"type": "array", "items": {"type": "string"}},
                "critic_notes": {"type": "array", "items": {"type": "string"}},
                "rubric_weights": {"type": "object"},
                "tie_threshold": {"type": "number", "minimum": 0.0, "maximum": 10.0},
            },
            "required": ["proponent_statements", "opponent_statements"],
        },
    },
]


def _normalize_weights(weights: dict[str, Any] | None) -> dict[str, float]:
    raw = dict(DEFAULT_RUBRIC_WEIGHTS)
    if weights is not None:
        if not isinstance(weights, dict):
            raise ValueError("rubric_weights must be an object")
        for key, val in weights.items():
            if not isinstance(val, (int, float)) or isinstance(val, bool) or val < 0:
                raise ValueError(f"Invalid rubric weight for '{key}'")
            raw[str(key)] = float(val)
    total = sum(raw.values())
    if total <= 0:
        raise ValueError("rubric_weights must sum to a positive number")
    return {k: v / total for k, v in raw.items()}


def _score_statement_heuristic(text: str, is_later_round: bool = False) -> dict[str, float]:
    cleaned = text.strip()
    words = re.findall(r"[\w\u4e00-\u9fff]+", cleaned)
    word_count = len(words)
    sentences = [s for s in re.split(r"[.!?。！？]+", cleaned) if s.strip()]
    avg_sentence = word_count / max(len(sentences), 1)
    if word_count == 0:
        return {"clarity": 0.0, "evidence": 0.0, "coherence": 0.0, "rebuttal_strength": 0.0}

    clarity = 10.0 if 8 <= avg_sentence <= 24 else max(4.0, 10.0 - abs(avg_sentence - 16.0) * 0.25)
    if word_count < 6:
        clarity = min(clarity, 5.0)
    evidence_hits = len(EVIDENCE_MARKERS.findall(cleaned))
    evidence = min(10.0, 3.5 + evidence_hits * 1.8)
    coherence_hits = len(COHERENCE_MARKERS.findall(cleaned))
    coherence = min(10.0, 4.5 + coherence_hits * 1.5 + (1.0 if len(sentences) >= 2 else 0.0))
    rebut_hits = len(REBUTTAL_MARKERS.findall(cleaned))
    base_rebut = 4.0 if is_later_round else 3.5
    rebuttal = min(10.0, base_rebut + rebut_hits * 2.0)
    return {
        "clarity": round(clarity, 2),
        "evidence": round(evidence, 2),
        "coherence": round(coherence, 2),
        "rebuttal_strength": round(rebuttal, 2),
    }


def _build_claim_graph_impl(claims: list[dict[str, Any]]) -> dict[str, Any]:
    if not isinstance(claims, list):
        raise ValueError("claims must be a list")
    nodes: dict[str, dict[str, Any]] = {}
    duplicate_ids: list[str] = []
    edges: list[dict[str, str]] = []
    dangling_refs: list[dict[str, str]] = []

    for idx, item in enumerate(claims, start=1):
        if not isinstance(item, dict):
            raise ValueError(f"claim at index {idx - 1} must be an object")
        cid = str(item.get("id") or f"C{idx}").strip()
        if cid in nodes:
            duplicate_ids.append(cid)
        role = str(item.get("role", "proponent")).strip().lower()
        if role not in VALID_ROLES:
            raise ValueError(f"invalid claim role '{role}' on claim '{cid}'")
        nodes[cid] = {
            "id": cid,
            "role": role,
            "text": str(item.get("text", "")).strip(),
            "round": int(item.get("round", 1)),
            "supports": list(item.get("supports") or []),
            "rebuts": list(item.get("rebuts") or []),
            "concedes": list(item.get("concedes") or []),
        }

    adj: dict[str, list[str]] = defaultdict(list)
    rebutted_ids: set[str] = set()
    supported_counts: dict[str, int] = defaultdict(int)
    rebutted_counts: dict[str, int] = defaultdict(int)
    for cid, node in nodes.items():
        for rel in VALID_RELATIONS:
            for target in node[rel]:
                tid = str(target).strip()
                if tid not in nodes:
                    dangling_refs.append({"from": cid, "relation": rel, "target": tid})
                else:
                    edges.append({"from": cid, "to": tid, "relation": rel})
                    adj[cid].append(tid)
                    if rel == "rebuts":
                        rebutted_ids.add(tid)
                        rebutted_counts[tid] += 1
                    elif rel == "supports":
                        supported_counts[tid] += 1

    cycles: list[list[str]] = []
    state: dict[str, int] = {}
    stack: list[str] = []

    def dfs(u: str) -> None:
        state[u] = 1
        stack.append(u)
        for v in adj.get(u, []):
            v_state = state.get(v, 0)
            if v_state == 0:
                dfs(v)
            elif v_state == 1 and v in stack:
                cycles.append(stack[stack.index(v):] + [v])
        stack.pop()
        state[u] = 2

    for nid in nodes:
        if state.get(nid, 0) == 0:
            dfs(nid)

    unrebutted = [
        nid for nid, n in nodes.items()
        if n["role"] in ("proponent", "opponent") and nid not in rebutted_ids
    ]
    net_support = {
        nid: supported_counts[nid] - rebutted_counts[nid]
        for nid in nodes
    }
    return {
        "node_count": len(nodes),
        "edge_count": len(edges),
        "nodes": [
            {
                "id": nid,
                "role": n["role"],
                "round": n["round"],
                "text": n["text"],
                "net_support": net_support[nid],
            }
            for nid, n in nodes.items()
        ],
        "edges": edges,
        "duplicate_ids": duplicate_ids,
        "dangling_refs": dangling_refs,
        "cycles": cycles,
        "unrebutted_claims": unrebutted,
        "valid": not duplicate_ids and not dangling_refs and not cycles,
    }


def _aggregate_side_scores(
    entries: list[dict[str, float]],
    weights: dict[str, float],
) -> tuple[dict[str, float], float]:
    if not entries:
        zero_map = {k: 0.0 for k in weights}
        return zero_map, 0.0
    means: dict[str, float] = {}
    for key in weights:
        vals = [e.get(key, 0.0) for e in entries]
        means[key] = round(sum(vals) / len(vals), 2)
    weighted = round(sum(means[k] * weights[k] for k in weights), 3)
    return means, weighted


def _synthesize_verdict(
    topic: str,
    pro_score: float,
    opp_score: float,
    tie_threshold: float,
    critic_notes: list[str],
    unrebutted_by_role: dict[str, int] | None = None,
) -> dict[str, Any]:
    margin = round(abs(pro_score - opp_score), 3)
    if margin <= tie_threshold:
        winner = "tie"
        summary = f"Debate on '{topic}' ended in a close tie (margin {margin:.3f} <= {tie_threshold:.3f})."
    elif pro_score > opp_score:
        winner = "proponent"
        summary = f"Proponent wins '{topic}' with weighted score {pro_score:.3f} vs {opp_score:.3f} (margin {margin:.3f})."
    else:
        winner = "opponent"
        summary = f"Opponent wins '{topic}' with weighted score {opp_score:.3f} vs {pro_score:.3f} (margin {margin:.3f})."

    tie_break = None
    if winner == "tie" and unrebutted_by_role:
        pro_u = unrebutted_by_role.get("proponent", 0)
        opp_u = unrebutted_by_role.get("opponent", 0)
        if pro_u > opp_u:
            tie_break = "proponent_more_unrebutted_claims"
        elif opp_u > pro_u:
            tie_break = "opponent_more_unrebutted_claims"
        else:
            tie_break = "balanced_unrebutted_claims"

    return {
        "winner": winner,
        "margin": margin,
        "proponent_total": pro_score,
        "opponent_total": opp_score,
        "tie_break": tie_break,
        "critic_note_count": len(critic_notes),
        "summary": summary,
    }


def _run_debate_impl(args: dict[str, Any]) -> dict[str, Any]:
    topic = str(args.get("topic", "")).strip()
    if not topic:
        raise ValueError("topic must be a non-empty string")
    rounds = args.get("rounds")
    if not isinstance(rounds, list) or not rounds:
        raise ValueError("rounds must be a non-empty list")
    max_rounds = int(args.get("max_rounds", 10))
    if max_rounds < 1:
        raise ValueError("max_rounds must be >= 1")
    tie_threshold = float(args.get("tie_threshold", 0.25))
    weights = _normalize_weights(args.get("rubric_weights"))

    transcript: list[dict[str, Any]] = []
    all_claims: list[dict[str, Any]] = []
    role_scores: dict[str, list[dict[str, float]]] = {"proponent": [], "opponent": []}
    critic_notes: list[str] = []

    for idx, entry in enumerate(rounds, start=1):
        if not isinstance(entry, dict):
            raise ValueError(f"round entry {idx} must be an object")
        role = str(entry.get("role", "")).strip().lower()
        if role not in VALID_ROLES:
            raise ValueError(f"unsupported role '{role}'")
        round_no = int(entry.get("round", idx))
        if round_no > max_rounds:
            break
        statement = str(entry.get("statement", "")).strip()
        if not statement:
            raise ValueError(f"statement for entry {idx} cannot be empty")
        agent_name = str(entry.get("agent") or f"{role}-agent").strip()

        raw_scores = entry.get("scores")
        if isinstance(raw_scores, dict) and raw_scores:
            entry_scores = {
                k: round(max(0.0, min(10.0, float(raw_scores.get(k, 0.0)))), 2)
                for k in weights
            }
        else:
            entry_scores = _score_statement_heuristic(statement, is_later_round=round_no > 1)

        if role in role_scores:
            role_scores[role].append(entry_scores)
        else:
            critic_notes.append(statement)

        provided_claims = entry.get("claims") or []
        if provided_claims:
            for c_idx, claim in enumerate(provided_claims, start=1):
                c_copy = dict(claim)
                c_copy.setdefault("id", f"R{round_no}-{role[0].upper()}{c_idx}")
                c_copy.setdefault("role", role)
                c_copy.setdefault("round", round_no)
                c_copy.setdefault("text", statement)
                all_claims.append(c_copy)
        else:
            all_claims.append({
                "id": f"R{round_no}-{role[0].upper()}{idx}",
                "role": role,
                "round": round_no,
                "text": statement[:160],
            })

        transcript.append({
            "index": idx,
            "round": round_no,
            "role": role,
            "agent": agent_name,
            "statement": statement,
            "scores": entry_scores,
        })

    if not transcript:
        raise ValueError("no debate entries fell within max_rounds")

    graph = _build_claim_graph_impl(all_claims)
    pro_means, pro_total = _aggregate_side_scores(role_scores["proponent"], weights)
    opp_means, opp_total = _aggregate_side_scores(role_scores["opponent"], weights)
    unrebutted_by_role = {
        "proponent": sum(
            1 for n in graph["nodes"] if n["id"] in graph["unrebutted_claims"] and n["role"] == "proponent"
        ),
        "opponent": sum(
            1 for n in graph["nodes"] if n["id"] in graph["unrebutted_claims"] and n["role"] == "opponent"
        ),
    }
    verdict = _synthesize_verdict(topic, pro_total, opp_total, tie_threshold, critic_notes, unrebutted_by_role)
    return {
        "topic": topic,
        "weights": {k: round(v, 4) for k, v in weights.items()},
        "turns_processed": len(transcript),
        "transcript": transcript,
        "claim_graph": graph,
        "rubric_breakdown": {
            "proponent": {"means": pro_means, "weighted_total": pro_total},
            "opponent": {"means": opp_means, "weighted_total": opp_total},
        },
        "critic_notes": critic_notes,
        "verdict": verdict,
    }


def run_debate_session(
    topic: str,
    proponent_fn: Callable[[str, int, list[dict[str, Any]]], str],
    opponent_fn: Callable[[str, int, list[dict[str, Any]]], str],
    critic_fn: Callable[[str, int, list[dict[str, Any]]], str] | None = None,
    num_rounds: int = 2,
    rubric_weights: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Run a callback-driven debate session using pluggable agent functions."""
    if num_rounds < 1:
        raise ValueError("num_rounds must be >= 1")
    history: list[dict[str, Any]] = []
    for r in range(1, num_rounds + 1):
        p_stmt = proponent_fn(topic, r, list(history))
        history.append({"round": r, "role": "proponent", "statement": p_stmt})
        o_stmt = opponent_fn(topic, r, list(history))
        history.append({"round": r, "role": "opponent", "statement": o_stmt})
        if critic_fn is not None:
            c_stmt = critic_fn(topic, r, list(history))
            history.append({"round": r, "role": "critic", "statement": c_stmt})
    return _run_debate_impl({
        "topic": topic,
        "rounds": history,
        "max_rounds": num_rounds,
        "rubric_weights": rubric_weights,
    })


def _score_debate_verdict_impl(args: dict[str, Any]) -> dict[str, Any]:
    topic = str(args.get("topic", "Untitled Debate")).strip() or "Untitled Debate"
    pro_stmts = args.get("proponent_statements")
    opp_stmts = args.get("opponent_statements")
    if not isinstance(pro_stmts, list) or not isinstance(opp_stmts, list):
        raise ValueError("proponent_statements and opponent_statements must be lists")
    critic_notes = [str(n) for n in (args.get("critic_notes") or [])]
    weights = _normalize_weights(args.get("rubric_weights"))
    tie_threshold = float(args.get("tie_threshold", 0.25))

    pro_scores = [_score_statement_heuristic(str(s), idx > 0) for idx, s in enumerate(pro_stmts)]
    opp_scores = [_score_statement_heuristic(str(s), idx > 0) for idx, s in enumerate(opp_stmts)]
    pro_means, pro_total = _aggregate_side_scores(pro_scores, weights)
    opp_means, opp_total = _aggregate_side_scores(opp_scores, weights)
    verdict = _synthesize_verdict(topic, pro_total, opp_total, tie_threshold, critic_notes)
    return {
        "topic": topic,
        "weights": {k: round(v, 4) for k, v in weights.items()},
        "proponent": {"means": pro_means, "weighted_total": pro_total, "turns": len(pro_stmts)},
        "opponent": {"means": opp_means, "weighted_total": opp_total, "turns": len(opp_stmts)},
        "verdict": verdict,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call for multi-agent-debate."""
    args = arguments if isinstance(arguments, dict) else {}
    try:
        if tool_name == "run_debate":
            return {"ok": True, "result": _run_debate_impl(args)}
        if tool_name == "build_claim_graph":
            return {"ok": True, "result": _build_claim_graph_impl(args.get("claims", []))}
        if tool_name == "score_debate_verdict":
            return {"ok": True, "result": _score_debate_verdict_impl(args)}
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except (ValueError, TypeError, KeyError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Multi-Agent Debate MCP plugin")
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
