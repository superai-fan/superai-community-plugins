"""Survey Open Coder: multi-label codebook tagging, co-occurrence matrix, saturation & Cohen's kappa."""

from __future__ import annotations

import argparse
from collections import Counter
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-survey-open-coder"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "tag_responses",
        "description": "Tag open-ended survey/chat responses with multiple codes from a keyword/regex codebook.",
        "parameters": {
            "type": "object",
            "properties": {
                "responses": {"type": "array", "description": "List of response strings or objects with id and text."},
                "codebook": {"type": "object", "description": "Map of code name -> list of keywords or regex patterns."},
                "use_regex": {"type": "boolean", "description": "Treat codebook patterns as regex (default false)."},
            },
            "required": ["responses", "codebook"],
        },
    },
    {
        "name": "compute_cooccurrence_matrix",
        "description": "Compute pairwise theme co-occurrence matrix and top co-occurring pairs from tagged responses.",
        "parameters": {
            "type": "object",
            "properties": {
                "responses": {"type": "array", "description": "List of responses (optional if tag_lists provided)."},
                "codebook": {"type": "object", "description": "Codebook mapping."},
                "tag_lists": {"type": "array", "description": "Pre-tagged list of tag lists."},
            },
        },
    },
    {
        "name": "check_thematic_saturation",
        "description": "Track cumulative unique themes across ordered windows to detect qualitative saturation.",
        "parameters": {
            "type": "object",
            "properties": {
                "responses": {"type": "array", "description": "Ordered response list."},
                "codebook": {"type": "object", "description": "Codebook mapping."},
                "window_size": {"type": "integer", "description": "Number of responses per window (default 3)."},
                "stable_windows": {"type": "integer", "description": "Zero-new-code windows indicating saturation (default 2)."},
            },
            "required": ["responses", "codebook"],
        },
    },
    {
        "name": "compute_intercoder_kappa",
        "description": "Compute percent agreement, Cohen's kappa, interpretation tier, and disagreement indices.",
        "parameters": {
            "type": "object",
            "properties": {
                "coder_one": {"type": "array", "description": "Primary coder labels."},
                "coder_two": {"type": "array", "description": "Secondary coder labels."},
            },
            "required": ["coder_one", "coder_two"],
        },
    },
    {
        "name": "render_codebook_report",
        "description": "Combine tagging, co-occurrence, saturation, and optional kappa into Markdown or JSON.",
        "parameters": {
            "type": "object",
            "properties": {
                "responses": {"type": "array", "description": "Open-ended responses."},
                "codebook": {"type": "object", "description": "Codebook mapping."},
                "window_size": {"type": "integer", "description": "Saturation window size (default 3)."},
                "format": {"type": "string", "enum": ["markdown", "json"], "description": "Output format."},
            },
            "required": ["responses", "codebook"],
        },
    },
]


def _extract_response(entry: Any, idx: int) -> tuple[str, str]:
    if isinstance(entry, dict):
        rid = str(entry.get("id") or f"R-{idx}").strip()
        text = str(entry.get("text") or entry.get("response") or "").strip()
        return rid, text
    return f"R-{idx}", str(entry).strip()


def _validate_codebook(codebook: dict[str, Any]) -> dict[str, list[str]]:
    if not isinstance(codebook, dict) or not codebook:
        raise ValueError("codebook must be a non-empty object mapping code -> keyword list.")
    clean: dict[str, list[str]] = {}
    for code, patterns in codebook.items():
        if not isinstance(patterns, list) or not patterns:
            raise ValueError(f"Code '{code}' must map to a non-empty list of patterns.")
        clean[str(code).strip()] = [str(p).strip() for p in patterns if str(p).strip()]
    return clean


def tag_responses(
    responses: list[Any],
    codebook: dict[str, Any],
    use_regex: bool = False,
) -> dict[str, Any]:
    if not isinstance(responses, list) or not responses:
        raise ValueError("responses must be a non-empty list.")
    book = _validate_codebook(codebook)
    compiled: dict[str, list[re.Pattern[str]]] = {}
    if use_regex:
        for code, pats in book.items():
            try:
                compiled[code] = [re.compile(p, re.IGNORECASE) for p in pats]
            except re.error as exc:
                raise ValueError(f"Invalid regex in code '{code}': {exc}") from exc

    tagged: list[dict[str, Any]] = []
    code_counts: Counter[str] = Counter()
    untagged = 0
    for idx, entry in enumerate(responses, start=1):
        rid, text = _extract_response(entry, idx)
        lowered = text.lower()
        hits: list[str] = []
        matched_terms: dict[str, list[str]] = {}
        for code, pats in book.items():
            found: list[str] = []
            if use_regex:
                for pat in compiled[code]:
                    m = pat.search(text)
                    if m:
                        found.append(m.group(0))
            else:
                for kw in pats:
                    if kw.lower() in lowered:
                        found.append(kw)
            if found:
                hits.append(code)
                matched_terms[code] = found[:4]
                code_counts[code] += 1
        if not hits:
            untagged += 1
        tagged.append({"id": rid, "text": text[:140], "codes": sorted(hits), "matches": matched_terms})

    n = len(tagged)
    return {
        "response_count": n,
        "code_count": len(book),
        "tagged_count": n - untagged,
        "untagged_count": untagged,
        "coverage_ratio": round((n - untagged) / n, 3),
        "code_frequencies": dict(code_counts.most_common()),
        "items": tagged,
    }


def compute_cooccurrence_matrix(
    responses: list[Any] | None = None,
    codebook: dict[str, Any] | None = None,
    tag_lists: list[list[str]] | None = None,
) -> dict[str, Any]:
    if tag_lists is not None:
        sets = [sorted({str(t).strip() for t in row if str(t).strip()}) for row in tag_lists]
    elif responses is not None and codebook is not None:
        tagged = tag_responses(responses, codebook)
        sets = [it["codes"] for it in tagged["items"]]
    else:
        raise ValueError("Provide either tag_lists or both responses and codebook.")

    all_codes = sorted({c for row in sets for c in row})
    matrix: dict[str, dict[str, int]] = {c: {o: 0 for o in all_codes} for c in all_codes}
    pair_counts: Counter[tuple[str, str]] = Counter()
    for row in sets:
        for i, left in enumerate(row):
            matrix[left][left] += 1
            for right in row[i + 1 :]:
                matrix[left][right] += 1
                matrix[right][left] += 1
                pair_counts[(left, right)] += 1

    top_pairs = [
        {"code_left": a, "code_right": b, "count": cnt}
        for (a, b), cnt in pair_counts.most_common(10)
    ]
    return {"codes": all_codes, "matrix": matrix, "top_pairs": top_pairs}


def check_thematic_saturation(
    responses: list[Any],
    codebook: dict[str, Any],
    window_size: int = 3,
    stable_windows: int = 2,
) -> dict[str, Any]:
    tagged = tag_responses(responses, codebook)
    items = tagged["items"]
    wsize = max(1, int(window_size))
    seen: set[str] = set()
    windows: list[dict[str, Any]] = []
    zero_streak = 0
    saturated_at: int | None = None

    for start in range(0, len(items), wsize):
        chunk = items[start : start + wsize]
        found_now = {c for it in chunk for c in it["codes"]}
        new_codes = sorted(found_now - seen)
        seen.update(new_codes)
        if not new_codes:
            zero_streak += 1
        else:
            zero_streak = 0
        win_idx = len(windows) + 1
        if zero_streak >= max(1, int(stable_windows)) and saturated_at is None and seen:
            saturated_at = win_idx
        windows.append({
            "window": win_idx,
            "range": [start + 1, min(len(items), start + wsize)],
            "new_codes": new_codes,
            "new_count": len(new_codes),
            "cumulative_codes": len(seen),
        })

    return {
        "window_size": wsize,
        "total_discovered_codes": len(seen),
        "total_possible_codes": len(codebook),
        "saturated": saturated_at is not None,
        "saturated_at_window": saturated_at,
        "windows": windows,
    }


def compute_intercoder_kappa(coder_one: list[Any], coder_two: list[Any]) -> dict[str, Any]:
    if not isinstance(coder_one, list) or not isinstance(coder_two, list):
        raise ValueError("coder_one and coder_two must be lists.")
    if not coder_one or len(coder_one) != len(coder_two):
        raise ValueError("coder_one and coder_two must be non-empty lists of equal length.")

    n = len(coder_one)
    a = [str(x).strip() for x in coder_one]
    b = [str(x).strip() for x in coder_two]
    agree = sum(1 for x, y in zip(a, b) if x == y)
    po = agree / n
    ca = Counter(a)
    cb = Counter(b)
    labels = set(ca.keys()) | set(cb.keys())
    pe = sum((ca[lbl] / n) * (cb[lbl] / n) for lbl in labels)

    if pe >= 1.0:
        kappa = 1.0 if po >= 1.0 else 0.0
    else:
        kappa = (po - pe) / (1.0 - pe)

    if kappa >= 0.81:
        tier = "almost_perfect"
    elif kappa >= 0.61:
        tier = "substantial"
    elif kappa >= 0.41:
        tier = "moderate"
    elif kappa >= 0.21:
        tier = "fair"
    else:
        tier = "slight_or_poor"

    disagreements = [
        {"index": i, "coder_one": x, "coder_two": y}
        for i, (x, y) in enumerate(zip(a, b))
        if x != y
    ]
    return {
        "item_count": n,
        "agreement_count": agree,
        "percent_agreement": round(po, 4),
        "expected_agreement": round(pe, 4),
        "kappa": round(kappa, 4),
        "interpretation": tier,
        "disagreements": disagreements,
    }


def render_codebook_report(
    responses: list[Any],
    codebook: dict[str, Any],
    window_size: int = 3,
    output_format: str = "markdown",
) -> dict[str, Any]:
    fmt = str(output_format or "markdown").strip().lower()
    if fmt not in {"markdown", "json"}:
        raise ValueError("format must be 'markdown' or 'json'.")
    tagged = tag_responses(responses, codebook)
    cooc = compute_cooccurrence_matrix(responses=responses, codebook=codebook)
    sat = check_thematic_saturation(responses, codebook, window_size=window_size)
    payload = {"tagging": tagged, "cooccurrence": cooc, "saturation": sat}
    if fmt == "json":
        return {"format": "json", "report": payload}
    lines = [
        "# Open-Ended Survey Coding Report",
        "",
        f"- **Responses**: {tagged['response_count']} (tagged {tagged['tagged_count']}, coverage {round(tagged['coverage_ratio'] * 100, 1)}%)",
        f"- **Saturation**: {'saturated' if sat['saturated'] else 'still discovering'} ({sat['total_discovered_codes']}/{sat['total_possible_codes']} codes)",
        "",
        "## Code Frequencies",
        "",
        "| Code | Count |",
        "| --- | --- |",
    ]
    for code, cnt in tagged["code_frequencies"].items():
        lines.append(f"| {code} | {cnt} |")
    if cooc["top_pairs"]:
        lines.extend(["", "## Top Co-Occurring Themes", ""])
        for p in cooc["top_pairs"][:5]:
            lines.append(f"- `{p['code_left']}` + `{p['code_right']}`: {p['count']}")
    return {"format": "markdown", "markdown": "\n".join(lines), "summary": payload}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    params = args or {}
    if not isinstance(params, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": "args must be a JSON object."}
    try:
        if name == "tag_responses":
            res = tag_responses(params.get("responses", []), params.get("codebook", {}), bool(params.get("use_regex", False)))
        elif name == "compute_cooccurrence_matrix":
            res = compute_cooccurrence_matrix(params.get("responses"), params.get("codebook"), params.get("tag_lists"))
        elif name == "check_thematic_saturation":
            res = check_thematic_saturation(
                params.get("responses", []), params.get("codebook", {}),
                int(params.get("window_size", 3)), int(params.get("stable_windows", 2)),
            )
        elif name == "compute_intercoder_kappa":
            res = compute_intercoder_kappa(params.get("coder_one", []), params.get("coder_two", []))
        elif name == "render_codebook_report":
            res = render_codebook_report(
                params.get("responses", []), params.get("codebook", {}),
                int(params.get("window_size", 3)), params.get("format", "markdown"),
            )
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (ValueError, TypeError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Survey Open Coder CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available tools as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.print_help(sys.stderr)
        return 2
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "plugin_id": PLUGIN_ID, "error": f"Invalid JSON args: {exc}"}))
        return 1
    out = handle_tool(ns.tool, parsed_args)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
