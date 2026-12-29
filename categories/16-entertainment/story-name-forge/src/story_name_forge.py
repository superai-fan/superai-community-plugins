"""Pure Python 3.12 stdlib phonotactic fantasy name forge and pronounceability auditor."""

from __future__ import annotations

import argparse
import json
import random
import re
from typing import Any

PLUGIN_ID = "superai-story-name-forge"

CULTURES: dict[str, dict[str, Any]] = {
    "elven": {
        "style": "liquid, melodic, vowel-rich",
        "onsets": ("l", "th", "s", "r", "v", "n", "m", "f", "el", "ar", "sil", "gal"),
        "vowels": ("a", "e", "i", "ae", "ia", "ea", "o", "ie"),
        "codas": ("", "l", "n", "r", "s", "th", "nd", "en"),
        "place_suffixes": ("indor", "valen", "glade", "loren", "spire", "mere"),
        "epithets": ("Starweaver", "Leafsong", "Dawnwalker", "Silverbranch", "Mistwatch"),
        "syllables": (2, 3),
    },
    "nordic": {
        "style": "crisp stops, sturdy consonants",
        "onsets": ("b", "d", "f", "g", "h", "k", "r", "s", "t", "v", "th", "br", "sk", "st"),
        "vowels": ("a", "o", "u", "i", "e", "au", "ei"),
        "codas": ("", "r", "n", "d", "k", "m", "rn", "ld", "rk"),
        "place_suffixes": ("fjord", "heim", "hold", "garth", "vik", "fell"),
        "epithets": ("Ironshield", "Frostborn", "Raveneye", "Stormbreaker", "Oathkeeper"),
        "syllables": (1, 3),
    },
    "imperial": {
        "style": "classical Latinate cadence",
        "onsets": ("c", "l", "m", "n", "p", "r", "s", "t", "v", "aur", "mar", "val", "oct"),
        "vowels": ("a", "e", "i", "o", "u", "ae", "io"),
        "codas": ("", "s", "n", "r", "l", "us", "is", "um", "or"),
        "place_suffixes": ("polis", "ia", "mont", "burg", "gate", "forum"),
        "epithets": ("the Just", "Vanguard", "Highborne", "Suncrest", "Stonehelm"),
        "syllables": (2, 3),
    },
    "desert": {
        "style": "sibilant, warm, open syllables",
        "onsets": ("z", "s", "k", "m", "n", "r", "h", "j", "t", "d", "sh", "kh"),
        "vowels": ("a", "i", "u", "aa", "ai", "o"),
        "codas": ("", "r", "n", "m", "l", "sh", "d", "h"),
        "place_suffixes": ("sands", "oasis", "dunes", "qal", "mir", "spire"),
        "epithets": ("Dunechaser", "Sunblade", "Ashborne", "Glassweaver", "Windrider"),
        "syllables": (2, 3),
    },
    "coastal": {
        "style": "breezy maritime syllables",
        "onsets": ("b", "c", "f", "l", "m", "p", "r", "s", "t", "w", "br", "cr", "mar"),
        "vowels": ("a", "e", "i", "o", "ea", "ou"),
        "codas": ("", "l", "n", "r", "s", "k", "st", "nd"),
        "place_suffixes": ("haven", "port", "bay", "cove", "quay", "reef"),
        "epithets": ("Tidecaller", "Saltbeard", "Gullwing", "Wavecrest", "Keelwatch"),
        "syllables": (2, 3),
    },
    "starfarer": {
        "style": "crisp sci-fi phonotactics",
        "onsets": ("k", "v", "z", "t", "r", "n", "x", "s", "d", "l", "kr", "tr", "ve"),
        "vowels": ("a", "e", "i", "o", "y", "ae", "oi"),
        "codas": ("", "n", "r", "x", "s", "k", "v", "on", "is"),
        "place_suffixes": ("station", "prime", "drift", "reach", "orb", "hub"),
        "epithets": ("Voidrunner", "Starlink", "Pulsewright", "Driftborn", "Vector"),
        "syllables": (2, 3),
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "list_cultures",
        "description": "List built-in phonotactic culture profiles and syllable inventories.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "generate_names",
        "description": "Generate deterministic, pronounceable fantasy names from a culture profile or custom phonemes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "culture": {"type": "string", "default": "elven"},
                "count": {"type": "integer", "minimum": 1, "maximum": 40, "default": 10},
                "include_epithet": {"type": "boolean", "default": False},
                "seed": {"type": "integer", "default": 42},
                "min_length": {"type": "integer", "minimum": 3, "maximum": 12, "default": 4},
                "max_length": {"type": "integer", "minimum": 4, "maximum": 18, "default": 11},
            },
        },
    },
    {
        "name": "score_pronounceability",
        "description": "Score candidate names for pronounceability and detect near-duplicate edit-distance collisions.",
        "inputSchema": {
            "type": "object",
            "required": ["names"],
            "properties": {
                "names": {"type": "array", "items": {"type": "string"}},
                "collision_distance": {"type": "integer", "minimum": 1, "maximum": 4, "default": 2},
            },
        },
    },
    {
        "name": "forge_world_roster",
        "description": "Generate a linked worldbuilding roster of characters, places, factions, and artifacts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "culture": {"type": "string", "default": "elven"},
                "characters": {"type": "integer", "minimum": 1, "maximum": 20, "default": 5},
                "places": {"type": "integer", "minimum": 1, "maximum": 12, "default": 4},
                "factions": {"type": "integer", "minimum": 1, "maximum": 10, "default": 3},
                "artifacts": {"type": "integer", "minimum": 1, "maximum": 10, "default": 3},
                "seed": {"type": "integer", "default": 42},
            },
        },
    },
]


def _levenshtein(a: str, b: str) -> int:
    s1, s2 = a.lower(), b.lower()
    if len(s1) < len(s2):
        s1, s2 = s2, s1
    prev = list(range(len(s2) + 1))
    for i, c1 in enumerate(s1, start=1):
        cur = [i]
        for j, c2 in enumerate(s2, start=1):
            cost = 0 if c1 == c2 else 1
            cur.append(min(cur[j - 1] + 1, prev[j] + 1, prev[j - 1] + cost))
        prev = cur
    return prev[-1]


def _is_pronounceable(name: str) -> bool:
    low = re.sub(r"[^a-z]", "", name.lower())
    if not low:
        return False
    if re.search(r"[^aeiouy]{4,}", low):
        return False
    if re.search(r"[aeiouy]{4,}", low):
        return False
    if re.search(r"(.)\1\1", low):
        return False
    vowels = sum(1 for ch in low if ch in "aeiouy")
    ratio = vowels / len(low)
    return 0.25 <= ratio <= 0.68


def _assemble_word(prof: dict[str, Any], rng: random.Random) -> str:
    lo, hi = prof["syllables"]
    syl_count = rng.randint(lo, hi)
    parts: list[str] = []
    for i in range(syl_count):
        onset = rng.choice(prof["onsets"])
        vowel = rng.choice(prof["vowels"])
        # Prefer open internal syllables for smooth flow
        coda = rng.choice(prof["codas"]) if (i == syl_count - 1 or rng.random() < 0.35) else ""
        parts.append(onset + vowel + coda)
    word = "".join(parts)
    # Collapse triple repeats across syllable joins
    word = re.sub(r"(.)\1{2,}", r"\1\1", word)
    return word.capitalize()


def list_cultures() -> dict[str, Any]:
    """List available cultural phoneme profiles."""
    return {
        "culture_count": len(CULTURES),
        "cultures": [
            {
                "name": name,
                "style": spec["style"],
                "syllable_range": list(spec["syllables"]),
                "onset_count": len(spec["onsets"]),
                "vowel_count": len(spec["vowels"]),
                "coda_count": len(spec["codas"]),
            }
            for name, spec in CULTURES.items()
        ],
    }


def generate_names(
    culture: str = "elven",
    count: int = 10,
    include_epithet: bool = False,
    seed: int = 42,
    min_length: int = 4,
    max_length: int = 11,
) -> dict[str, Any]:
    """Generate deterministic unique pronounceable names from a culture profile."""
    key = culture.strip().lower()
    if key not in CULTURES:
        raise ValueError(f"Unknown culture {culture!r}. Valid: {sorted(CULTURES)}.")
    if not (1 <= count <= 40):
        raise ValueError("count must be between 1 and 40.")
    if min_length > max_length:
        raise ValueError("min_length must be <= max_length.")

    prof = CULTURES[key]
    rng = random.Random(seed)
    names: list[str] = []
    seen_roots: set[str] = set()
    attempts = 0
    while len(names) < count and attempts < count * 80:
        attempts += 1
        word = _assemble_word(prof, rng)
        if not (min_length <= len(word) <= max_length):
            continue
        if not _is_pronounceable(word):
            continue
        if word.lower() in seen_roots:
            continue
        seen_roots.add(word.lower())
        if include_epithet:
            names.append(f"{word} {rng.choice(prof['epithets'])}")
        else:
            names.append(word)

    return {
        "culture": key,
        "seed": seed,
        "requested": count,
        "generated_count": len(names),
        "names": names,
    }


def score_pronounceability(
    names: list[str],
    collision_distance: int = 2,
) -> dict[str, Any]:
    """Score names for phonetic balance and report near-duplicate edit-distance pairs."""
    if not isinstance(names, list) or not names:
        raise ValueError("names must be a non-empty list of strings.")
    if not (1 <= collision_distance <= 4):
        raise ValueError("collision_distance must be between 1 and 4.")

    rows = []
    for raw in names:
        clean = re.sub(r"[^a-z]", "", raw.lower())
        if not clean:
            rows.append({"name": raw, "score": 0, "rating": "invalid", "issues": ["No ASCII letters."]})
            continue
        vowels = sum(1 for ch in clean if ch in "aeiouy")
        v_ratio = vowels / len(clean)
        c_runs = re.findall(r"[^aeiouy]+", clean)
        max_c_run = max((len(r) for r in c_runs), default=0)
        issues: list[str] = []
        score = 100
        if max_c_run >= 4:
            score -= 40
            issues.append(f"Harsh consonant cluster (length {max_c_run}).")
        elif max_c_run == 3:
            score -= 10
        if v_ratio < 0.25 or v_ratio > 0.65:
            score -= 25
            issues.append(f"Unbalanced vowel ratio ({round(v_ratio, 2)}).")
        if len(clean) < 3 or len(clean) > 12:
            score -= 15
            issues.append(f"Unusual length ({len(clean)}).")
        if re.search(r"(.)\1\1", clean):
            score -= 20
            issues.append("Triple repeated character.")
        score = max(0, score)
        rating = "smooth" if score >= 80 else ("fair" if score >= 55 else "awkward")
        rows.append({
            "name": raw,
            "score": score,
            "rating": rating,
            "vowel_ratio": round(v_ratio, 3),
            "max_consonant_run": max_c_run,
            "issues": issues,
        })

    collisions = []
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            d = _levenshtein(names[i], names[j])
            if d <= collision_distance:
                collisions.append({"a": names[i], "b": names[j], "edit_distance": d})

    avg_score = round(sum(r["score"] for r in rows) / len(rows), 2)
    return {
        "name_count": len(rows),
        "average_score": avg_score,
        "collision_count": len(collisions),
        "collisions": collisions,
        "results": rows,
    }


def forge_world_roster(
    culture: str = "elven",
    characters: int = 5,
    places: int = 4,
    factions: int = 3,
    artifacts: int = 3,
    seed: int = 42,
) -> dict[str, Any]:
    """Generate a coherent linked worldbuilding roster from a single reproducible seed."""
    key = culture.strip().lower()
    if key not in CULTURES:
        raise ValueError(f"Unknown culture {culture!r}. Valid: {sorted(CULTURES)}.")
    prof = CULTURES[key]
    rng = random.Random(seed)
    roots = generate_names(key, count=characters + places + factions + artifacts, seed=seed)["names"]
    char_names = [f"{roots[i]} {rng.choice(prof['epithets'])}" for i in range(characters)]
    offset = characters
    place_names = [
        f"{roots[offset + i]}{rng.choice(prof['place_suffixes'])}"
        for i in range(places)
    ]
    offset += places
    faction_prefixes = ("Order of", "House of", "Guild of", "Circle of", "Wardens of")
    faction_names = [
        f"{rng.choice(faction_prefixes)} {roots[offset + i]}"
        for i in range(factions)
    ]
    offset += factions
    artifact_nouns = ("Crown", "Blade", "Lantern", "Tome", "Signet", "Chalice", "Astrolabe")
    artifact_names = [
        f"{rng.choice(artifact_nouns)} of {roots[offset + i]}"
        for i in range(artifacts)
    ]
    return {
        "culture": key,
        "seed": seed,
        "characters": char_names,
        "places": place_names,
        "factions": faction_names,
        "artifacts": artifact_names,
        "pronounceability_summary": score_pronounceability(roots)["average_score"],
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if name == "list_cultures":
        return list_cultures()
    if name == "generate_names":
        return generate_names(**args)
    if name == "score_pronounceability":
        return score_pronounceability(**args)
    if name == "forge_world_roster":
        return forge_world_roster(**args)
    raise ValueError(f"Unknown tool: {name}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Seeded Phonotactic Fantasy Name Forge CLI")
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
