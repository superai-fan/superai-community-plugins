"""Pure-Python English syllable & CJK/kana mora meter analyzer for Haiku, Tanka, Limerick, and Couplets."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-haiku-meter-craft"

SYLLABLE_OVERRIDES: dict[str, int] = {
    "are": 1, "being": 2, "business": 2, "evening": 2, "every": 2, "fire": 1,
    "hour": 1, "idea": 3, "quiet": 2, "poem": 2, "poet": 2, "poetry": 3,
    "queue": 1, "radio": 3, "really": 2, "science": 2, "silence": 2, "silent": 2,
    "smile": 1, "someone": 2, "somewhere": 2, "therefore": 2, "tired": 1,
    "water": 2, "world": 1, "orange": 2, "people": 2, "simple": 2, "maple": 2,
    "rhythm": 2, "prism": 2, "blossom": 2, "shadow": 2, "meadow": 2, "autumn": 2,
}

SMALL_KANA = set("ゃゅょぁぃぅぇぉャュョァィゥェォ")

POEM_FORMS: dict[str, dict[str, Any]] = {
    "haiku": {"counts": [5, 7, 5], "tolerance": 0, "description": "3-line 5-7-5 unrhymed nature poem."},
    "tanka": {"counts": [5, 7, 5, 7, 7], "tolerance": 0, "description": "5-line 5-7-5-7-7 Japanese lyrical form."},
    "limerick": {"counts": [8, 8, 5, 5, 8], "tolerance": 1, "rhyme": "AABBA", "description": "5-line humorous AABBA verse."},
    "couplet": {"counts": [10, 10], "tolerance": 2, "rhyme": "AA", "description": "2-line balanced rhyming pair."},
    "quatrain": {"counts": [8, 8, 8, 8], "tolerance": 2, "description": "4-line balanced stanza."},
}

KIGO_WORDS: dict[str, tuple[str, ...]] = {
    "spring": ("blossom", "cherry", "sakura", "sprout", "meadow", "breeze", "bloom", "春", "樱", "花", "柳", "燕", "暖"),
    "summer": ("sun", "heat", "cicada", "lotus", "thunder", "firefly", "dew", "夏", "蝉", "荷", "萤", "暑", "雨"),
    "autumn": ("autumn", "fall", "maple", "moon", "harvest", "frost", "cricket", "秋", "枫", "月", "霜", "菊", "雁"),
    "winter": ("winter", "snow", "ice", "cold", "hearth", "pine", "lantern", "冬", "雪", "冰", "寒", "梅", "霜"),
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "count_syllables",
        "description": "Estimate English syllables and CJK/kana mora counts per word and line.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "Single line or multi-line poem text."},
            },
            "required": ["text"],
        },
    },
    {
        "name": "check_poem_form",
        "description": "Validate a poem's syllable/mora counts against haiku, tanka, limerick, couplet, or quatrain forms.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "poem": {"type": "string", "description": "Multi-line poem text."},
                "form": {"type": "string", "enum": list(POEM_FORMS.keys()), "description": "Target poetic form (default haiku)."},
            },
            "required": ["poem"],
        },
    },
    {
        "name": "analyze_rhyme_and_kigo",
        "description": "Detect approximate end-rhyme scheme and bilingual seasonal kigo imagery.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "poem": {"type": "string", "description": "Multi-line poem text."},
            },
            "required": ["poem"],
        },
    },
    {
        "name": "suggest_meter_revisions",
        "description": "Produce line-by-line trim/expand suggestions to match a target poetic meter.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "poem": {"type": "string", "description": "Poem text."},
                "form": {"type": "string", "enum": list(POEM_FORMS.keys()), "description": "Target form (default haiku)."},
            },
            "required": ["poem"],
        },
    },
]


def _is_cjk_char(ch: str) -> bool:
    code = ord(ch)
    return 0x4E00 <= code <= 0x9FFF


def _is_kana(ch: str) -> bool:
    code = ord(ch)
    return (0x3040 <= code <= 0x309F) or (0x30A0 <= code <= 0x30FF)


def _english_word_syllables(word: str) -> int:
    clean = re.sub(r"[^a-z]", "", word.lower())
    if not clean:
        return 0
    if clean in SYLLABLE_OVERRIDES:
        return SYLLABLE_OVERRIDES[clean]
    if len(clean) <= 3:
        return 1
    groups = re.findall(r"[aeiouy]+", clean)
    count = len(groups)
    # Subtract silent trailing 'e' unless ending in consonant + 'le'.
    if clean.endswith("e") and not (clean.endswith("le") and len(clean) > 2 and clean[-3] not in "aeiouy"):
        if count > 1:
            count -= 1
    # Adjust common suffixes.
    if clean.endswith(("es", "ed")) and not clean.endswith(("ted", "ded", "ses", "zes", "ches", "shes", "ges")):
        if len(groups) > 1:
            count = max(1, count - 1)
    if clean.endswith("ia") or clean.endswith("io"):
        count += 1
    return max(1, count)


def _analyze_line(line: str) -> dict[str, Any]:
    words_info: list[dict[str, Any]] = []
    total = 0
    cjk_mora = 0
    en_syllables = 0
    for token in re.findall(r"[A-Za-z']+|\d+|[\u3040-\u30ff\u4e00-\u9fff]+", line):
        if token[0].isascii() and token[0].isalpha():
            cnt = _english_word_syllables(token)
            en_syllables += cnt
            total += cnt
            words_info.append({"token": token, "units": cnt, "kind": "en_word"})
        elif token.isdigit():
            cnt = max(1, len(token))
            total += cnt
            words_info.append({"token": token, "units": cnt, "kind": "number"})
        else:
            cnt = 0
            for ch in token:
                if _is_cjk_char(ch):
                    cnt += 1
                elif _is_kana(ch) and ch not in SMALL_KANA:
                    cnt += 1
            cjk_mora += cnt
            total += cnt
            words_info.append({"token": token, "units": cnt, "kind": "cjk_kana"})
    return {
        "line": line.strip(),
        "total_units": total,
        "english_syllables": en_syllables,
        "cjk_kana_mora": cjk_mora,
        "tokens": words_info,
    }


def count_syllables(text: str) -> dict[str, Any]:
    """Count estimated syllables (English) and mora (CJK/kana) per line."""
    raw_lines = [ln for ln in text.replace("\r\n", "\n").splitlines() if ln.strip()]
    if not raw_lines:
        raise ValueError("text cannot be empty.")
    analyzed = [_analyze_line(ln) for ln in raw_lines]
    return {
        "line_count": len(analyzed),
        "counts": [item["total_units"] for item in analyzed],
        "total_units": sum(item["total_units"] for item in analyzed),
        "lines": analyzed,
    }


def _rhyme_key(line: str) -> str:
    tokens = re.findall(r"[A-Za-z]+|[\u4e00-\u9fff]", line.lower())
    if not tokens:
        return ""
    last = tokens[-1]
    if not last.isascii():
        return last
    if len(last) <= 2:
        return last
    # Keep silent trailing 'e' anchored to its preceding vowel+consonant cluster.
    silent_e = re.search(r"([aeiouy]+[^aeiouy]+e)$", last)
    if silent_e:
        return silent_e.group(1)
    match = re.search(r"([aeiouy]+[^aeiouy]*)$", last)
    return match.group(1) if match else last[-2:]


def analyze_rhyme_and_kigo(poem: str) -> dict[str, Any]:
    """Detect approximate end-rhyme scheme labels and seasonal kigo imagery."""
    raw_lines = [ln.strip() for ln in poem.replace("\r\n", "\n").splitlines() if ln.strip()]
    if not raw_lines:
        raise ValueError("poem cannot be empty.")
    key_to_label: dict[str, str] = {}
    labels: list[str] = []
    next_code = 65
    end_keys: list[str] = []
    for ln in raw_lines:
        rk = _rhyme_key(ln)
        end_keys.append(rk)
        if rk not in key_to_label:
            key_to_label[rk] = chr(next_code)
            next_code = min(90, next_code + 1)
        labels.append(key_to_label[rk])

    lower_text = poem.lower()
    detected_kigo: dict[str, list[str]] = {}
    for season, words in KIGO_WORDS.items():
        hits: list[str] = []
        for w in words:
            if w.isascii():
                if re.search(rf"\b{re.escape(w)}\b", lower_text):
                    hits.append(w)
            elif w in poem:
                hits.append(w)
        if hits:
            detected_kigo[season] = sorted(set(hits))

    return {
        "line_count": len(raw_lines),
        "rhyme_scheme": "".join(labels),
        "end_rhyme_keys": end_keys,
        "has_kigo": bool(detected_kigo),
        "detected_kigo": detected_kigo,
    }


def check_poem_form(poem: str, form: str = "haiku") -> dict[str, Any]:
    """Validate poem line counts and syllable/mora targets against a chosen poetic form."""
    form_key = form.strip().lower()
    if form_key not in POEM_FORMS:
        raise ValueError(f"Unsupported form {form!r}. Choose from {sorted(POEM_FORMS)}.")
    spec = POEM_FORMS[form_key]
    target_counts: list[int] = spec["counts"]
    tolerance = int(spec["tolerance"])
    counted = count_syllables(poem)
    actual_counts = counted["counts"]
    line_checks: list[dict[str, Any]] = []
    all_ok = len(actual_counts) == len(target_counts)

    for idx, target in enumerate(target_counts):
        actual = actual_counts[idx] if idx < len(actual_counts) else 0
        delta = actual - target
        ok = abs(delta) <= tolerance and idx < len(actual_counts)
        if not ok:
            all_ok = False
        line_checks.append(
            {
                "line_number": idx + 1,
                "text": counted["lines"][idx]["line"] if idx < len(counted["lines"]) else "",
                "target": target,
                "actual": actual,
                "delta": delta,
                "ok": ok,
            }
        )

    rhyme_info = analyze_rhyme_and_kigo(poem)
    return {
        "form": form_key,
        "description": spec["description"],
        "matches_form": all_ok,
        "target_pattern": target_counts,
        "actual_pattern": actual_counts,
        "tolerance": tolerance,
        "line_checks": line_checks,
        "rhyme_scheme": rhyme_info["rhyme_scheme"],
        "detected_kigo": rhyme_info["detected_kigo"],
    }


def suggest_meter_revisions(poem: str, form: str = "haiku") -> dict[str, Any]:
    """Emit actionable trim/expand advice per line to hit the target meter."""
    check = check_poem_form(poem, form=form)
    suggestions: list[dict[str, Any]] = []
    target_len = len(check["target_pattern"])
    actual_len = len(check["actual_pattern"])
    if actual_len < target_len:
        suggestions.append({"line_number": 0, "action": "add_lines", "message": f"Add {target_len - actual_len} more line(s) for '{check['form']}'."})
    elif actual_len > target_len:
        suggestions.append({"line_number": 0, "action": "merge_or_trim_lines", "message": f"Remove or merge {actual_len - target_len} extra line(s) for '{check['form']}'."})
    for row in check["line_checks"]:
        if row["ok"]:
            suggestions.append({"line_number": row["line_number"], "action": "keep", "message": f"Line {row['line_number']} fits target ({row['actual']}/{row['target']})."})
        elif row["delta"] > 0:
            suggestions.append({"line_number": row["line_number"], "action": "trim", "message": f"Trim ~{row['delta']} syllable(s)/mora from line {row['line_number']} ({row['actual']} -> {row['target']})."})
        else:
            suggestions.append({"line_number": row["line_number"], "action": "expand", "message": f"Add ~{abs(row['delta'])} syllable(s)/mora to line {row['line_number']} ({row['actual']} -> {row['target']})."})
    return {
        "form": check["form"],
        "matches_form": check["matches_form"],
        "target_pattern": check["target_pattern"],
        "actual_pattern": check["actual_pattern"],
        "suggestions": suggestions,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the corresponding poetic meter function."""
    args = arguments or {}
    if name == "count_syllables":
        return count_syllables(text=str(args["text"]))
    if name == "check_poem_form":
        return check_poem_form(poem=str(args["poem"]), form=str(args.get("form", "haiku")))
    if name == "analyze_rhyme_and_kigo":
        return analyze_rhyme_and_kigo(poem=str(args["poem"]))
    if name == "suggest_meter_revisions":
        return suggest_meter_revisions(poem=str(args["poem"]), form=str(args.get("form", "haiku")))
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Haiku, Tanka & Poetic Rhythm Analyzer CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string for the tool.")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>.")
    result = handle_tool_call(ns.tool, json.loads(ns.args))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
