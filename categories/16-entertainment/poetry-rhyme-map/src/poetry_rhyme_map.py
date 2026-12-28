"""Pure Python 3.12 stdlib poetry rhyme-scheme, syllable, and stanza analyzer."""

from __future__ import annotations

import argparse
import json
import math
import re
from collections import Counter, defaultdict
from typing import Any

PLUGIN_ID = "superai-poetry-rhyme-map"

# Common irregular/eye-rhyme families mapped to canonical phonetic tails
PHONETIC_OVERRIDES: dict[str, str] = {
    "blue": "oo", "true": "oo", "you": "oo", "do": "oo", "to": "oo", "too": "oo",
    "two": "oo", "through": "oo", "flew": "oo", "knew": "oo", "new": "oo", "dew": "oo",
    "grew": "oo", "view": "oo", "hue": "oo", "shoe": "oo", "crew": "oo",
    "night": "ight", "light": "ight", "bright": "ight", "sight": "ight", "fight": "ight",
    "flight": "ight", "might": "ight", "right": "ight", "white": "ight", "kite": "ight",
    "bite": "ight", "write": "ight", "delight": "ight", "height": "ight",
    "day": "ay", "way": "ay", "say": "ay", "play": "ay", "stay": "ay", "may": "ay",
    "gray": "ay", "grey": "ay", "weigh": "ay", "obey": "ay", "away": "ay", "today": "ay",
    "love": "uv", "dove": "uv", "above": "uv", "glove": "uv", "shove": "uv",
    "sea": "ee", "see": "ee", "free": "ee", "tree": "ee", "be": "ee", "me": "ee",
    "we": "ee", "he": "ee", "she": "ee", "key": "ee", "thee": "ee", "agree": "ee",
    "time": "ime", "rhyme": "ime", "climb": "ime", "chime": "ime", "prime": "ime",
    "rain": "ain", "pain": "ain", "lane": "ain", "name": "ame", "same": "ame", "flame": "ame",
    "sky": "ai", "fly": "ai", "high": "ai", "sigh": "ai", "by": "ai", "my": "ai",
    "try": "ai", "cry": "ai", "dry": "ai", "lie": "ai", "die": "ai", "eye": "ai",
    "one": "un", "sun": "un", "run": "un", "done": "un", "won": "un", "none": "un",
    "heart": "art", "part": "art", "start": "art", "art": "art", "apart": "art",
    "red": "ed", "bed": "ed", "said": "ed", "head": "ed", "dead": "ed", "bread": "ed",
    "sweet": "eet", "meet": "eet", "feet": "eet", "street": "eet", "beat": "eet", "heat": "eet",
    "seat": "eet", "neat": "eet", "fleet": "eet", "greet": "eet", "complete": "eet", "sheet": "eet",
}

KNOWN_FORMS: dict[str, str] = {
    "AA": "couplet",
    "AABB": "AABB rhyming couplets",
    "ABAB": "ABAB alternating quatrain",
    "ABBA": "ABBA enclosed quatrain",
    "ABCB": "ballad quatrain",
    "AAAA": "monorhyme quatrain",
    "AAA": "triplet tercet",
    "ABA": "terza rima stanza",
    "AABBA": "limerick",
    "ABABCC": "sestet / Venus and Adonis stanza",
    "ABABCDCDEFEFGG": "Shakespearean sonnet",
    "ABBAABBACDECDE": "Petrarchan sonnet",
    "ABBAABBACDCDCD": "Petrarchan sonnet (alt sestet)",
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "analyze_rhyme_scheme",
        "description": "Detect end-rhyme schemes (ABAB, AABB, ABBA, limerick, sonnet) across lines and stanzas.",
        "inputSchema": {
            "type": "object",
            "required": ["poem"],
            "properties": {
                "poem": {"type": "string"},
            },
        },
    },
    {
        "name": "count_syllables_and_meter",
        "description": "Estimate syllable counts per word and line, meter hints, and line-length symmetry.",
        "inputSchema": {
            "type": "object",
            "required": ["poem"],
            "properties": {
                "poem": {"type": "string"},
            },
        },
    },
    {
        "name": "compare_rhyme_pair",
        "description": "Compare two English words for exact rhyme, assonance, or consonance with phonetic tails.",
        "inputSchema": {
            "type": "object",
            "required": ["word_a", "word_b"],
            "properties": {
                "word_a": {"type": "string"},
                "word_b": {"type": "string"},
            },
        },
    },
    {
        "name": "audit_stanza_structure",
        "description": "Audit stanza balance, repeated refrains, internal rhymes, and scheme consistency.",
        "inputSchema": {
            "type": "object",
            "required": ["poem"],
            "properties": {
                "poem": {"type": "string"},
            },
        },
    },
]


def _clean_word(word: str) -> str:
    return re.sub(r"[^a-z]", "", word.lower())


def _extract_words(line: str) -> list[str]:
    return [w for w in (_clean_word(tok) for tok in re.findall(r"[A-Za-z']+", line)) if w]


def _rhyme_tail(word: str) -> str:
    w = _clean_word(word)
    if not w:
        return ""
    if w in PHONETIC_OVERRIDES:
        return PHONETIC_OVERRIDES[w]
    m_silent = re.search(r"([aeiouy]+[^aeiouy]+e)$", w)
    if m_silent:
        return m_silent.group(1)
    m_tail = re.search(r"([aeiouy]+[^aeiouy]*)$", w)
    if m_tail:
        return m_tail.group(1)
    return w[-2:]


def _vowel_nucleus(tail: str) -> str:
    m = re.match(r"([aeiouy]+)", tail)
    return m.group(1) if m else ""


def _coda(tail: str) -> str:
    m = re.match(r"[aeiouy]+(.*)", tail)
    return m.group(1) if m else tail


def _count_word_syllables(word: str) -> int:
    w = _clean_word(word)
    if not w:
        return 0
    if len(w) <= 3:
        return 1
    groups = re.findall(r"[aeiouy]+", w)
    count = len(groups)
    # Silent trailing 'e'
    if w.endswith("e") and not w.endswith(("le", "ee", "ie", "ye", "oe", "ue")) and count > 1:
        count -= 1
    # '-ed' often silent unless after 't' or 'd'
    elif w.endswith("ed") and len(w) > 3 and w[-3] not in {"t", "d"} and count > 1:
        count -= 1
    # Consonant + 'le' adds a syllable if stripped earlier
    if w.endswith("le") and len(w) > 2 and w[-3] not in "aeiouy" and count == 0:
        count = 1
    return max(1, count)


def _split_stanzas(poem: str) -> list[list[str]]:
    if not isinstance(poem, str) or not poem.strip():
        raise ValueError("poem must be a non-empty string.")
    stanzas: list[list[str]] = []
    cur: list[str] = []
    for raw in poem.splitlines():
        if not raw.strip():
            if cur:
                stanzas.append(cur)
                cur = []
        else:
            cur.append(raw.strip())
    if cur:
        stanzas.append(cur)
    if not stanzas:
        raise ValueError("poem contains no non-blank lines.")
    return stanzas


def _assign_letters(keys: list[str]) -> list[str]:
    mapping: dict[str, str] = {}
    out: list[str] = []
    alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    for key in keys:
        if not key:
            out.append("?")
            continue
        if key not in mapping:
            idx = len(mapping)
            mapping[key] = alphabet[idx] if idx < len(alphabet) else f"X{idx}"
        out.append(mapping[key])
    return out


def analyze_rhyme_scheme(poem: str) -> dict[str, Any]:
    """Detect end-rhyme schemes, stanza patterns, and recognized poetic forms."""
    stanzas = _split_stanzas(poem)
    all_lines: list[dict[str, Any]] = []
    all_keys: list[str] = []
    stanza_reports: list[dict[str, Any]] = []

    line_no = 1
    for s_idx, lines in enumerate(stanzas, start=1):
        s_keys: list[str] = []
        s_words: list[str] = []
        for ln in lines:
            words = _extract_words(ln)
            end_word = words[-1] if words else ""
            tail = _rhyme_tail(end_word)
            s_keys.append(tail)
            all_keys.append(tail)
            s_words.append(end_word)
            all_lines.append({
                "line_number": line_no,
                "stanza": s_idx,
                "text": ln,
                "end_word": end_word,
                "rhyme_tail": tail,
            })
            line_no += 1
        s_letters = _assign_letters(s_keys)
        s_scheme = "".join(s_letters)
        stanza_reports.append({
            "stanza": s_idx,
            "line_count": len(lines),
            "scheme": s_scheme,
            "recognized_form": KNOWN_FORMS.get(s_scheme),
            "end_words": s_words,
        })

    global_letters = _assign_letters(all_keys)
    for row, ch in zip(all_lines, global_letters):
        row["label"] = ch
    global_scheme = "".join(global_letters)
    rhyme_counts = Counter(k for k in all_keys if k)
    rhymed_lines = sum(c for c in rhyme_counts.values() if c >= 2)
    density = round(rhymed_lines / len(all_lines), 4) if all_lines else 0.0

    form = KNOWN_FORMS.get(global_scheme)
    if not form:
        syl_info = [_count_word_syllables(w) for ln in all_lines for w in []]
        _ = syl_info
        if len(all_lines) == 3:
            counts = [sum(_count_word_syllables(w) for w in _extract_words(ln["text"])) for ln in all_lines]
            if counts == [5, 7, 5]:
                form = "haiku (5-7-5)"
        elif all(sr["scheme"] == stanza_reports[0]["scheme"] for sr in stanza_reports) and len(stanza_reports) > 1:
            base = KNOWN_FORMS.get(stanza_reports[0]["scheme"])
            if base:
                form = f"stanzaic ({base} x{len(stanza_reports)})"

    return {
        "line_count": len(all_lines),
        "stanza_count": len(stanzas),
        "scheme": global_scheme,
        "recognized_form": form or "free/custom",
        "rhyme_density": density,
        "stanzas": stanza_reports,
        "lines": all_lines,
    }


def _meter_hint(mean_syl: float, counts: list[int]) -> str:
    if counts == [5, 7, 5]:
        return "haiku (5-7-5)"
    if abs(mean_syl - 10) <= 0.8:
        return "likely pentameter (~10 syllables/line)"
    if 7.2 <= mean_syl <= 8.8:
        return "likely tetrameter (~8 syllables/line)"
    if 5.2 <= mean_syl <= 6.8:
        return "likely trimeter (~6 syllables/line)"
    return "mixed/free verse"


def count_syllables_and_meter(poem: str) -> dict[str, Any]:
    """Count syllables per word and line and evaluate cadence symmetry."""
    stanzas = _split_stanzas(poem)
    line_stats: list[dict[str, Any]] = []
    totals: list[int] = []
    for s_idx, lines in enumerate(stanzas, start=1):
        for ln in lines:
            words = _extract_words(ln)
            w_counts = [{"word": w, "syllables": _count_word_syllables(w)} for w in words]
            total = sum(x["syllables"] for x in w_counts)
            totals.append(total)
            line_stats.append({
                "stanza": s_idx,
                "text": ln,
                "word_count": len(words),
                "syllables": total,
                "words": w_counts,
            })
    mean_s = sum(totals) / len(totals)
    variance = sum((x - mean_s) ** 2 for x in totals) / len(totals)
    std_s = math.sqrt(variance)
    symmetry = max(0.0, round(1.0 - (std_s / max(mean_s, 1.0)), 4))
    return {
        "line_count": len(totals),
        "total_syllables": sum(totals),
        "line_syllables": totals,
        "mean_syllables": round(mean_s, 3),
        "std_dev": round(std_s, 3),
        "symmetry_score": symmetry,
        "meter_hint": _meter_hint(mean_s, totals),
        "lines": line_stats,
    }


def compare_rhyme_pair(word_a: str, word_b: str) -> dict[str, Any]:
    """Compare two words for exact rhyme, assonance, or consonance."""
    wa = _clean_word(word_a)
    wb = _clean_word(word_b)
    if not wa or not wb:
        raise ValueError("Both word_a and word_b must contain ASCII letters.")
    ta = _rhyme_tail(wa)
    tb = _rhyme_tail(wb)
    if wa == wb:
        rel = "identical_word"
    elif ta == tb:
        rel = "exact_rhyme"
    elif _vowel_nucleus(ta) and _vowel_nucleus(ta) == _vowel_nucleus(tb):
        rel = "assonance"
    elif _coda(ta) and _coda(ta) == _coda(tb):
        rel = "consonance"
    else:
        rel = "none"
    return {
        "word_a": word_a,
        "word_b": word_b,
        "tail_a": ta,
        "tail_b": tb,
        "relationship": rel,
        "rhymes": rel in {"exact_rhyme"},
    }


def audit_stanza_structure(poem: str) -> dict[str, Any]:
    """Audit stanza line balance, refrains, internal rhymes, and scheme consistency."""
    rhyme = analyze_rhyme_scheme(poem)
    stanzas = _split_stanzas(poem)
    sizes = [len(s) for s in stanzas]
    balanced = len(set(sizes)) == 1
    schemes = [s["scheme"] for s in rhyme["stanzas"]]
    consistent_scheme = len(set(schemes)) == 1

    norm_lines = Counter(re.sub(r"[^a-z0-9\s]", "", ln.lower()).strip() for st in stanzas for ln in st)
    refrains = [ln for ln, c in norm_lines.items() if c >= 2 and ln]

    internal_rhymes: list[dict[str, Any]] = []
    line_no = 1
    for st in stanzas:
        for ln in st:
            words = _extract_words(ln)
            groups: dict[str, list[str]] = defaultdict(list)
            for w in dict.fromkeys(words):
                if len(w) >= 3:
                    t = _rhyme_tail(w)
                    if t:
                        groups[t].append(w)
            hits = {k: v for k, v in groups.items() if len(v) >= 2}
            if hits:
                internal_rhymes.append({"line_number": line_no, "text": ln, "groups": hits})
            line_no += 1

    return {
        "stanza_count": len(stanzas),
        "stanza_sizes": sizes,
        "balanced_stanzas": balanced,
        "stanza_schemes": schemes,
        "consistent_scheme": consistent_scheme,
        "recognized_form": rhyme["recognized_form"],
        "refrains": refrains,
        "internal_rhyme_lines": internal_rhymes,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if name == "analyze_rhyme_scheme":
        return analyze_rhyme_scheme(**args)
    if name == "count_syllables_and_meter":
        return count_syllables_and_meter(**args)
    if name == "compare_rhyme_pair":
        return compare_rhyme_pair(**args)
    if name == "audit_stanza_structure":
        return audit_stanza_structure(**args)
    raise ValueError(f"Unknown tool: {name}")


def main() -> None:
    parser = argparse.ArgumentParser(description="End-Rhyme Scheme & Stanza Pattern Analyzer CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP TOOL_SPEC as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON string of tool arguments")
    parsed = parser.parse_args()
    if parsed.list_tools:
        print(json.dumps(TOOL_SPEC, ensure_ascii=False, indent=2))
        return
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>.")
    arguments = json.loads(parsed.args)
    result = handle_tool_call(parsed.tool, arguments)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
