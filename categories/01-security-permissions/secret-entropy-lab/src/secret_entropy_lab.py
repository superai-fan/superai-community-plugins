"""Offline credential-leak entropy scoring and false-positive tuner plugin."""

from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-secret-entropy-lab"

# Split prefixes so static token scanners do not flag rule definitions as live leaks.
PREFIX_SHAPES: tuple[dict[str, Any], ...] = (
    {"id": "pref-a", "label": "llm-api-key-shape", "prefix": "s" + "k-", "min_len": 20, "min_entropy": 3.4},
    {"id": "pref-b", "label": "vcs-pat-shape", "prefix": "g" + "hp_", "min_len": 24, "min_entropy": 3.5},
    {"id": "pref-c", "label": "cloud-access-id-shape", "prefix": "AK" + "IA", "min_len": 16, "min_entropy": 3.0},
    {"id": "pref-d", "label": "slack-token-shape", "prefix": "xo" + "xb-", "min_len": 20, "min_entropy": 3.3},
)

PLACEHOLDER_WORDS = (
    "example", "sample", "dummy", "placeholder", "changeme", "replace_me",
    "your_key", "your_token", "todo", "fixture", "redacted", "mock", "fake", "test",
)

LOW_RISK_PATH_HINTS = ("/tests/", "/test/", "/docs/", "/fixtures/", "/examples/", "_test.py", ".spec.", ".md")

TOOL_SPEC = [
    {
        "name": "analyze_entropy",
        "description": "Compute Shannon entropy, character-class distribution, and structural randomness metrics.",
        "input_schema": {
            "type": "object",
            "properties": {
                "value": {"type": "string"},
            },
            "required": ["value"],
        },
    },
    {
        "name": "score_candidate",
        "description": "Score a candidate credential string with entropy, placeholder, prefix, and path context.",
        "input_schema": {
            "type": "object",
            "properties": {
                "value": {"type": "string"},
                "file_path": {"type": "string"},
                "line_context": {"type": "string"},
                "entropy_threshold": {"type": "number"},
            },
            "required": ["value"],
        },
    },
    {
        "name": "calibrate_threshold",
        "description": "Sweep entropy thresholds across labeled samples to compute precision, recall, and F1.",
        "input_schema": {
            "type": "object",
            "properties": {
                "samples": {"type": "array", "items": {"type": "object"}},
                "thresholds": {"type": "array", "items": {"type": "number"}},
            },
            "required": ["samples"],
        },
    },
    {
        "name": "evaluate_allowlist",
        "description": "Evaluate candidate findings against path-glob, regex, and sha256-fingerprint allowlists.",
        "input_schema": {
            "type": "object",
            "properties": {
                "findings": {"type": "array", "items": {"type": "object"}},
                "allow_paths": {"type": "array", "items": {"type": "string"}},
                "allow_regexes": {"type": "array", "items": {"type": "string"}},
                "allow_sha256": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["findings"],
        },
    },
    {
        "name": "explain_prefix_shapes",
        "description": "Return metadata describing built-in prefix-shape heuristics used for tuning.",
        "input_schema": {"type": "object", "properties": {}},
    },
]


def _shannon_entropy(text: str) -> float:
    if not text:
        return 0.0
    counts = Counter(text)
    length = float(len(text))
    return -sum((c / length) * math.log2(c / length) for c in counts.values())


def _is_sequential_run(text: str) -> bool:
    if len(text) < 8:
        return False
    asc = 0
    desc = 0
    for i in range(1, len(text)):
        diff = ord(text[i]) - ord(text[i - 1])
        if diff == 1:
            asc += 1
        elif diff == -1:
            desc += 1
    return max(asc, desc) >= int(len(text) * 0.55)


def _fingerprint(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def analyze_entropy(args: dict[str, Any]) -> dict[str, Any]:
    val = args.get("value")
    if not isinstance(val, str):
        raise ValueError("'value' must be a string.")
    n = len(val)
    ent = _shannon_entropy(val)
    max_ent = math.log2(n) if n > 1 else 1.0
    unique_count = len(set(val))
    classes = {
        "upper": sum(1 for ch in val if ch.isupper()),
        "lower": sum(1 for ch in val if ch.islower()),
        "digit": sum(1 for ch in val if ch.isdigit()),
        "symbol": sum(1 for ch in val if not ch.isalnum()),
    }
    active_classes = sum(1 for v in classes.values() if v > 0)
    is_hex = bool(n > 0 and re.fullmatch(r"[0-9a-fA-F]+", val))
    top_char_ratio = (max(Counter(val).values()) / n) if n else 0.0

    return {
        "length": n,
        "unique_chars": unique_count,
        "shannon_entropy": round(ent, 4),
        "normalized_entropy": round(ent / max_ent, 4) if n > 1 else 0.0,
        "active_char_classes": active_classes,
        "char_classes": classes,
        "hex_only": is_hex,
        "sequential_pattern": _is_sequential_run(val),
        "top_char_ratio": round(top_char_ratio, 4),
        "fingerprint": _fingerprint(val),
    }


def score_candidate(args: dict[str, Any]) -> dict[str, Any]:
    val = args.get("value")
    if not isinstance(val, str) or not val:
        raise ValueError("'value' must be a non-empty string.")
    file_path = str(args.get("file_path") or "").replace("\\", "/").lower()
    line_ctx = str(args.get("line_context") or "").lower()
    threshold = float(args.get("entropy_threshold", 3.5))

    profile = analyze_entropy({"value": val})
    ent = profile["shannon_entropy"]
    reasons: list[str] = []
    score = 0.0

    if ent >= threshold:
        score += 45.0
        reasons.append(f"Entropy {ent} >= threshold {threshold}.")
    elif ent >= threshold - 0.5:
        score += 22.0
        reasons.append(f"Entropy {ent} is near threshold {threshold}.")

    if profile["active_char_classes"] >= 3:
        score += 18.0
        reasons.append("Mixed character classes (>= 3).")
    elif profile["hex_only"] and profile["length"] >= 24:
        score += 16.0
        reasons.append("Long hexadecimal token shape.")

    if profile["length"] >= 20:
        score += 12.0

    matched_prefix = None
    for shape in PREFIX_SHAPES:
        if val.startswith(shape["prefix"]) and profile["length"] >= shape["min_len"]:
            matched_prefix = shape["label"]
            score += 25.0
            reasons.append(f"Matched known shape '{shape['label']}'.")
            break

    val_lower = val.lower()
    placeholder_hits = [w for w in PLACEHOLDER_WORDS if w in val_lower or w in line_ctx]
    if placeholder_hits:
        score -= 38.0
        reasons.append(f"Placeholder indicator(s): {', '.join(placeholder_hits[:4])}.")

    if profile["sequential_pattern"]:
        score -= 30.0
        reasons.append("Sequential character run detected.")

    if profile["top_char_ratio"] >= 0.45:
        score -= 25.0
        reasons.append("Excessive single-character repetition.")

    if file_path and any(hint in file_path for hint in LOW_RISK_PATH_HINTS):
        score -= 22.0
        reasons.append("File path looks like test, fixture, or documentation.")

    final_score = max(0.0, min(100.0, round(score, 2)))
    if final_score >= 65.0:
        verdict = "likely_credential"
    elif final_score >= 35.0:
        verdict = "review"
    else:
        verdict = "likely_false_positive"

    return {
        "fingerprint": profile["fingerprint"],
        "risk_score": final_score,
        "verdict": verdict,
        "shannon_entropy": ent,
        "matched_prefix_shape": matched_prefix,
        "placeholder_hits": placeholder_hits,
        "reasons": reasons,
    }


def calibrate_threshold(args: dict[str, Any]) -> dict[str, Any]:
    samples = args.get("samples")
    if not isinstance(samples, list) or not samples:
        raise ValueError("'samples' must be a non-empty list of objects.")
    raw_thresholds = args.get("thresholds")
    if isinstance(raw_thresholds, list) and raw_thresholds:
        thresholds = [float(t) for t in raw_thresholds]
    else:
        thresholds = [2.5, 3.0, 3.25, 3.5, 3.75, 4.0, 4.25, 4.5]

    parsed_samples: list[tuple[float, bool]] = []
    for idx, s in enumerate(samples):
        if not isinstance(s, dict) or not isinstance(s.get("value"), str):
            raise ValueError(f"Sample at index {idx} must have string 'value'.")
        label = bool(s.get("is_credential", False))
        parsed_samples.append((_shannon_entropy(s["value"]), label))

    curve: list[dict[str, Any]] = []
    for th in thresholds:
        tp = fp = tn = fn = 0
        for ent, actual in parsed_samples:
            pred = ent >= th
            if actual and pred:
                tp += 1
            elif (not actual) and pred:
                fp += 1
            elif (not actual) and (not pred):
                tn += 1
            else:
                fn += 1
        precision = tp / (tp + fp) if (tp + fp) else 0.0
        recall = tp / (tp + fn) if (tp + fn) else 0.0
        f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) else 0.0
        fpr = fp / (fp + tn) if (fp + tn) else 0.0
        curve.append({
            "threshold": round(th, 3),
            "tp": tp, "fp": fp, "tn": tn, "fn": fn,
            "precision": round(precision, 4),
            "recall": round(recall, 4),
            "f1": round(f1, 4),
            "fpr": round(fpr, 4),
        })

    best = max(curve, key=lambda row: (row["f1"], -row["fpr"], row["threshold"]))
    return {
        "sample_count": len(parsed_samples),
        "recommended_threshold": best["threshold"],
        "best_metrics": best,
        "curve": curve,
    }


def evaluate_allowlist(args: dict[str, Any]) -> dict[str, Any]:
    findings = args.get("findings")
    if not isinstance(findings, list):
        raise ValueError("'findings' must be a list of objects.")
    allow_paths = [str(p).replace("\\", "/").lower() for p in (args.get("allow_paths") or []) if str(p)]
    allow_hashes = {str(h).strip().lower() for h in (args.get("allow_sha256") or []) if str(h)}
    compiled_rx: list[tuple[str, re.Pattern[str]]] = []
    for pat in (args.get("allow_regexes") or []):
        if isinstance(pat, str) and pat:
            compiled_rx.append((pat, re.compile(pat)))

    suppressed: list[dict[str, Any]] = []
    retained: list[dict[str, Any]] = []
    for idx, f in enumerate(findings):
        if not isinstance(f, dict):
            continue
        val = str(f.get("value") or "")
        path = str(f.get("file_path") or "").replace("\\", "/").lower()
        fp_full = hashlib.sha256(val.encode("utf-8")).hexdigest().lower() if val else ""
        matched_by = None
        if allow_paths and any(ap in path for ap in allow_paths):
            matched_by = "path"
        elif fp_full and fp_full in allow_hashes:
            matched_by = "sha256"
        else:
            for pat_str, rx in compiled_rx:
                if rx.search(val):
                    matched_by = f"regex:{pat_str}"
                    break
        entry = {"index": idx, "file_path": path, "fingerprint": _fingerprint(val) if val else None}
        if matched_by:
            entry["matched_by"] = matched_by
            suppressed.append(entry)
        else:
            retained.append(entry)

    total = len(suppressed) + len(retained)
    return {
        "total_findings": total,
        "suppressed_count": len(suppressed),
        "retained_count": len(retained),
        "suppression_rate": round(len(suppressed) / total, 4) if total else 0.0,
        "suppressed": suppressed,
        "retained": retained,
    }


def explain_prefix_shapes(_args: dict[str, Any]) -> dict[str, Any]:
    shapes = [
        {
            "id": s["id"],
            "label": s["label"],
            "prefix_length": len(s["prefix"]),
            "min_len": s["min_len"],
            "min_entropy": s["min_entropy"],
        }
        for s in PREFIX_SHAPES
    ]
    return {"shape_count": len(shapes), "shapes": shapes}


_HANDLERS = {
    "analyze_entropy": analyze_entropy,
    "score_candidate": score_candidate,
    "calibrate_threshold": calibrate_threshold,
    "evaluate_allowlist": evaluate_allowlist,
    "explain_prefix_shapes": explain_prefix_shapes,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    handler = _HANDLERS.get(name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {name}"}
    payload = {} if args is None else args
    if not isinstance(payload, dict):
        return {"ok": False, "error": "Tool arguments must be a JSON object."}
    try:
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": handler(payload)}
    except (ValueError, TypeError, re.error) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Credential leak entropy and FP tuner CLI.")
    parser.add_argument("--list-tools", action="store_true", help="List available tools.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments object.")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.print_help(sys.stderr)
        return 2
    try:
        tool_args = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}, ensure_ascii=False))
        return 1
    response = handle_tool(parsed.tool, tool_args)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
