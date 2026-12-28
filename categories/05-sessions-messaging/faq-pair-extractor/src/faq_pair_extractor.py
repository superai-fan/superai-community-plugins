"""Pure-stdlib conversation-to-FAQ Q&A pair miner, cleaner, scorer, and exporter."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-faq-pair-extractor"

_SPEAKER_RE = re.compile(
    r"^\s*(?:\[[^\]]+\]\s*)?(?P<speaker>[A-Za-z\u4e00-\u9fff][A-Za-z0-9_\u4e00-\u9fff.\- ]{0,24})\s*[:：]\s*(?P<text>.+?)\s*$"
)
_QUESTION_RE = re.compile(
    r"[?？]|\b(?:how|what|why|when|where|which|who|can i|can we|could you|is it possible|do you support)\b|请问|怎么|如何|为什么|是否|能不能|支持吗|在哪里",
    re.IGNORECASE,
)
_LEADING_FILLER_RE = re.compile(
    r"^\s*(?:(?:hi|hello|hey|good morning|good afternoon|great question|thanks for (?:reaching out|asking|the question)|sure|of course|certainly|absolutely)(?:\s+[a-z]+){0,2}[,!.]?\s+|(?:你好|您好|哈喽|嗨|好的|没问题|感谢提问|感谢反馈)[，,。！!\s]*)+",
    re.IGNORECASE,
)
_TRAILING_FILLER_RE = re.compile(
    r"\s*(?:hope (?:this|that) helps[!.]?|let me know if (?:you (?:have|need)|there is)[^.!?]*[.!?]?|feel free to (?:ask|reach out)[^.!?]*[.!?]?|have a great day[!.]?|best regards[^.!?]*[.!?]?|(?:希望能帮到你|有其他问题欢迎随时问我|祝好|谢谢|如有疑问请随时联系)[。！!\s]*)+$",
    re.IGNORECASE,
)
_DANGLING_RE = re.compile(r"^\s*(?:it|this|that|they|those|these|he|she)\b|^(?:这个|那个|它|他们)", re.IGNORECASE)
_STOP_EN = {
    "the", "a", "an", "to", "of", "in", "on", "for", "and", "or", "is", "are", "be",
    "do", "does", "did", "can", "i", "we", "you", "my", "our", "how", "what", "why",
}
_CJK_RE = re.compile(r"[\u4e00-\u9fff]+")
_LATIN_RE = re.compile(r"[a-z0-9]+")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "extract_faq_pairs",
        "description": "Extract cleaned, self-containment-scored Q&A pairs from messages or raw transcripts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "messages": {"type": "array", "items": {"type": "object"}},
                "transcript": {"type": "string"},
                "min_quality_score": {"type": "number"},
                "dedupe_threshold": {"type": "number"},
            },
        },
    },
    {
        "name": "strip_conversational_filler",
        "description": "Strip greetings, filler openers, and boilerplate sign-offs from a message.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
            },
            "required": ["text"],
        },
    },
    {
        "name": "score_faq_quality",
        "description": "Score self-containment and answer clarity for a single Q&A pair.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "question": {"type": "string"},
                "answer": {"type": "string"},
            },
            "required": ["question", "answer"],
        },
    },
    {
        "name": "deduplicate_faqs",
        "description": "Deduplicate overlapping FAQ entries while preserving the highest-quality answer.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "faqs": {"type": "array", "items": {"type": "object"}},
                "similarity_threshold": {"type": "number"},
            },
            "required": ["faqs"],
        },
    },
    {
        "name": "export_faq_entries",
        "description": "Export FAQ entries as Markdown knowledge-base documentation or structured JSON.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "faqs": {"type": "array", "items": {"type": "object"}},
                "fmt": {"type": "string", "enum": ["markdown", "json"]},
                "title": {"type": "string"},
            },
            "required": ["faqs"],
        },
    },
]


def _normalize_turns(messages: list[dict[str, Any]] | None, transcript: str | None) -> list[dict[str, Any]]:
    turns: list[dict[str, Any]] = []
    if messages is not None:
        if not isinstance(messages, list) or not messages:
            raise ValueError("messages must be a non-empty list of objects")
        for idx, msg in enumerate(messages):
            if not isinstance(msg, dict):
                raise ValueError("each message must be an object")
            text = str(msg.get("content", "")).strip()
            if not text:
                continue
            role = str(msg.get("role") or msg.get("speaker") or "user").strip().lower()
            turns.append({"index": idx, "role": role, "content": text})
        if not turns:
            raise ValueError("messages contained no text")
        return turns

    if not isinstance(transcript, str) or not transcript.strip():
        raise ValueError("Provide either non-empty messages list or transcript text")

    speakers_seen: list[str] = []
    for idx, raw in enumerate(transcript.splitlines()):
        line = raw.strip()
        if not line:
            continue
        m = _SPEAKER_RE.match(line)
        if m:
            spk = m.group("speaker").strip()
            text = m.group("text").strip()
            if spk not in speakers_seen:
                speakers_seen.append(spk)
            low_spk = spk.lower()
            if any(w in low_spk for w in ("assistant", "agent", "support", "bot", "客服", "助手")):
                role = "assistant"
            elif any(w in low_spk for w in ("user", "customer", "client", "用户", "客户")):
                role = "user"
            else:
                role = "user" if speakers_seen.index(spk) % 2 == 0 else "assistant"
            turns.append({"index": idx, "role": role, "content": text})
    if not turns:
        raise ValueError("transcript contained no speaker-attributed turns")
    return turns


def _tokens(text: str) -> set[str]:
    out: set[str] = set()
    for w in _LATIN_RE.findall(text.lower()):
        if len(w) >= 2 and w not in _STOP_EN:
            out.add(w)
    for run in _CJK_RE.findall(text):
        if len(run) == 1:
            out.add(run)
        else:
            for i in range(len(run) - 1):
                out.add(run[i : i + 2])
    return out


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    union = len(a | b)
    return len(a & b) / union if union else 0.0


def strip_conversational_filler(text: str) -> dict[str, Any]:
    """Remove greeting openers and closing boilerplate from a message string."""
    if not isinstance(text, str):
        raise ValueError("text must be a string")
    cleaned = text.strip()
    prev = None
    while prev != cleaned:
        prev = cleaned
        cleaned = _LEADING_FILLER_RE.sub("", cleaned).strip()
        cleaned = _TRAILING_FILLER_RE.sub("", cleaned).strip()
    cleaned = re.sub(r"[ \t]{2,}", " ", cleaned)
    return {
        "original": text,
        "cleaned": cleaned,
        "chars_removed": max(0, len(text.strip()) - len(cleaned)),
    }


def score_faq_quality(question: str, answer: str) -> dict[str, Any]:
    """Score self-containment, specificity, and clarity of a Q&A pair (0-100)."""
    if not isinstance(question, str) or not isinstance(answer, str):
        raise ValueError("question and answer must be strings")
    q = question.strip()
    a = answer.strip()
    flags: list[str] = []
    score = 50.0

    if _QUESTION_RE.search(q):
        score += 12.0
    else:
        flags.append("weak_question_signal")
    if len(q) >= 12:
        score += 8.0
    else:
        score -= 10.0
        flags.append("question_too_short")
    if _DANGLING_RE.search(q):
        score -= 18.0
        flags.append("dangling_pronoun_in_question")

    if len(a) >= 24:
        score += 14.0
    elif len(a) < 12:
        score -= 22.0
        flags.append("answer_too_brief")
    if re.search(r"\b(?:step|click|open|select|run|set|configure)\b|步骤|点击|打开|设置|选择|运行", a, re.IGNORECASE):
        score += 12.0
    if re.search(r"\b(?:maybe|not sure|don't know|cannot help)\b|不确定|不清楚", a, re.IGNORECASE):
        score -= 20.0
        flags.append("uncertain_answer")
    if _DANGLING_RE.search(a) and len(a) < 40:
        score -= 10.0
        flags.append("context_dependent_answer")

    final = round(max(0.0, min(100.0, score)), 1)
    grade = "A" if final >= 85 else "B" if final >= 70 else "C" if final >= 55 else "D"
    return {
        "quality_score": final,
        "grade": grade,
        "self_contained": final >= 65.0 and "dangling_pronoun_in_question" not in flags,
        "flags": flags,
    }


def deduplicate_faqs(
    faqs: list[dict[str, Any]],
    similarity_threshold: float = 0.68,
) -> dict[str, Any]:
    """Deduplicate overlapping FAQ items, keeping the highest-quality entry."""
    if not isinstance(faqs, list):
        raise ValueError("faqs must be a list of objects")
    if not (0.2 <= similarity_threshold <= 1.0):
        raise ValueError("similarity_threshold must be between 0.2 and 1.0")

    kept: list[dict[str, Any]] = []
    q_tokens: list[set[str]] = []

    for faq in faqs:
        if not isinstance(faq, dict) or not str(faq.get("question", "")).strip():
            continue
        toks = _tokens(str(faq["question"]))
        matched = -1
        for idx, existing_toks in enumerate(q_tokens):
            if _jaccard(toks, existing_toks) >= similarity_threshold:
                matched = idx
                break
        if matched == -1:
            entry = dict(faq)
            entry["merged_count"] = 1
            kept.append(entry)
            q_tokens.append(toks)
        else:
            existing = kept[matched]
            existing["merged_count"] += 1
            if float(faq.get("quality_score", 0.0)) > float(existing.get("quality_score", 0.0)):
                for k in ("question", "answer", "quality_score", "grade", "self_contained", "flags"):
                    if k in faq:
                        existing[k] = faq[k]

    return {
        "input_count": len(faqs),
        "unique_count": len(kept),
        "duplicates_removed": len(faqs) - len(kept),
        "faqs": kept,
    }


def extract_faq_pairs(
    messages: list[dict[str, Any]] | None = None,
    transcript: str | None = None,
    min_quality_score: float = 55.0,
    dedupe_threshold: float = 0.68,
) -> dict[str, Any]:
    """Mine cleaned, scored, and deduplicated Q&A pairs from a conversation."""
    turns = _normalize_turns(messages, transcript)
    raw_pairs: list[dict[str, Any]] = []

    for idx, turn in enumerate(turns):
        if turn["role"] != "user":
            continue
        if not _QUESTION_RE.search(turn["content"]):
            continue
        # Pair with the next non-user reply before another user turn
        reply_parts: list[str] = []
        for probe in range(idx + 1, len(turns)):
            if turns[probe]["role"] == "user":
                break
            reply_parts.append(turns[probe]["content"])
        if not reply_parts:
            continue

        q_clean = strip_conversational_filler(turn["content"])["cleaned"]
        a_clean = strip_conversational_filler(" ".join(reply_parts))["cleaned"]
        if not q_clean or not a_clean:
            continue
        scored = score_faq_quality(q_clean, a_clean)
        if scored["quality_score"] < min_quality_score:
            continue
        raw_pairs.append({
            "question": q_clean,
            "answer": a_clean,
            "source_turn_index": turn["index"],
            **scored,
        })

    deduped = deduplicate_faqs(raw_pairs, similarity_threshold=dedupe_threshold)
    faqs = sorted(deduped["faqs"], key=lambda x: -float(x.get("quality_score", 0.0)))
    for num, item in enumerate(faqs, start=1):
        item["id"] = f"FAQ-{num:03d}"

    return {
        "turn_count": len(turns),
        "raw_pair_count": len(raw_pairs),
        "duplicates_removed": deduped["duplicates_removed"],
        "faq_count": len(faqs),
        "faqs": faqs,
    }


def export_faq_entries(
    faqs: list[dict[str, Any]],
    fmt: str = "markdown",
    title: str = "Frequently Asked Questions",
) -> dict[str, Any]:
    """Export FAQ entries as Markdown knowledge-base doc or JSON."""
    if not isinstance(faqs, list):
        raise ValueError("faqs must be a list of objects")
    if fmt not in ("markdown", "json"):
        raise ValueError("fmt must be 'markdown' or 'json'")
    if fmt == "json":
        obj = {"title": title, "faq_count": len(faqs), "faqs": faqs}
        return {"format": "json", "rendered": json.dumps(obj, ensure_ascii=False, indent=2)}

    lines = [f"# {title}", f"_Entries: {len(faqs)}_"]
    for item in faqs:
        if not isinstance(item, dict):
            continue
        fid = item.get("id", "FAQ")
        score = item.get("quality_score", "")
        badge = f" (quality: {score})" if score != "" else ""
        lines.extend([
            "",
            f"### {fid}: {item.get('question', '')}{badge}",
            str(item.get("answer", "")),
        ])
    return {"format": "markdown", "rendered": "\n".join(lines)}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    payload = {} if args is None else args
    if not isinstance(payload, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": "args must be an object"}
    try:
        if name == "extract_faq_pairs":
            result = extract_faq_pairs(
                messages=payload.get("messages"),
                transcript=payload.get("transcript"),
                min_quality_score=float(payload.get("min_quality_score", 55.0)),
                dedupe_threshold=float(payload.get("dedupe_threshold", 0.68)),
            )
        elif name == "strip_conversational_filler":
            result = strip_conversational_filler(payload["text"])
        elif name == "score_faq_quality":
            result = score_faq_quality(payload["question"], payload["answer"])
        elif name == "deduplicate_faqs":
            result = deduplicate_faqs(payload["faqs"], float(payload.get("similarity_threshold", 0.68)))
        elif name == "export_faq_entries":
            result = export_faq_entries(
                payload["faqs"],
                str(payload.get("fmt", "markdown")),
                str(payload.get("title", "Frequently Asked Questions")),
            )
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Conversation-to-FAQ Q&A pair miner")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON argument object")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        args_obj = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(parsed.tool, args_obj)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
