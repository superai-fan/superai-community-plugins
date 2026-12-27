"""Pure Python 3.12 stdlib music-theory cadence, inversion, and ear-training quiz lab."""

from __future__ import annotations

import argparse
import json
import random
import re
from collections import defaultdict
from typing import Any

PLUGIN_ID = "superai-chord-ear-quiz"

NOTE_TO_PC: dict[str, int] = {
    "C": 0, "B#": 0, "C#": 1, "Db": 1, "D": 2, "D#": 3, "Eb": 3,
    "E": 4, "Fb": 4, "E#": 5, "F": 5, "F#": 6, "Gb": 6, "G": 7,
    "G#": 8, "Ab": 8, "A": 9, "A#": 10, "Bb": 10, "B": 11, "Cb": 11,
}
SHARP_NAMES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")
FLAT_NAMES = ("C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B")
QUIZ_KEYS: tuple[tuple[str, int, bool], ...] = (
    ("C", 0, False), ("G", 7, False), ("D", 2, False), ("A", 9, False),
    ("F", 5, True), ("Bb", 10, True), ("Eb", 3, True),
)
MAJOR_SCALE = (0, 2, 4, 5, 7, 9, 11)
MAJOR_QUAL = ("", "m", "m", "", "", "m", "dim")
DEGREE_NAMES = ("Tonic (I)", "Supertonic (ii)", "Mediant (iii)", "Subdominant (IV)", "Dominant (V)", "Submediant (vi)", "Leading Tone (vii°)")

CHORD_INTERVALS: dict[str, tuple[int, ...]] = {
    "major": (0, 4, 7),
    "minor": (0, 3, 7),
    "diminished": (0, 3, 6),
    "augmented": (0, 4, 8),
    "maj7": (0, 4, 7, 11),
    "dom7": (0, 4, 7, 10),
    "min7": (0, 3, 7, 10),
    "half_dim7": (0, 3, 6, 10),
}

TRIAD_FIGURES = ("5/3", "6", "6/4")
SEVENTH_FIGURES = ("7", "6/5", "4/3", "4/2")
INV_LABELS = ("root_position", "first_inversion", "second_inversion", "third_inversion")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "generate_quiz",
        "description": "Generate a seeded music-theory quiz on cadences, chord qualities, inversions, and scale degrees.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "count": {"type": "integer", "minimum": 1, "maximum": 20, "default": 6},
                "topics": {"type": "array", "items": {"type": "string"}},
                "seed": {"type": "integer", "default": 42},
                "include_answers": {"type": "boolean", "default": True},
            },
        },
    },
    {
        "name": "grade_quiz",
        "description": "Grade user answers against a seeded quiz with per-topic accuracy and explanations.",
        "inputSchema": {
            "type": "object",
            "required": ["answers"],
            "properties": {
                "answers": {"type": "array", "items": {"type": "string"}},
                "count": {"type": "integer", "minimum": 1, "maximum": 20, "default": 6},
                "topics": {"type": "array", "items": {"type": "string"}},
                "seed": {"type": "integer", "default": 42},
            },
        },
    },
    {
        "name": "identify_cadence",
        "description": "Classify a 2- or 3-chord cadence in a major key as authentic, plagal, half, deceptive, or ii-V-I.",
        "inputSchema": {
            "type": "object",
            "required": ["key", "chords"],
            "properties": {
                "key": {"type": "string"},
                "chords": {"type": "array", "items": {"type": "string"}},
            },
        },
    },
    {
        "name": "identify_chord_inversion",
        "description": "Identify root position vs 1st/2nd/3rd inversion and figured bass from a chord symbol and bass note.",
        "inputSchema": {
            "type": "object",
            "required": ["chord"],
            "properties": {
                "chord": {"type": "string"},
                "bass": {"type": "string"},
            },
        },
    },
]


def _spell(pc: int, use_flats: bool) -> str:
    return (FLAT_NAMES if use_flats else SHARP_NAMES)[pc % 12]


def _parse_note_pc(raw: str) -> int:
    m = re.fullmatch(r"([A-Ga-g])([#b♯♭]?)(-?\d*)", raw.strip())
    if not m:
        raise ValueError(f"Invalid note: {raw!r}.")
    name = m.group(1).upper() + m.group(2).replace("♯", "#").replace("♭", "b")
    if name not in NOTE_TO_PC:
        raise ValueError(f"Unsupported note: {name!r}.")
    return NOTE_TO_PC[name]


def _parse_chord(symbol: str) -> tuple[int, str, str | None]:
    raw = symbol.strip()
    bass = None
    core = raw
    if "/" in raw:
        core, bass = raw.split("/", 1)
    m = re.fullmatch(r"([A-Ga-g])([#b♯♭]?)(.*)", core.strip())
    if not m:
        raise ValueError(f"Cannot parse chord: {symbol!r}.")
    pc = _parse_note_pc(m.group(1) + m.group(2))
    q = m.group(3).strip().lower()
    if q in {"", "maj"}:
        qual = "major"
    elif q in {"m", "min", "-"}:
        qual = "minor"
    elif q in {"dim", "°", "o"}:
        qual = "diminished"
    elif q in {"aug", "+"}:
        qual = "augmented"
    elif q in {"maj7", "Δ7"}:
        qual = "maj7"
    elif q in {"7", "dom7"}:
        qual = "dom7"
    elif q in {"m7", "min7", "-7"}:
        qual = "min7"
    elif q in {"m7b5", "ø", "ø7"}:
        qual = "half_dim7"
    else:
        raise ValueError(f"Unsupported chord quality {m.group(3)!r} in {symbol!r}.")
    return pc, qual, (bass.strip() if bass else None)


def identify_chord_inversion(chord: str, bass: str | None = None) -> dict[str, Any]:
    """Identify chord inversion and figured-bass label from chord symbol and bass note."""
    root_pc, qual, slash_bass = _parse_chord(chord)
    bass_label = bass if bass is not None else slash_bass
    bass_pc = _parse_note_pc(bass_label) if bass_label else root_pc
    ivs = CHORD_INTERVALS[qual]
    pcs = [(root_pc + iv) % 12 for iv in ivs]
    if bass_pc not in pcs:
        return {
            "chord": chord,
            "quality": qual,
            "bass": bass_label or SHARP_NAMES[root_pc],
            "inversion": "non_chord_bass",
            "figured_bass": "slash",
            "chord_tones": [SHARP_NAMES[p] for p in pcs],
        }
    idx = pcs.index(bass_pc)
    fig = SEVENTH_FIGURES[idx] if len(ivs) == 4 else TRIAD_FIGURES[idx]
    return {
        "chord": chord,
        "quality": qual,
        "bass": bass_label or SHARP_NAMES[root_pc],
        "inversion": INV_LABELS[idx],
        "figured_bass": fig,
        "chord_tones": [SHARP_NAMES[p] for p in pcs],
    }


def identify_cadence(key: str, chords: list[str]) -> dict[str, Any]:
    """Classify a short chord cadence in a major key."""
    if not isinstance(chords, list) or len(chords) < 2:
        raise ValueError("chords must contain at least 2 chord symbols.")
    tonic_pc = _parse_note_pc(key)
    degrees: list[int | None] = []
    for c in chords:
        pc, _, _ = _parse_chord(c)
        rel = (pc - tonic_pc) % 12
        degrees.append(MAJOR_SCALE.index(rel) if rel in MAJOR_SCALE else None)

    if len(degrees) >= 3 and degrees[-3:] == [1, 4, 0]:
        cad = "ii-V-I authentic"
        desc = "Predominant ii resolves through dominant V to tonic I."
    elif degrees[-2:] == [4, 0]:
        cad = "authentic"
        desc = "Dominant V resolves strongly home to tonic I."
    elif degrees[-2:] == [3, 0]:
        cad = "plagal"
        desc = "Subdominant IV settles peacefully to tonic I (Amen cadence)."
    elif degrees[-2:] == [4, 5]:
        cad = "deceptive"
        desc = "Dominant V surprises by resolving to submediant vi instead of I."
    elif degrees[-1] == 4:
        cad = "half"
        desc = "Phrase pauses on dominant V creating unresolved tension."
    else:
        cad = "other"
        desc = "Non-standard or transitional progression ending."
    return {
        "key": key,
        "chords": chords,
        "cadence": cad,
        "scale_degrees": [d + 1 if d is not None else None for d in degrees],
        "explanation": desc,
    }


def _make_cadence_q(qid: int, rng: random.Random) -> dict[str, Any]:
    k_name, k_pc, use_flats = rng.choice(QUIZ_KEYS)
    cad_type = rng.choice(["authentic", "plagal", "deceptive", "half"])
    I = _spell(k_pc, use_flats)
    ii = _spell((k_pc + 2) % 12, use_flats) + "m"
    IV = _spell((k_pc + 5) % 12, use_flats)
    V = _spell((k_pc + 7) % 12, use_flats) + "7"
    vi = _spell((k_pc + 9) % 12, use_flats) + "m"
    pair = {
        "authentic": f"{V} -> {I}",
        "plagal": f"{IV} -> {I}",
        "deceptive": f"{V} -> {vi}",
        "half": f"{ii} -> {V}",
    }[cad_type]
    opts = ["authentic", "plagal", "deceptive", "half"]
    rng.shuffle(opts)
    return {
        "id": qid,
        "topic": "cadence",
        "prompt": f"In key of {k_name} major, what cadence is '{pair}'?",
        "options": opts,
        "answer": cad_type,
        "explanation": f"In {k_name} major, {pair} forms a classic {cad_type} cadence.",
    }


def _make_quality_q(qid: int, rng: random.Random) -> dict[str, Any]:
    pc = rng.randrange(12)
    use_flats = pc in {1, 3, 5, 8, 10}
    qual = rng.choice(["major", "minor", "diminished", "augmented", "maj7", "dom7", "min7"])
    notes = [_spell((pc + iv) % 12, use_flats) for iv in CHORD_INTERVALS[qual]]
    pool = [q for q in ["major", "minor", "diminished", "augmented", "maj7", "dom7", "min7"] if q != qual]
    opts = [qual] + rng.sample(pool, 3)
    rng.shuffle(opts)
    return {
        "id": qid,
        "topic": "chord_quality",
        "prompt": f"Identify the quality of the chord spelled {' - '.join(notes)}.",
        "options": opts,
        "answer": qual,
        "explanation": f"{' - '.join(notes)} has semitone intervals {list(CHORD_INTERVALS[qual])}, which is {qual}.",
    }


def _make_inversion_q(qid: int, rng: random.Random) -> dict[str, Any]:
    k_name, k_pc, use_flats = rng.choice(QUIZ_KEYS)
    is_seventh = rng.random() < 0.45
    qual = "dom7" if is_seventh else rng.choice(["major", "minor"])
    suffix = "7" if is_seventh else ("" if qual == "major" else "m")
    chord_sym = _spell(k_pc, use_flats) + suffix
    ivs = CHORD_INTERVALS[qual]
    inv_idx = rng.randrange(len(ivs))
    bass_note = _spell((k_pc + ivs[inv_idx]) % 12, use_flats)
    ans = INV_LABELS[inv_idx]
    fig = SEVENTH_FIGURES[inv_idx] if is_seventh else TRIAD_FIGURES[inv_idx]
    opts = list(INV_LABELS if is_seventh else INV_LABELS[:3] + ("third_inversion",))
    rng.shuffle(opts)
    return {
        "id": qid,
        "topic": "inversion",
        "prompt": f"What inversion is {chord_sym}/{bass_note}?",
        "options": opts,
        "answer": ans,
        "explanation": f"{bass_note} is tone #{inv_idx + 1} of {chord_sym}, giving {ans} (figured bass {fig}).",
    }


def _make_degree_q(qid: int, rng: random.Random) -> dict[str, Any]:
    k_name, k_pc, use_flats = rng.choice(QUIZ_KEYS)
    deg = rng.randrange(7)
    target = _spell((k_pc + MAJOR_SCALE[deg]) % 12, use_flats)
    ans = DEGREE_NAMES[deg]
    distractors = rng.sample([d for d in DEGREE_NAMES if d != ans], 3)
    opts = [ans] + distractors
    rng.shuffle(opts)
    return {
        "id": qid,
        "topic": "scale_degree",
        "prompt": f"What scale degree is {target} in {k_name} major?",
        "options": opts,
        "answer": ans,
        "explanation": f"{target} is degree {deg + 1} ({ans}) of the {k_name} major scale.",
    }


def generate_quiz(
    count: int = 6,
    topics: list[str] | None = None,
    seed: int = 42,
    include_answers: bool = True,
) -> dict[str, Any]:
    """Generate a reproducible multiple-choice music-theory quiz."""
    if not (1 <= count <= 20):
        raise ValueError("count must be between 1 and 20.")
    makers = {
        "cadence": _make_cadence_q,
        "chord_quality": _make_quality_q,
        "inversion": _make_inversion_q,
        "scale_degree": _make_degree_q,
    }
    chosen_topics = topics if topics else list(makers.keys())
    for t in chosen_topics:
        if t not in makers:
            raise ValueError(f"Unknown topic {t!r}. Valid: {sorted(makers)}.")
    rng = random.Random(seed)
    questions = []
    for i in range(1, count + 1):
        t = chosen_topics[(i - 1) % len(chosen_topics)]
        q = makers[t](i, rng)
        if not include_answers:
            q = {k: v for k, v in q.items() if k not in {"answer", "explanation"}}
        questions.append(q)
    return {
        "seed": seed,
        "count": len(questions),
        "topics": chosen_topics,
        "include_answers": include_answers,
        "questions": questions,
    }


def grade_quiz(
    answers: list[str],
    count: int = 6,
    topics: list[str] | None = None,
    seed: int = 42,
) -> dict[str, Any]:
    """Grade submitted answers against a deterministically regenerated quiz."""
    quiz = generate_quiz(count=count, topics=topics, seed=seed, include_answers=True)
    questions = quiz["questions"]
    if len(answers) != len(questions):
        raise ValueError(f"Expected {len(questions)} answers, got {len(answers)}.")
    correct = 0
    per_topic: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    review = []
    for q, user_ans in zip(questions, answers):
        ok = user_ans.strip().lower() == q["answer"].strip().lower()
        correct += int(ok)
        per_topic[q["topic"]][1] += 1
        per_topic[q["topic"]][0] += int(ok)
        review.append({
            "id": q["id"],
            "topic": q["topic"],
            "correct": ok,
            "submitted": user_ans,
            "expected": q["answer"],
            "explanation": q["explanation"],
        })
    breakdown = {
        t: {"correct": c, "total": tot, "accuracy": round(c / tot, 3)}
        for t, (c, tot) in sorted(per_topic.items())
    }
    weak_topics = [t for t, stat in breakdown.items() if stat["accuracy"] < 0.7]
    return {
        "seed": seed,
        "score": correct,
        "total": len(questions),
        "percentage": round(correct / len(questions) * 100.0, 1),
        "topic_breakdown": breakdown,
        "weak_topics": weak_topics,
        "review": review,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if name == "generate_quiz":
        return generate_quiz(**args)
    if name == "grade_quiz":
        return grade_quiz(**args)
    if name == "identify_cadence":
        return identify_cadence(**args)
    if name == "identify_chord_inversion":
        return identify_chord_inversion(**args)
    raise ValueError(f"Unknown tool: {name}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Scale Degree, Cadence & Chord Quiz Lab CLI")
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
