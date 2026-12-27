"""Offline pure-Python token-decoding and sampling simulator."""

from __future__ import annotations

import argparse
import json
import math
import random
import sys
from typing import Any

PLUGIN_ID = "superai-beam-search-sim"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "apply_sampling_filters",
        "description": "Apply temperature, repetition penalty, top-k, top-p, and min-p filters to one logit vector.",
        "inputSchema": {
            "type": "object",
            "required": ["logits"],
            "properties": {
                "logits": {"type": "array", "items": {"type": "number"}},
                "vocab": {"type": "array", "items": {"type": "string"}},
                "temperature": {"type": "number", "default": 1.0},
                "top_k": {"type": "integer"},
                "top_p": {"type": "number"},
                "min_p": {"type": "number"},
                "repetition_penalty": {"type": "number", "default": 1.0},
                "seen_ids": {"type": "array", "items": {"type": "integer"}},
            },
        },
    },
    {
        "name": "decode_greedy",
        "description": "Run greedy token decoding over a matrix of step logit vectors.",
        "inputSchema": {
            "type": "object",
            "required": ["logit_steps"],
            "properties": {
                "logit_steps": {"type": "array", "items": {"type": "array"}},
                "vocab": {"type": "array", "items": {"type": "string"}},
                "eos_id": {"type": "integer"},
                "repetition_penalty": {"type": "number", "default": 1.0},
            },
        },
    },
    {
        "name": "decode_beam_search",
        "description": "Run beam search decoding with length penalty and EOS termination.",
        "inputSchema": {
            "type": "object",
            "required": ["logit_steps"],
            "properties": {
                "logit_steps": {"type": "array", "items": {"type": "array"}},
                "vocab": {"type": "array", "items": {"type": "string"}},
                "beam_width": {"type": "integer", "default": 2},
                "length_penalty": {"type": "number", "default": 0.6},
                "eos_id": {"type": "integer"},
                "repetition_penalty": {"type": "number", "default": 1.0},
            },
        },
    },
    {
        "name": "compare_decoders",
        "description": "Compare greedy, beam search, and seeded top-p sampling on a shared logit matrix.",
        "inputSchema": {
            "type": "object",
            "required": ["logit_steps"],
            "properties": {
                "logit_steps": {"type": "array", "items": {"type": "array"}},
                "vocab": {"type": "array", "items": {"type": "string"}},
                "beam_width": {"type": "integer", "default": 2},
                "temperature": {"type": "number", "default": 0.9},
                "top_k": {"type": "integer"},
                "top_p": {"type": "number", "default": 0.9},
                "min_p": {"type": "number"},
                "repetition_penalty": {"type": "number", "default": 1.0},
                "seed": {"type": "integer", "default": 42},
            },
        },
    },
]


def _validate_logits(logits: Any) -> list[float]:
    if not isinstance(logits, list) or not logits:
        raise ValueError("'logits' must be a non-empty array of numbers.")
    out: list[float] = []
    for val in logits:
        if isinstance(val, bool) or not isinstance(val, (int, float)) or not math.isfinite(float(val)):
            raise ValueError("All logit values must be finite numbers.")
        out.append(float(val))
    return out


def _validate_matrix(logit_steps: Any, vocab: Any = None) -> tuple[list[list[float]], list[str]]:
    if not isinstance(logit_steps, list) or not logit_steps:
        raise ValueError("'logit_steps' must be a non-empty 2D array.")
    rows = [_validate_logits(row) for row in logit_steps]
    width = len(rows[0])
    if any(len(row) != width for row in rows):
        raise ValueError("All rows in 'logit_steps' must have identical vocab length.")
    if vocab is None:
        labels = [f"t{i}" for i in range(width)]
    else:
        if not isinstance(vocab, list) or len(vocab) != width:
            raise ValueError("'vocab' length must match logit vector length.")
        labels = [str(v) for v in vocab]
    return rows, labels


def _softmax(values: list[float]) -> list[float]:
    peak = max(values)
    exps = [math.exp(v - peak) for v in values]
    total = sum(exps)
    return [e / total for e in exps] if total > 0 else [1.0 / len(values)] * len(values)


def _apply_rep_penalty(logits: list[float], seen_ids: set[int], penalty: float) -> list[float]:
    if penalty == 1.0 or not seen_ids:
        return list(logits)
    adjusted = list(logits)
    for tid in seen_ids:
        if 0 <= tid < len(adjusted):
            val = adjusted[tid]
            adjusted[tid] = (val / penalty) if val > 0 else (val * penalty)
    return adjusted


def _filter_distribution(
    logits: list[float],
    temperature: float,
    top_k: int | None,
    top_p: float | None,
    min_p: float | None,
    repetition_penalty: float,
    seen_ids: set[int],
) -> tuple[list[float], list[int], float]:
    if temperature <= 0:
        raise ValueError("'temperature' must be > 0.")
    if repetition_penalty <= 0:
        raise ValueError("'repetition_penalty' must be > 0.")
    if top_k is not None and top_k < 1:
        raise ValueError("'top_k' must be >= 1.")
    if top_p is not None and not (0.0 < top_p <= 1.0):
        raise ValueError("'top_p' must be within (0, 1].")
    if min_p is not None and not (0.0 <= min_p <= 1.0):
        raise ValueError("'min_p' must be within [0, 1].")

    penalized = _apply_rep_penalty(logits, seen_ids, repetition_penalty)
    scaled = [v / temperature for v in penalized]
    base_probs = _softmax(scaled)
    order = sorted(range(len(base_probs)), key=lambda i: (-base_probs[i], i))
    kept: list[int] = list(order)

    if top_k is not None:
        kept = kept[: min(top_k, len(kept))]
    if min_p is not None and kept:
        cutoff = base_probs[order[0]] * min_p
        min_kept = [idx for idx in kept if base_probs[idx] >= cutoff]
        kept = min_kept if min_kept else [kept[0]]
    if top_p is not None and kept:
        cum = 0.0
        nuc_kept: list[int] = []
        for idx in kept:
            nuc_kept.append(idx)
            cum += base_probs[idx]
            if cum >= top_p:
                break
        kept = nuc_kept

    raw_mass = sum(base_probs[idx] for idx in kept)
    renorm = [0.0] * len(base_probs)
    if raw_mass > 0:
        for idx in kept:
            renorm[idx] = base_probs[idx] / raw_mass
    return renorm, kept, raw_mass


def _entropy_bits(probs: list[float]) -> float:
    return -sum(p * math.log2(p) for p in probs if p > 0.0)


def _tool_apply_sampling_filters(args: dict[str, Any]) -> dict[str, Any]:
    logits = _validate_logits(args.get("logits"))
    vocab = args.get("vocab")
    labels = [str(v) for v in vocab] if isinstance(vocab, list) and len(vocab) == len(logits) else [f"t{i}" for i in range(len(logits))]
    seen = {int(i) for i in args.get("seen_ids", [])}
    probs, kept, mass = _filter_distribution(
        logits=logits,
        temperature=float(args.get("temperature", 1.0)),
        top_k=int(args["top_k"]) if args.get("top_k") is not None else None,
        top_p=float(args["top_p"]) if args.get("top_p") is not None else None,
        min_p=float(args["min_p"]) if args.get("min_p") is not None else None,
        repetition_penalty=float(args.get("repetition_penalty", 1.0)),
        seen_ids=seen,
    )
    ent = _entropy_bits(probs)
    candidates = [
        {"id": idx, "token": labels[idx], "prob": round(probs[idx], 5)}
        for idx in sorted(kept, key=lambda i: (-probs[i], i))
    ]
    return {
        "vocab_size": len(logits),
        "kept_count": len(kept),
        "pruned_ratio": round(1.0 - len(kept) / len(logits), 4),
        "retained_mass": round(mass, 4),
        "entropy_bits": round(ent, 4),
        "perplexity": round(2.0**ent, 4),
        "candidates": candidates,
    }


def _greedy_core(rows: list[list[float]], labels: list[str], eos_id: int | None, rep_penalty: float) -> dict[str, Any]:
    token_ids: list[int] = []
    log_prob = 0.0
    for row in rows:
        adj = _apply_rep_penalty(row, set(token_ids), rep_penalty)
        probs = _softmax(adj)
        pick = max(range(len(probs)), key=lambda i: (probs[i], -i))
        token_ids.append(pick)
        log_prob += math.log(max(probs[pick], 1e-12))
        if eos_id is not None and pick == eos_id:
            break
    avg_nll = -log_prob / len(token_ids)
    return {
        "token_ids": token_ids,
        "tokens": [labels[i] for i in token_ids],
        "log_prob": round(log_prob, 5),
        "perplexity": round(math.exp(avg_nll), 4),
    }


def _beam_core(
    rows: list[list[float]],
    labels: list[str],
    beam_width: int,
    length_penalty: float,
    eos_id: int | None,
    rep_penalty: float,
) -> dict[str, Any]:
    if beam_width < 1:
        raise ValueError("'beam_width' must be >= 1.")
    beams: list[tuple[list[int], float, bool]] = [([], 0.0, False)]

    for row in rows:
        expanded: list[tuple[list[int], float, bool]] = []
        for seq, score, finished in beams:
            if finished:
                expanded.append((seq, score, True))
                continue
            adj = _apply_rep_penalty(row, set(seq), rep_penalty)
            probs = _softmax(adj)
            top_indices = sorted(range(len(probs)), key=lambda i: (-probs[i], i))[:beam_width]
            for tid in top_indices:
                new_score = score + math.log(max(probs[tid], 1e-12))
                expanded.append((seq + [tid], new_score, eos_id is not None and tid == eos_id))

        def rank_key(item: tuple[list[int], float, bool]) -> float:
            length = max(1, len(item[0]))
            norm = ((5.0 + length) / 6.0) ** length_penalty
            return item[1] / norm

        expanded.sort(key=rank_key, reverse=True)
        beams = expanded[:beam_width]

    formatted: list[dict[str, Any]] = []
    for seq, score, finished in beams:
        length = max(1, len(seq))
        norm = ((5.0 + length) / 6.0) ** length_penalty
        formatted.append(
            {
                "token_ids": seq,
                "tokens": [labels[i] for i in seq],
                "log_prob": round(score, 5),
                "normalized_score": round(score / norm, 5),
                "finished_eos": finished,
            }
        )
    return {"beam_width": beam_width, "best": formatted[0], "beams": formatted}


def _tool_decode_greedy(args: dict[str, Any]) -> dict[str, Any]:
    rows, labels = _validate_matrix(args.get("logit_steps"), args.get("vocab"))
    eos = int(args["eos_id"]) if args.get("eos_id") is not None else None
    rep = float(args.get("repetition_penalty", 1.0))
    return _greedy_core(rows, labels, eos, rep)


def _tool_decode_beam_search(args: dict[str, Any]) -> dict[str, Any]:
    rows, labels = _validate_matrix(args.get("logit_steps"), args.get("vocab"))
    eos = int(args["eos_id"]) if args.get("eos_id") is not None else None
    return _beam_core(
        rows=rows,
        labels=labels,
        beam_width=int(args.get("beam_width", 2)),
        length_penalty=float(args.get("length_penalty", 0.6)),
        eos_id=eos,
        rep_penalty=float(args.get("repetition_penalty", 1.0)),
    )


def _tool_compare_decoders(args: dict[str, Any]) -> dict[str, Any]:
    rows, labels = _validate_matrix(args.get("logit_steps"), args.get("vocab"))
    rep = float(args.get("repetition_penalty", 1.0))
    beam_width = int(args.get("beam_width", 2))
    greedy = _greedy_core(rows, labels, None, rep)
    beam = _beam_core(rows, labels, beam_width, 0.6, None, rep)

    rng = random.Random(int(args.get("seed", 42)))
    sampled_ids: list[int] = []
    sampled_lp = 0.0
    avg_kept = 0.0
    for row in rows:
        probs, kept, _ = _filter_distribution(
            logits=row,
            temperature=float(args.get("temperature", 0.9)),
            top_k=int(args["top_k"]) if args.get("top_k") is not None else None,
            top_p=float(args["top_p"]) if args.get("top_p") is not None else None,
            min_p=float(args["min_p"]) if args.get("min_p") is not None else None,
            repetition_penalty=rep,
            seen_ids=set(sampled_ids),
        )
        avg_kept += len(kept)
        pick = rng.choices(range(len(probs)), weights=probs, k=1)[0]
        sampled_ids.append(pick)
        sampled_lp += math.log(max(probs[pick], 1e-12))

    return {
        "greedy": greedy,
        "beam_search": beam["best"],
        "sampled": {
            "token_ids": sampled_ids,
            "tokens": [labels[i] for i in sampled_ids],
            "log_prob": round(sampled_lp, 5),
            "avg_candidates_kept": round(avg_kept / len(rows), 2),
        },
        "beam_beats_greedy": beam["best"]["log_prob"] >= greedy["log_prob"],
    }


_DISPATCH = {
    "apply_sampling_filters": _tool_apply_sampling_filters,
    "decode_greedy": _tool_decode_greedy,
    "decode_beam_search": _tool_decode_beam_search,
    "compare_decoders": _tool_compare_decoders,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool call and return a standardized envelope."""
    handler = _DISPATCH.get(name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {name}"}
    payload = args if args is not None else {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "Tool arguments must be a JSON object."}
    try:
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": handler(payload)}
    except (ValueError, TypeError, KeyError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(description="Beam Search & Sampling Simulator CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print TOOL_SPEC as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Specify --list-tools or --tool <name>.")
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 1
    out = handle_tool(ns.tool, parsed_args)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
