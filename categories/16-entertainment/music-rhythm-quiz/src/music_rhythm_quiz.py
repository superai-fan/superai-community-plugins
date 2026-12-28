"""Pure-Python music theory quiz generator (intervals, chords, modes, key signatures) and adaptive grader."""

from __future__ import annotations

import argparse
import json
import random
import sys
from collections import Counter
from typing import Any

PLUGIN_ID = "superai-music-rhythm-quiz"

NOTES = ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]

INTERVALS: dict[int, dict[str, str]] = {
    1: {"name": "minor 2nd", "abbr": "m2", "feel": "sharp dissonance"},
    2: {"name": "major 2nd", "abbr": "M2", "feel": "mild tension"},
    3: {"name": "minor 3rd", "abbr": "m3", "feel": "warm, somber consonance"},
    4: {"name": "major 3rd", "abbr": "M3", "feel": "bright consonance"},
    5: {"name": "perfect 4th", "abbr": "P4", "feel": "open, expectant"},
    6: {"name": "tritone", "abbr": "TT", "feel": "unstable, restless"},
    7: {"name": "perfect 5th", "abbr": "P5", "feel": "hollow, strong consonance"},
    8: {"name": "minor 6th", "abbr": "m6", "feel": "bittersweet"},
    9: {"name": "major 6th", "abbr": "M6", "feel": "sweet, soaring"},
    10: {"name": "minor 7th", "abbr": "m7", "feel": "bluesy tension"},
    11: {"name": "major 7th", "abbr": "M7", "feel": "dreamy, leading"},
    12: {"name": "octave", "abbr": "P8", "feel": "pure unison doubling"},
}

CHORD_TEMPLATES: dict[str, tuple[int, ...]] = {
    "major": (0, 4, 7),
    "minor": (0, 3, 7),
    "diminished": (0, 3, 6),
    "augmented": (0, 4, 8),
    "major7": (0, 4, 7, 11),
    "dominant7": (0, 4, 7, 10),
    "minor7": (0, 3, 7, 10),
}

MODE_INTERVALS: dict[str, tuple[int, ...]] = {
    "ionian (major)": (0, 2, 4, 5, 7, 9, 11),
    "dorian": (0, 2, 3, 5, 7, 9, 10),
    "phrygian": (0, 1, 3, 5, 7, 8, 10),
    "lydian": (0, 2, 4, 6, 7, 9, 11),
    "mixolydian": (0, 2, 4, 5, 7, 9, 10),
    "aeolian (minor)": (0, 2, 3, 5, 7, 8, 10),
    "locrian": (0, 1, 3, 5, 6, 8, 10),
}

KEY_SIGNATURES: dict[str, str] = {
    "C major": "0 sharps/flats",
    "G major": "1 sharp (F#)",
    "D major": "2 sharps (F#, C#)",
    "A major": "3 sharps (F#, C#, G#)",
    "E major": "4 sharps (F#, C#, G#, D#)",
    "F major": "1 flat (Bb)",
    "Bb major": "2 flats (Bb, Eb)",
    "Eb major": "3 flats (Bb, Eb, Ab)",
    "Ab major": "4 flats (Bb, Eb, Ab, Db)",
}

ALL_TOPICS = ("intervals", "chords", "modes", "key_signatures")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "generate_music_quiz",
        "description": "Generate deterministic music-theory MCQ questions across intervals, chords, modes, and key signatures.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "count": {"type": "integer", "description": "Number of questions (1..20, default 6)."},
                "topics": {"type": "array", "items": {"type": "string"}, "description": "Subset of intervals, chords, modes, key_signatures."},
                "difficulty": {"type": "string", "enum": ["beginner", "intermediate", "advanced"]},
                "seed": {"type": "integer", "description": "Deterministic random seed (default 42)."},
            },
        },
    },
    {
        "name": "grade_quiz_answers",
        "description": "Grade user answers against a generated quiz set and report accuracy breakdown by topic.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "quiz": {"type": "object", "description": "Output dict from generate_music_quiz."},
                "answers": {"type": "object", "description": "Map of question_id -> selected option string or index."},
            },
            "required": ["quiz", "answers"],
        },
    },
    {
        "name": "build_study_plan",
        "description": "Analyze historical {topic, correct} attempts to recommend adaptive drill weights and study focus.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "attempts": {
                    "type": "array",
                    "items": {"type": "object"},
                    "description": "List of {topic, correct: bool}.",
                },
                "daily_questions": {"type": "integer", "description": "Daily practice budget (default 12)."},
            },
            "required": ["attempts"],
        },
    },
    {
        "name": "lookup_interval_info",
        "description": "Return name, abbreviation, consonance character, and example pitches for a semitone interval.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "semitones": {"type": "integer", "description": "Semitone span (1..12)."},
                "root": {"type": "string", "description": "Optional root note (default C)."},
            },
            "required": ["semitones"],
        },
    },
]


def _make_interval_q(qid: str, difficulty: str, rng: random.Random) -> dict[str, Any]:
    if difficulty == "beginner":
        pool = [2, 4, 5, 7, 12]
    elif difficulty == "intermediate":
        pool = [1, 2, 3, 4, 5, 7, 9, 10, 12]
    else:
        pool = list(INTERVALS.keys())
    semi = rng.choice(pool)
    root_idx = rng.randrange(len(NOTES))
    top_idx = (root_idx + semi) % 12
    correct = INTERVALS[semi]["name"]
    distractors = [INTERVALS[s]["name"] for s in pool if s != semi]
    rng.shuffle(distractors)
    options = [correct] + distractors[:3]
    rng.shuffle(options)
    return {
        "id": qid,
        "topic": "intervals",
        "prompt": f"What interval spans from {NOTES[root_idx]} up to {NOTES[top_idx]} ({semi} semitones)?",
        "options": options,
        "answer": correct,
        "explanation": f"{semi} semitones is a {correct} ({INTERVALS[semi]['abbr']}), described as {INTERVALS[semi]['feel']}.",
    }


def _make_chord_q(qid: str, difficulty: str, rng: random.Random) -> dict[str, Any]:
    if difficulty == "beginner":
        pool = ["major", "minor", "diminished"]
    else:
        pool = list(CHORD_TEMPLATES.keys())
    qual = rng.choice(pool)
    root_idx = rng.randrange(len(NOTES))
    notes = [NOTES[(root_idx + iv) % 12] for iv in CHORD_TEMPLATES[qual]]
    distractors = [k for k in CHORD_TEMPLATES if k != qual]
    rng.shuffle(distractors)
    options = [qual] + distractors[:3]
    rng.shuffle(options)
    return {
        "id": qid,
        "topic": "chords",
        "prompt": f"Identify the chord quality built from notes: {', '.join(notes)}.",
        "options": options,
        "answer": qual,
        "explanation": f"Intervals {list(CHORD_TEMPLATES[qual])} above {NOTES[root_idx]} form a {qual} chord.",
    }


def _make_mode_q(qid: str, difficulty: str, rng: random.Random) -> dict[str, Any]:
    pool = ["ionian (major)", "dorian", "mixolydian", "aeolian (minor)"] if difficulty == "beginner" else list(MODE_INTERVALS.keys())
    mode_name = rng.choice(pool)
    root_idx = rng.randrange(len(NOTES))
    scale_notes = [NOTES[(root_idx + iv) % 12] for iv in MODE_INTERVALS[mode_name]]
    distractors = [m for m in MODE_INTERVALS if m != mode_name]
    rng.shuffle(distractors)
    options = [mode_name] + distractors[:3]
    rng.shuffle(options)
    return {
        "id": qid,
        "topic": "modes",
        "prompt": f"Which mode/scale contains the notes: {', '.join(scale_notes)}?",
        "options": options,
        "answer": mode_name,
        "explanation": f"{mode_name} starting on {NOTES[root_idx]} uses semitone offsets {list(MODE_INTERVALS[mode_name])}.",
    }


def _make_key_sig_q(qid: str, difficulty: str, rng: random.Random) -> dict[str, Any]:
    keys = list(KEY_SIGNATURES.keys())
    if difficulty == "beginner":
        keys = ["C major", "G major", "D major", "F major", "Bb major"]
    target_key = rng.choice(keys)
    correct = KEY_SIGNATURES[target_key]
    distractors = [v for k, v in KEY_SIGNATURES.items() if k != target_key]
    rng.shuffle(distractors)
    options = [correct] + distractors[:3]
    rng.shuffle(options)
    return {
        "id": qid,
        "topic": "key_signatures",
        "prompt": f"How many sharps or flats are in the key signature of {target_key}?",
        "options": options,
        "answer": correct,
        "explanation": f"{target_key} has {correct}.",
    }


def generate_music_quiz(
    count: int = 6,
    topics: list[str] | None = None,
    difficulty: str = "intermediate",
    seed: int = 42,
) -> dict[str, Any]:
    """Generate a deterministic seeded music-theory quiz set."""
    if count < 1 or count > 20:
        raise ValueError("count must be between 1 and 20.")
    diff = difficulty.strip().lower()
    if diff not in ("beginner", "intermediate", "advanced"):
        raise ValueError("difficulty must be beginner, intermediate, or advanced.")
    chosen_topics = [t.strip().lower() for t in (topics if topics else list(ALL_TOPICS))]
    if not chosen_topics or any(t not in ALL_TOPICS for t in chosen_topics):
        raise ValueError(f"topics must be a non-empty subset of {ALL_TOPICS}.")

    rng = random.Random(seed)
    builders = {
        "intervals": _make_interval_q,
        "chords": _make_chord_q,
        "modes": _make_mode_q,
        "key_signatures": _make_key_sig_q,
    }
    questions: list[dict[str, Any]] = []
    for idx in range(count):
        topic = chosen_topics[idx % len(chosen_topics)]
        questions.append(builders[topic](f"Q{idx + 1}", diff, rng))
    return {
        "seed": seed,
        "difficulty": diff,
        "topics": chosen_topics,
        "question_count": len(questions),
        "questions": questions,
    }


def grade_quiz_answers(quiz: dict[str, Any], answers: dict[str, Any]) -> dict[str, Any]:
    """Grade user submissions and summarize accuracy per topic."""
    questions = list(quiz.get("questions", []))
    if not questions:
        raise ValueError("quiz.questions cannot be empty.")
    correct_count = 0
    topic_total: Counter[str] = Counter()
    topic_correct: Counter[str] = Counter()
    details: list[dict[str, Any]] = []

    for q in questions:
        qid = str(q["id"])
        topic = str(q["topic"])
        topic_total[topic] += 1
        submitted = answers.get(qid)
        if isinstance(submitted, int) and 0 <= submitted < len(q["options"]):
            picked = q["options"][submitted]
        else:
            picked = str(submitted).strip() if submitted is not None else None
        is_ok = (picked == q["answer"])
        if is_ok:
            correct_count += 1
            topic_correct[topic] += 1
        details.append(
            {
                "id": qid,
                "topic": topic,
                "submitted": picked,
                "correct_answer": q["answer"],
                "correct": is_ok,
                "explanation": q["explanation"],
            }
        )

    breakdown = {
        t: {
            "correct": topic_correct[t],
            "total": topic_total[t],
            "accuracy": round(topic_correct[t] / topic_total[t], 3),
        }
        for t in sorted(topic_total)
    }
    return {
        "score": correct_count,
        "total": len(questions),
        "accuracy": round(correct_count / len(questions), 3),
        "by_topic": breakdown,
        "details": details,
    }


def build_study_plan(attempts: list[dict[str, Any]], daily_questions: int = 12) -> dict[str, Any]:
    """Allocate adaptive drill volume inversely proportional to historical topic accuracy."""
    if not attempts:
        raise ValueError("attempts list cannot be empty.")
    if daily_questions < 4 or daily_questions > 60:
        raise ValueError("daily_questions must be between 4 and 60.")
    total: Counter[str] = Counter()
    hits: Counter[str] = Counter()
    for att in attempts:
        t = str(att.get("topic", "general")).strip().lower()
        total[t] += 1
        if bool(att.get("correct", False)):
            hits[t] += 1

    topic_stats: list[dict[str, Any]] = []
    weights: dict[str, float] = {}
    for t in sorted(total):
        acc = hits[t] / total[t]
        weight = max(0.2, 1.15 - acc)
        weights[t] = weight
        topic_stats.append({"topic": t, "attempts": total[t], "accuracy": round(acc, 3), "need_weight": round(weight, 3)})

    sum_w = sum(weights.values())
    alloc = {t: max(1, round((w / sum_w) * daily_questions)) for t, w in weights.items()}
    weakest = min(topic_stats, key=lambda r: (r["accuracy"], -r["attempts"]))["topic"]
    return {
        "daily_questions": daily_questions,
        "weakest_topic": weakest,
        "allocation": alloc,
        "topic_stats": sorted(topic_stats, key=lambda r: r["accuracy"]),
    }


def lookup_interval_info(semitones: int, root: str = "C") -> dict[str, Any]:
    """Return theory metadata and example pitches for a semitone interval."""
    s = int(semitones)
    if s not in INTERVALS:
        raise ValueError("semitones must be an integer between 1 and 12.")
    clean_root = root.strip().capitalize()
    if clean_root not in NOTES:
        clean_root = "C"
    r_idx = NOTES.index(clean_root)
    info = INTERVALS[s]
    return {
        "semitones": s,
        "root": clean_root,
        "target_note": NOTES[(r_idx + s) % 12],
        **info,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the corresponding music quiz function."""
    args = arguments or {}
    if name == "generate_music_quiz":
        return generate_music_quiz(
            count=int(args.get("count", 6)),
            topics=args.get("topics"),
            difficulty=str(args.get("difficulty", "intermediate")),
            seed=int(args.get("seed", 42)),
        )
    if name == "grade_quiz_answers":
        return grade_quiz_answers(quiz=dict(args["quiz"]), answers=dict(args["answers"]))
    if name == "build_study_plan":
        return build_study_plan(
            attempts=list(args["attempts"]),
            daily_questions=int(args.get("daily_questions", 12)),
        )
    if name == "lookup_interval_info":
        return lookup_interval_info(semitones=int(args["semitones"]), root=str(args.get("root", "C")))
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Ear-Training Interval & Scale Quiz Engine CLI")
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
