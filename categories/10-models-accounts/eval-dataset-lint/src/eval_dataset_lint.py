"""Pure-stdlib LLM golden eval-dataset QA auditor."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import statistics
import sys
from collections import Counter
from typing import Any

PLUGIN_ID = "superai-eval-dataset-lint"

_WORD_RE = re.compile(r"[\u4e00-\u9fff]|[A-Za-z0-9_]+")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_dataset",
        "description": "Audit an eval dataset for duplicates, missing rubrics, imbalance, length skew, and leakage.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "items": {"type": "array", "items": {"type": "object"}},
                "train_prompts": {"type": "array", "items": {"type": "string"}},
                "dup_threshold": {"type": "number"},
                "ngram_n": {"type": "integer"},
                "leakage_threshold": {"type": "number"},
            },
            "required": ["items"],
        },
    },
    {
        "name": "detect_leakage",
        "description": "Detect word n-gram contamination between train_prompts and eval_prompts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "train_prompts": {"type": "array", "items": {"type": "string"}},
                "eval_prompts": {"type": "array", "items": {"type": "string"}},
                "n": {"type": "integer"},
                "overlap_threshold": {"type": "number"},
            },
            "required": ["train_prompts", "eval_prompts"],
        },
    },
    {
        "name": "find_duplicates",
        "description": "Find exact and near-duplicate prompt entries inside a dataset.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "items": {"type": "array", "items": {"type": "object"}},
                "threshold": {"type": "number"},
            },
            "required": ["items"],
        },
    },
    {
        "name": "profile_distribution",
        "description": "Compute label/tag entropy and prompt-length quantiles/outliers.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "items": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["items"],
        },
    },
]


def _tokenize(text: str) -> list[str]:
    return [t.lower() for t in _WORD_RE.findall(text)]


def _norm_prompt(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower())


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a and not b:
        return 1.0
    union = a | b
    return (len(a & b) / len(union)) if union else 0.0


def _ngrams(tokens: list[str], n: int) -> set[tuple[str, ...]]:
    if len(tokens) < n:
        return {tuple(tokens)} if tokens else set()
    return {tuple(tokens[i : i + n]) for i in range(len(tokens) - n + 1)}


def find_duplicates(items: list[dict[str, Any]], threshold: float = 0.85) -> dict[str, Any]:
    """Find duplicate IDs, exact duplicate prompts, and near-duplicate pairs."""
    if not isinstance(items, list) or not items:
        raise ValueError("items must be a non-empty list")
    if not (0.5 <= threshold <= 1.0):
        raise ValueError("threshold must be in [0.5, 1.0]")

    seen_ids: set[str] = set()
    dup_ids: list[str] = []
    seen_hashes: dict[str, str] = {}
    exact_pairs: list[dict[str, str]] = []
    token_sets: list[tuple[str, set[str]]] = []

    for idx, raw in enumerate(items):
        if not isinstance(raw, dict):
            continue
        item_id = str(raw.get("id", f"item-{idx}"))
        if item_id in seen_ids:
            dup_ids.append(item_id)
        seen_ids.add(item_id)
        prompt = str(raw.get("prompt", raw.get("input", "")))
        norm = _norm_prompt(prompt)
        h = hashlib.sha256(norm.encode("utf-8")).hexdigest()[:12]
        if h in seen_hashes:
            exact_pairs.append({"first_id": seen_hashes[h], "dup_id": item_id})
        else:
            seen_hashes[h] = item_id
            token_sets.append((item_id, set(_tokenize(prompt))))

    near_pairs: list[dict[str, Any]] = []
    for i in range(len(token_sets)):
        for j in range(i + 1, len(token_sets)):
            if len(token_sets[i][1]) < 3 or len(token_sets[j][1]) < 3:
                continue
            sim = _jaccard(token_sets[i][1], token_sets[j][1])
            if sim >= threshold:
                near_pairs.append({
                    "id_a": token_sets[i][0],
                    "id_b": token_sets[j][0],
                    "similarity": round(sim, 4),
                })

    return {
        "item_count": len(items),
        "duplicate_ids": sorted(set(dup_ids)),
        "exact_duplicate_count": len(exact_pairs),
        "near_duplicate_count": len(near_pairs),
        "exact_duplicates": exact_pairs,
        "near_duplicates": near_pairs,
    }


def detect_leakage(
    train_prompts: list[str],
    eval_prompts: list[str],
    n: int = 5,
    overlap_threshold: float = 0.25,
) -> dict[str, Any]:
    """Detect word n-gram leakage from train_prompts into eval_prompts."""
    if not isinstance(train_prompts, list) or not isinstance(eval_prompts, list):
        raise ValueError("train_prompts and eval_prompts must be lists")
    if n < 2 or n > 12:
        raise ValueError("n must be in [2, 12]")
    if not (0.01 <= overlap_threshold <= 1.0):
        raise ValueError("overlap_threshold must be in [0.01, 1.0]")

    train_grams: set[tuple[str, ...]] = set()
    for tp in train_prompts:
        train_grams.update(_ngrams(_tokenize(str(tp)), n))

    contaminated: list[dict[str, Any]] = []
    for idx, ep in enumerate(eval_prompts):
        grams = _ngrams(_tokenize(str(ep)), n)
        if not grams:
            continue
        hits = len(grams & train_grams)
        ratio = hits / len(grams)
        if ratio >= overlap_threshold:
            contaminated.append({
                "eval_index": idx,
                "overlap_ratio": round(ratio, 4),
                "matched_ngrams": hits,
                "total_ngrams": len(grams),
                "preview": str(ep)[:80],
            })

    total = len(eval_prompts)
    return {
        "n": n,
        "eval_count": total,
        "train_count": len(train_prompts),
        "contaminated_count": len(contaminated),
        "leakage_rate": round((len(contaminated) / total) if total else 0.0, 4),
        "contaminated": contaminated,
    }


def _percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    pos = (pct / 100.0) * (len(sorted_vals) - 1)
    lo = int(math.floor(pos))
    hi = min(len(sorted_vals) - 1, lo + 1)
    frac = pos - lo
    return sorted_vals[lo] * (1.0 - frac) + sorted_vals[hi] * frac


def profile_distribution(items: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute label/tag entropy and prompt-length quantiles and outliers."""
    if not isinstance(items, list) or not items:
        raise ValueError("items must be a non-empty list")
    label_counts: Counter[str] = Counter()
    lengths: list[float] = []

    for raw in items:
        if not isinstance(raw, dict):
            continue
        prompt = str(raw.get("prompt", raw.get("input", "")))
        lengths.append(float(len(prompt)))
        lbl = raw.get("label")
        if lbl is not None and str(lbl).strip():
            label_counts[str(lbl).strip()] += 1

    total_labeled = sum(label_counts.values())
    num_labels = len(label_counts)
    if num_labels <= 1 or total_labeled == 0:
        norm_entropy = 0.0
    else:
        ent = -sum((c / total_labeled) * math.log2(c / total_labeled) for c in label_counts.values())
        norm_entropy = ent / math.log2(num_labels)

    lengths.sort()
    q1 = _percentile(lengths, 25)
    med = _percentile(lengths, 50)
    q3 = _percentile(lengths, 75)
    iqr = q3 - q1
    upper_fence = q3 + 1.5 * iqr
    outliers = sum(1 for x in lengths if x > upper_fence and iqr > 0)

    return {
        "item_count": len(items),
        "label_counts": dict(sorted(label_counts.items())),
        "unique_labels": num_labels,
        "label_normalized_entropy": round(norm_entropy, 4),
        "balanced": num_labels <= 1 or norm_entropy >= 0.80,
        "length_chars": {
            "min": round(lengths[0], 1) if lengths else 0.0,
            "q1": round(q1, 1),
            "median": round(med, 1),
            "q3": round(q3, 1),
            "max": round(lengths[-1], 1) if lengths else 0.0,
            "mean": round(statistics.mean(lengths), 1) if lengths else 0.0,
            "high_outliers": outliers,
        },
    }


def audit_dataset(
    items: list[dict[str, Any]],
    train_prompts: list[str] | None = None,
    dup_threshold: float = 0.85,
    ngram_n: int = 5,
    leakage_threshold: float = 0.25,
) -> dict[str, Any]:
    """Run comprehensive QA audit over an LLM golden evaluation dataset."""
    if not isinstance(items, list) or not items:
        raise ValueError("items must be a non-empty list")
    dups = find_duplicates(items, threshold=dup_threshold)
    dist = profile_distribution(items)
    empty_prompts = 0
    empty_rubrics = 0

    for raw in items:
        if not isinstance(raw, dict):
            continue
        if not str(raw.get("prompt", raw.get("input", ""))).strip():
            empty_prompts += 1
        has_rubric = bool(str(raw.get("rubric", "")).strip()) or bool(str(raw.get("expected", "")).strip()) or bool(raw.get("criteria"))
        if not has_rubric:
            empty_rubrics += 1

    leakage = None
    if isinstance(train_prompts, list) and train_prompts:
        eval_texts = [str(it.get("prompt", it.get("input", ""))) for it in items if isinstance(it, dict)]
        leakage = detect_leakage(train_prompts, eval_texts, n=ngram_n, overlap_threshold=leakage_threshold)

    issues: list[dict[str, str]] = []
    score = 100
    if empty_prompts:
        issues.append({"severity": "error", "code": "empty_prompt", "message": f"{empty_prompts} item(s) have empty prompts."})
        score -= 20
    if empty_rubrics:
        issues.append({"severity": "warning", "code": "missing_rubric", "message": f"{empty_rubrics} item(s) lack expected output or rubric."})
        score -= min(20, 5 * empty_rubrics)
    if dups["duplicate_ids"] or dups["exact_duplicate_count"]:
        issues.append({"severity": "error", "code": "duplicate_items", "message": f"dup_ids={len(dups['duplicate_ids'])}, exact_dups={dups['exact_duplicate_count']}."})
        score -= 20
    if dups["near_duplicate_count"]:
        issues.append({"severity": "warning", "code": "near_duplicates", "message": f"{dups['near_duplicate_count']} near-duplicate pair(s) found."})
        score -= 10
    if not dist["balanced"]:
        issues.append({"severity": "warning", "code": "class_imbalance", "message": f"Low label entropy ({dist['label_normalized_entropy']})."})
        score -= 12
    if leakage and leakage["contaminated_count"] > 0:
        issues.append({"severity": "error", "code": "train_eval_leakage", "message": f"{leakage['contaminated_count']} eval prompt(s) overlap train n-grams."})
        score -= 25

    score = max(0, score)
    has_err = any(i["severity"] == "error" for i in issues)
    verdict = "fail" if has_err else ("warn" if issues else "pass")
    return {
        "verdict": verdict,
        "quality_score": score,
        "empty_prompts": empty_prompts,
        "empty_rubrics": empty_rubrics,
        "duplicates": dups,
        "distribution": dist,
        "leakage": leakage,
        "issue_count": len(issues),
        "issues": issues,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "audit_dataset":
            result = audit_dataset(
                items=args["items"],
                train_prompts=args.get("train_prompts"),
                dup_threshold=float(args.get("dup_threshold", 0.85)),
                ngram_n=int(args.get("ngram_n", 5)),
                leakage_threshold=float(args.get("leakage_threshold", 0.25)),
            )
        elif tool_name == "detect_leakage":
            result = detect_leakage(
                train_prompts=args["train_prompts"],
                eval_prompts=args["eval_prompts"],
                n=int(args.get("n", 5)),
                overlap_threshold=float(args.get("overlap_threshold", 0.25)),
            )
        elif tool_name == "find_duplicates":
            result = find_duplicates(args["items"], threshold=float(args.get("threshold", 0.85)))
        elif tool_name == "profile_distribution":
            result = profile_distribution(args["items"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="LLM golden eval-dataset QA auditor")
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
