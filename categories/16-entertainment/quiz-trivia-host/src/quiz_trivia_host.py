"""Pure-Python interactive bilingual trivia & knowledge quiz host."""

from __future__ import annotations

import argparse
import json
import random
from typing import Any

PLUGIN_ID = "superai-quiz-trivia-host"

BUILTIN_QUESTIONS: list[dict[str, Any]] = [
    {
        "id": "sci-01",
        "category": "science",
        "difficulty": "easy",
        "question_en": "Which planet is known as the Red Planet?",
        "question_zh": "哪颗行星被称为“红色星球”？",
        "options": ["Venus / 金星", "Mars / 火星", "Jupiter / 木星", "Mercury / 水星"],
        "answer_index": 1,
        "hints": ["It is the fourth planet from the Sun.", "Its surface is rich in iron oxide (rust)."],
        "explanation": "Mars appears reddish because of iron oxide dust covering its surface.",
    },
    {
        "id": "tech-01",
        "category": "tech",
        "difficulty": "easy",
        "question_en": "What does HTTP status code 404 indicate?",
        "question_zh": "HTTP 状态码 404 表示什么？",
        "options": ["OK / 成功", "Not Found / 未找到", "Forbidden / 禁止访问", "Server Error / 服务器错误"],
        "answer_index": 1,
        "hints": ["It belongs to the 4xx client-error family.", "Commonly seen when a web page URL is missing."],
        "explanation": "HTTP 404 Not Found means the server could not locate the requested resource.",
    },
    {
        "id": "geo-01",
        "category": "geography",
        "difficulty": "medium",
        "question_en": "Which strait separates Asia from North America?",
        "question_zh": "哪条海峡分隔了亚洲与北美洲？",
        "options": ["Gibraltar / 直布罗陀海峡", "Malacca / 马六甲海峡", "Bering / 白令海峡", "Bosporus / 博斯普鲁斯海峡"],
        "answer_index": 2,
        "hints": ["It lies near Alaska and Siberia.", "Named after an explorer who sailed for Russia."],
        "explanation": "The Bering Strait connects the Pacific and Arctic oceans between Siberia and Alaska.",
    },
    {
        "id": "hist-01",
        "category": "history",
        "difficulty": "medium",
        "question_en": "Who is widely credited with inventing movable type printing in 11th-century China?",
        "question_zh": "11 世纪中国活字印刷术的发明者通常被认为是谁？",
        "options": ["Cai Lun / 蔡伦", "Bi Sheng / 毕昇", "Zhang Heng / 张衡", "Shen Kuo / 沈括"],
        "answer_index": 1,
        "hints": ["He worked during the Northern Song dynasty.", "His movable characters were crafted from baked clay."],
        "explanation": "Bi Sheng created ceramic movable type around 1040 CE during the Northern Song dynasty.",
    },
    {
        "id": "sci-02",
        "category": "science",
        "difficulty": "hard",
        "question_en": "What is the SI derived unit of electrical capacitance?",
        "question_zh": "国际单位制中电容的导出单位是什么？",
        "options": ["Henry / 亨利", "Tesla / 特斯拉", "Farad / 法拉", "Weber / 韦伯"],
        "answer_index": 2,
        "hints": ["Named after Michael Faraday.", "Symbolized by the uppercase letter F."],
        "explanation": "One farad equals one coulomb of charge per volt.",
    },
    {
        "id": "tech-02",
        "category": "tech",
        "difficulty": "hard",
        "question_en": "Which algorithm guarantees O(n log n) worst-case time complexity with O(1) extra space for sorting?",
        "question_zh": "哪种排序算法能同时保证最坏 O(n log n) 时间复杂度与 O(1) 额外空间？",
        "options": ["Quicksort / 快速排序", "Mergesort / 归并排序", "Heapsort / 堆排序", "Counting Sort / 计数排序"],
        "answer_index": 2,
        "hints": ["It builds a binary tree inside the input array.", "It repeatedly extracts the maximum element."],
        "explanation": "In-place heapsort maintains O(n log n) worst-case time and O(1) auxiliary space.",
    },
]

BASE_POINTS = {"easy": 100, "medium": 150, "hard": 200}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "create_quiz_session",
        "description": "Filter and shuffle trivia questions into a new quiz session state.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "category": {"type": "string", "description": "Optional category filter."},
                "difficulty": {"type": "string", "enum": ["easy", "medium", "hard"]},
                "limit": {"type": "integer", "minimum": 1, "maximum": 20, "default": 5},
                "seed": {"type": "integer", "default": 42},
                "questions": {"type": "array", "description": "Optional custom question list."},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "get_hint",
        "description": "Reveal the next progressive hint for a question in the session.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "session": {"type": "object"},
                "question_id": {"type": "string"},
            },
            "required": ["session", "question_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "submit_answer",
        "description": "Submit an answer option index or text for a question and update score/streak.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "session": {"type": "object"},
                "question_id": {"type": "string"},
                "answer": {"description": "Zero-based option index (int) or option text (str)."},
            },
            "required": ["session", "question_id", "answer"],
            "additionalProperties": False,
        },
    },
    {
        "name": "summarize_quiz",
        "description": "Produce a summary report with accuracy, streak, rank, and missed question review.",
        "inputSchema": {
            "type": "object",
            "properties": {"session": {"type": "object"}},
            "required": ["session"],
            "additionalProperties": False,
        },
    },
]


def _public_question(q: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": q["id"],
        "category": q.get("category", "general"),
        "difficulty": q.get("difficulty", "medium"),
        "question_en": q.get("question_en", q.get("question", "")),
        "question_zh": q.get("question_zh", ""),
        "options": list(q["options"]),
        "hint_count": len(q.get("hints", [])),
    }


def _find_question(session: dict[str, Any], question_id: str) -> dict[str, Any]:
    for q in session.get("bank", []):
        if q.get("id") == question_id:
            return q
    raise ValueError(f"Question {question_id!r} not found in session")


def create_quiz_session(
    category: str | None = None,
    difficulty: str | None = None,
    limit: int = 5,
    seed: int = 42,
    questions: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    if difficulty is not None and difficulty not in {"easy", "medium", "hard"}:
        raise ValueError(f"Unsupported difficulty: {difficulty!r}")
    lim = int(limit)
    if not (1 <= lim <= 20):
        raise ValueError("limit must be between 1 and 20")

    source = BUILTIN_QUESTIONS if questions is None else questions
    if not isinstance(source, list) or not source:
        raise ValueError("questions must be a non-empty list")

    filtered: list[dict[str, Any]] = []
    for item in source:
        if not isinstance(item, dict) or "id" not in item or "options" not in item or "answer_index" not in item:
            raise ValueError("Each question must include 'id', 'options', and 'answer_index'")
        if category and str(item.get("category", "")).lower() != category.lower():
            continue
        if difficulty and str(item.get("difficulty", "")).lower() != difficulty.lower():
            continue
        filtered.append(item)

    if not filtered:
        raise ValueError("No questions matched the given filters")

    rng = random.Random(int(seed))
    pool = list(filtered)
    rng.shuffle(pool)
    selected = pool[:lim]

    session: dict[str, Any] = {
        "seed": int(seed),
        "bank": selected,
        "hints_used": {},
        "answers": [],
        "score": 0,
        "streak": 0,
        "best_streak": 0,
    }
    return {
        "total_questions": len(selected),
        "questions": [_public_question(q) for q in selected],
        "session": session,
    }


def get_hint(session: dict[str, Any], question_id: str) -> dict[str, Any]:
    q = _find_question(session, question_id)
    hints = list(q.get("hints", []))
    used = dict(session.get("hints_used", {}))
    level = int(used.get(question_id, 0))
    if not hints:
        return {"question_id": question_id, "hint": None, "level": 0, "remaining": 0, "session": session}
    if level >= len(hints):
        return {
            "question_id": question_id,
            "hint": hints[-1],
            "level": len(hints),
            "remaining": 0,
            "already_exhausted": True,
            "session": session,
        }
    hint_text = str(hints[level])
    used[question_id] = level + 1
    new_session = dict(session)
    new_session["hints_used"] = used
    return {
        "question_id": question_id,
        "hint": hint_text,
        "level": level + 1,
        "remaining": len(hints) - (level + 1),
        "penalty_per_hint": 25,
        "session": new_session,
    }


def submit_answer(session: dict[str, Any], question_id: str, answer: Any) -> dict[str, Any]:
    q = _find_question(session, question_id)
    already = {a["question_id"] for a in session.get("answers", [])}
    if question_id in already:
        raise ValueError(f"Question {question_id!r} was already answered")

    options = list(q["options"])
    correct_idx = int(q["answer_index"])
    chosen_idx = -1
    if isinstance(answer, int) and not isinstance(answer, bool):
        chosen_idx = answer
    elif isinstance(answer, str):
        needle = answer.strip().lower()
        for idx, opt in enumerate(options):
            if str(opt).strip().lower() == needle or needle in str(opt).strip().lower():
                chosen_idx = idx
                break
    else:
        raise ValueError("answer must be an integer index or string")

    if not (0 <= chosen_idx < len(options)):
        raise ValueError(f"Invalid answer {answer!r} for question {question_id!r}")

    is_correct = chosen_idx == correct_idx
    hints_count = int(session.get("hints_used", {}).get(question_id, 0))
    diff = str(q.get("difficulty", "medium"))
    base = BASE_POINTS.get(diff, 150)

    streak = int(session.get("streak", 0))
    best_streak = int(session.get("best_streak", 0))
    earned = 0
    if is_correct:
        streak += 1
        best_streak = max(best_streak, streak)
        streak_bonus = min((streak - 1) * 25, 100)
        hint_penalty = hints_count * 25
        earned = max(20, base + streak_bonus - hint_penalty)
    else:
        streak = 0

    record = {
        "question_id": question_id,
        "category": q.get("category", "general"),
        "difficulty": diff,
        "correct": is_correct,
        "chosen_index": chosen_idx,
        "correct_index": correct_idx,
        "hints_used": hints_count,
        "points_earned": earned,
    }
    new_session = dict(session)
    new_session["answers"] = list(session.get("answers", [])) + [record]
    new_session["score"] = int(session.get("score", 0)) + earned
    new_session["streak"] = streak
    new_session["best_streak"] = best_streak

    return {
        "question_id": question_id,
        "correct": is_correct,
        "correct_option": options[correct_idx],
        "points_earned": earned,
        "total_score": new_session["score"],
        "streak": streak,
        "explanation": q.get("explanation", ""),
        "session": new_session,
    }


def summarize_quiz(session: dict[str, Any]) -> dict[str, Any]:
    bank = list(session.get("bank", []))
    answers = list(session.get("answers", []))
    total = len(bank)
    answered = len(answers)
    correct_cnt = sum(1 for a in answers if a["correct"])
    accuracy = round((correct_cnt / total) * 100.0, 1) if total else 0.0

    if accuracy >= 90.0:
        rank = "Grandmaster"
    elif accuracy >= 75.0:
        rank = "Scholar"
    elif accuracy >= 50.0:
        rank = "Explorer"
    else:
        rank = "Apprentice"

    by_category: dict[str, dict[str, int]] = {}
    missed: list[dict[str, Any]] = []
    q_map = {q["id"]: q for q in bank}
    for rec in answers:
        cat = rec["category"]
        slot = by_category.setdefault(cat, {"correct": 0, "total": 0})
        slot["total"] += 1
        if rec["correct"]:
            slot["correct"] += 1
        else:
            q = q_map.get(rec["question_id"], {})
            missed.append({
                "question_id": rec["question_id"],
                "question_en": q.get("question_en", ""),
                "correct_option": q.get("options", [])[rec["correct_index"]] if q.get("options") else "",
                "explanation": q.get("explanation", ""),
            })

    return {
        "total_questions": total,
        "answered": answered,
        "correct": correct_cnt,
        "accuracy_pct": accuracy,
        "score": int(session.get("score", 0)),
        "best_streak": int(session.get("best_streak", 0)),
        "rank": rank,
        "by_category": by_category,
        "missed_review": missed,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "create_quiz_session":
            return {"ok": True, "result": create_quiz_session(**args)}
        if tool_name == "get_hint":
            return {"ok": True, "result": get_hint(**args)}
        if tool_name == "submit_answer":
            return {"ok": True, "result": submit_answer(**args)}
        if tool_name == "summarize_quiz":
            return {"ok": True, "result": summarize_quiz(**args)}
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Quiz & Trivia Host CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
    args = parser.parse_args(argv)

    if args.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not args.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        parsed_args = json.loads(args.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid --args JSON: {exc}"}))
        return 2
    res = handle_tool(args.tool, parsed_args)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
