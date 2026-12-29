"""Pure-Python ASR transcript WER, CER, Levenshtein S/D/I breakdown, and aligned diff."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any
import unicodedata

PLUGIN_ID = "superai-transcript-qa-wer"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_wer",
        "description": "Compute Word Error Rate (WER) with Levenshtein substitution/deletion/insertion breakdown.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "reference": {"type": "string"},
                "hypothesis": {"type": "string"},
                "lowercase": {"type": "boolean", "default": True},
                "strip_punctuation": {"type": "boolean", "default": True},
            },
            "required": ["reference", "hypothesis"],
        },
    },
    {
        "name": "compute_cer",
        "description": "Compute Character Error Rate (CER) suitable for CJK and multilingual ASR transcripts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "reference": {"type": "string"},
                "hypothesis": {"type": "string"},
                "lowercase": {"type": "boolean", "default": True},
                "strip_punctuation": {"type": "boolean", "default": True},
                "ignore_spaces": {"type": "boolean", "default": True},
            },
            "required": ["reference", "hypothesis"],
        },
    },
    {
        "name": "aligned_transcript_diff",
        "description": "Produce token-level Levenshtein alignment operations and inline diff markup.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "reference": {"type": "string"},
                "hypothesis": {"type": "string"},
                "unit": {"type": "string", "enum": ["word", "char"], "default": "word"},
                "lowercase": {"type": "boolean", "default": True},
                "strip_punctuation": {"type": "boolean", "default": True},
            },
            "required": ["reference", "hypothesis"],
        },
    },
    {
        "name": "evaluate_asr_batch",
        "description": "Evaluate a batch of ASR reference/hypothesis pairs with micro and macro WER/CER averages.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "items": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "id": {"type": "string"},
                            "reference": {"type": "string"},
                            "hypothesis": {"type": "string"},
                        },
                        "required": ["reference", "hypothesis"],
                    },
                },
                "lowercase": {"type": "boolean", "default": True},
                "strip_punctuation": {"type": "boolean", "default": True},
            },
            "required": ["items"],
        },
    },
]


def _normalize_text(text: str, lowercase: bool, strip_punctuation: bool) -> str:
    if not isinstance(text, str):
        raise ValueError("Transcript text must be a string.")
    s = unicodedata.normalize("NFKC", text)
    if lowercase:
        s = s.lower()
    if strip_punctuation:
        cleaned = []
        for ch in s:
            cat = unicodedata.category(ch)
            if cat.startswith("P") or cat.startswith("S"):
                cleaned.append(" ")
            else:
                cleaned.append(ch)
        s = "".join(cleaned)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def _tokenize_words(text: str, lowercase: bool, strip_punctuation: bool) -> list[str]:
    norm = _normalize_text(text, lowercase, strip_punctuation)
    if not norm:
        return []
    return norm.split(" ")


def _tokenize_chars(text: str, lowercase: bool, strip_punctuation: bool, ignore_spaces: bool) -> list[str]:
    norm = _normalize_text(text, lowercase, strip_punctuation)
    if ignore_spaces:
        norm = norm.replace(" ", "")
    return list(norm)


def _levenshtein_align(ref: list[str], hyp: list[str]) -> tuple[list[dict[str, str]], dict[str, int]]:
    """Compute optimal edit alignment and S/D/I/H counts using DP."""
    m = len(ref)
    n = len(hyp)
    dp = [[0] * (n + 1) for _ in range(m + 1)]
    bp = [[""] * (n + 1) for _ in range(m + 1)]

    for i in range(1, m + 1):
        dp[i][0] = i
        bp[i][0] = "D"
    for j in range(1, n + 1):
        dp[0][j] = j
        bp[0][j] = "I"

    for i in range(1, m + 1):
        r_tok = ref[i - 1]
        for j in range(1, n + 1):
            h_tok = hyp[j - 1]
            if r_tok == h_tok:
                sub_cost = dp[i - 1][j - 1]
                best_op = "E"
            else:
                sub_cost = dp[i - 1][j - 1] + 1
                best_op = "S"
            del_cost = dp[i - 1][j] + 1
            ins_cost = dp[i][j - 1] + 1

            best_val = sub_cost
            if del_cost < best_val:
                best_val = del_cost
                best_op = "D"
            if ins_cost < best_val:
                best_val = ins_cost
                best_op = "I"
            dp[i][j] = best_val
            bp[i][j] = best_op

    ops: list[dict[str, str]] = []
    counts = {"hits": 0, "substitutions": 0, "deletions": 0, "insertions": 0}
    i, j = m, n
    while i > 0 or j > 0:
        move = bp[i][j]
        if move == "E":
            ops.append({"op": "equal", "ref": ref[i - 1], "hyp": hyp[j - 1]})
            counts["hits"] += 1
            i -= 1
            j -= 1
        elif move == "S":
            ops.append({"op": "substitute", "ref": ref[i - 1], "hyp": hyp[j - 1]})
            counts["substitutions"] += 1
            i -= 1
            j -= 1
        elif move == "D":
            ops.append({"op": "delete", "ref": ref[i - 1], "hyp": ""})
            counts["deletions"] += 1
            i -= 1
        else:
            ops.append({"op": "insert", "ref": "", "hyp": hyp[j - 1]})
            counts["insertions"] += 1
            j -= 1
    ops.reverse()
    counts["distance"] = dp[m][n]
    return ops, counts


def _score_counts(ref_len: int, hyp_len: int, counts: dict[str, int]) -> tuple[float, float]:
    dist = counts["distance"]
    if ref_len == 0:
        rate = 0.0 if hyp_len == 0 else 1.0
    else:
        rate = dist / float(ref_len)
    accuracy = max(0.0, 1.0 - rate)
    return round(rate, 4), round(accuracy, 4)


def _format_inline_diff(ops: list[dict[str, str]], sep: str) -> str:
    parts: list[str] = []
    for item in ops:
        op = item["op"]
        if op == "equal":
            parts.append(item["ref"])
        elif op == "substitute":
            parts.append(f"[-{item['ref']}|+{item['hyp']}-]")
        elif op == "delete":
            parts.append(f"[-{item['ref']}-]")
        else:
            parts.append(f"[+{item['hyp']}+]")
    return sep.join(parts)


def compute_wer(
    reference: str,
    hypothesis: str,
    lowercase: bool = True,
    strip_punctuation: bool = True,
) -> dict[str, Any]:
    """Compute Word Error Rate (WER) and S/D/I breakdown."""
    ref_tokens = _tokenize_words(reference, lowercase, strip_punctuation)
    hyp_tokens = _tokenize_words(hypothesis, lowercase, strip_punctuation)
    _, counts = _levenshtein_align(ref_tokens, hyp_tokens)
    wer, acc = _score_counts(len(ref_tokens), len(hyp_tokens), counts)
    return {
        "metric": "wer",
        "wer": wer,
        "wer_percent": round(wer * 100.0, 2),
        "word_accuracy": acc,
        "ref_words": len(ref_tokens),
        "hyp_words": len(hyp_tokens),
        **counts,
    }


def compute_cer(
    reference: str,
    hypothesis: str,
    lowercase: bool = True,
    strip_punctuation: bool = True,
    ignore_spaces: bool = True,
) -> dict[str, Any]:
    """Compute Character Error Rate (CER) for CJK/EN transcripts."""
    ref_chars = _tokenize_chars(reference, lowercase, strip_punctuation, ignore_spaces)
    hyp_chars = _tokenize_chars(hypothesis, lowercase, strip_punctuation, ignore_spaces)
    _, counts = _levenshtein_align(ref_chars, hyp_chars)
    cer, acc = _score_counts(len(ref_chars), len(hyp_chars), counts)
    return {
        "metric": "cer",
        "cer": cer,
        "cer_percent": round(cer * 100.0, 2),
        "char_accuracy": acc,
        "ref_chars": len(ref_chars),
        "hyp_chars": len(hyp_chars),
        **counts,
    }


def aligned_transcript_diff(
    reference: str,
    hypothesis: str,
    unit: str = "word",
    lowercase: bool = True,
    strip_punctuation: bool = True,
) -> dict[str, Any]:
    """Return Levenshtein-aligned token operations and inline diff markup."""
    if unit not in {"word", "char"}:
        raise ValueError(f"Unsupported unit: {unit} (expected 'word' or 'char').")
    if unit == "word":
        ref_toks = _tokenize_words(reference, lowercase, strip_punctuation)
        hyp_toks = _tokenize_words(hypothesis, lowercase, strip_punctuation)
        sep = " "
    else:
        ref_toks = _tokenize_chars(reference, lowercase, strip_punctuation, ignore_spaces=True)
        hyp_toks = _tokenize_chars(hypothesis, lowercase, strip_punctuation, ignore_spaces=True)
        sep = ""
    ops, counts = _levenshtein_align(ref_toks, hyp_toks)
    error_rate, accuracy = _score_counts(len(ref_toks), len(hyp_toks), counts)
    return {
        "unit": unit,
        "error_rate": error_rate,
        "accuracy": accuracy,
        "ref_length": len(ref_toks),
        "hyp_length": len(hyp_toks),
        **counts,
        "inline_diff": _format_inline_diff(ops, sep),
        "ops": ops,
    }


def evaluate_asr_batch(
    items: list[dict[str, Any]],
    lowercase: bool = True,
    strip_punctuation: bool = True,
) -> dict[str, Any]:
    """Compute micro and macro WER/CER across a batch of transcript pairs."""
    if not isinstance(items, list) or not items:
        raise ValueError("items must be a non-empty list.")
    results: list[dict[str, Any]] = []
    tot_w_ref = tot_w_dist = 0
    tot_c_ref = tot_c_dist = 0
    sum_wer = sum_cer = 0.0

    for idx, entry in enumerate(items):
        if not isinstance(entry, dict) or "reference" not in entry or "hypothesis" not in entry:
            raise ValueError(f"items[{idx}] must contain 'reference' and 'hypothesis'.")
        sample_id = str(entry.get("id", f"utt-{idx + 1}"))
        w_res = compute_wer(entry["reference"], entry["hypothesis"], lowercase, strip_punctuation)
        c_res = compute_cer(entry["reference"], entry["hypothesis"], lowercase, strip_punctuation)
        tot_w_ref += w_res["ref_words"]
        tot_w_dist += w_res["distance"]
        tot_c_ref += c_res["ref_chars"]
        tot_c_dist += c_res["distance"]
        sum_wer += w_res["wer"]
        sum_cer += c_res["cer"]
        results.append(
            {
                "id": sample_id,
                "wer": w_res["wer"],
                "cer": c_res["cer"],
                "substitutions": w_res["substitutions"],
                "deletions": w_res["deletions"],
                "insertions": w_res["insertions"],
            }
        )

    micro_wer = round(tot_w_dist / float(tot_w_ref), 4) if tot_w_ref else 0.0
    micro_cer = round(tot_c_dist / float(tot_c_ref), 4) if tot_c_ref else 0.0
    n = float(len(results))
    worst = sorted(results, key=lambda r: (r["wer"], r["cer"]), reverse=True)[:3]

    return {
        "sample_count": len(results),
        "micro_wer": micro_wer,
        "macro_wer": round(sum_wer / n, 4),
        "micro_cer": micro_cer,
        "macro_cer": round(sum_cer / n, 4),
        "worst_samples": worst,
        "samples": results,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object.")
    if name == "compute_wer":
        return compute_wer(**args)
    if name == "compute_cer":
        return compute_cer(**args)
    if name == "aligned_transcript_diff":
        return aligned_transcript_diff(**args)
    if name == "evaluate_asr_batch":
        return evaluate_asr_batch(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="ASR Transcript WER/CER Evaluator CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print TOOL_SPEC as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON argument object")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>.")
    try:
        arg_obj = json.loads(parsed.args)
        result = handle_tool_call(parsed.tool, arg_obj)
    except (json.JSONDecodeError, ValueError, TypeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
