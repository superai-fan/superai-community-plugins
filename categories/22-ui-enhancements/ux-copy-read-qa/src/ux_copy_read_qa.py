"""Pure-stdlib UI microcopy clarity, jargon, casing consistency, and readability linter."""

from __future__ import annotations

import argparse
from collections import Counter
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-ux-copy-read-qa"

_PLAIN_LANGUAGE_MAP: list[tuple[str, str]] = [
    ("utilize", "use"),
    ("terminate", "stop"),
    ("authenticate", "sign in"),
    ("subsequently", "then"),
    ("commence", "start"),
    ("modification", "change"),
    ("functionality", "feature"),
    ("encountered an error", "hit a problem"),
    ("in order to", "to"),
    ("prior to", "before"),
    ("facilitate", "help"),
    ("immediately", "right away"),
    ("insufficient", "not enough"),
    ("initialize", "set up"),
]

_AMBIGUOUS_BUTTONS = {
    "click here", "learn more", "submit", "ok", "yes", "no", "go", "here", "more", "proceed",
    "点击这里", "点击此处", "确定", "确认", "提交", "是", "否",
}

_PASSIVE_RE = r"\b(?:is|are|was|were|be|been|being)\s+[a-z]+(?:ed|en)\b"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_ui_strings",
        "description": "Audit UI strings for passive voice, jargon, vague buttons, and tone issues.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "items": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["items"],
        },
    },
    {
        "name": "check_casing_consistency",
        "description": "Detect mixed capitalization styles across sibling UI labels.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "labels": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["labels"],
        },
    },
    {
        "name": "compute_readability_grade",
        "description": "Compute Flesch Reading Ease, FK Grade Level, and CJK sentence stats.",
        "inputSchema": {
            "type": "object",
            "properties": {"text": {"type": "string"}},
            "required": ["text"],
        },
    },
    {
        "name": "suggest_plain_language",
        "description": "Rewrite stiff corporate/technical jargon into plain-language UI equivalents.",
        "inputSchema": {
            "type": "object",
            "properties": {"text": {"type": "string"}},
            "required": ["text"],
        },
    },
]


def _count_syllables(word: str) -> int:
    w = re.sub(r"[^a-z]", "", word.lower())
    if not w:
        return 0
    if len(w) <= 3:
        return 1
    w = re.sub(r"(?:[^laeiouy]es|ed|[^laeiouy]e)$", "", w)
    w = re.sub(r"^y", "", w)
    groups = re.findall(r"[aeiouy]{1,2}", w)
    return max(1, len(groups))


def compute_readability_grade(text: str) -> dict[str, Any]:
    """Compute Flesch Reading Ease, FK grade, and CJK sentence-length statistics."""
    if not isinstance(text, str) or not text.strip():
        raise ValueError("text must be a non-empty string")
    sentences = [s.strip() for s in re.split(r"[.!?。！？]+", text) if s.strip()]
    num_sentences = max(1, len(sentences))
    en_words = re.findall(r"[A-Za-z]+", text)
    cjk_chars = len(re.findall(r"[\u4e00-\u9fff]", text))

    if en_words:
        num_words = len(en_words)
        syllables = sum(_count_syllables(w) for w in en_words)
        wps = num_words / num_sentences
        spw = syllables / num_words
        flesch = round(206.835 - 1.015 * wps - 84.6 * spw, 1)
        fk_grade = round(0.39 * wps + 11.8 * spw - 15.59, 1)
    else:
        num_words = 0
        syllables = 0
        flesch = None
        fk_grade = None

    avg_cjk_per_sentence = round(cjk_chars / num_sentences, 1) if cjk_chars else 0.0
    easy = (flesch is not None and flesch >= 60.0) or (not en_words and avg_cjk_per_sentence <= 32.0)
    return {
        "sentence_count": len(sentences),
        "english_word_count": num_words,
        "syllable_count": syllables,
        "cjk_char_count": cjk_chars,
        "avg_cjk_chars_per_sentence": avg_cjk_per_sentence,
        "flesch_reading_ease": flesch,
        "fk_grade": fk_grade,
        "clear_for_ui": easy,
    }


def _classify_casing(label: str) -> str:
    words = [w for w in re.findall(r"[A-Za-z]+", label)]
    if not words:
        return "non_latin"
    if all(w.isupper() for w in words):
        return "all_caps"
    if all(w.islower() for w in words):
        return "lower"
    if words[0][0].isupper() and all(w[0].islower() for w in words[1:] if len(w) > 1):
        return "sentence_case"
    if all(w[0].isupper() for w in words if len(w) > 2):
        return "title_case"
    return "mixed"


def check_casing_consistency(labels: list[str]) -> dict[str, Any]:
    """Check whether sibling UI labels use consistent capitalization."""
    if not isinstance(labels, list) or not labels:
        raise ValueError("labels must be a non-empty list")
    classified: list[dict[str, str]] = []
    counts: Counter[str] = Counter()
    for lbl in labels:
        style = _classify_casing(str(lbl))
        classified.append({"label": str(lbl), "style": style})
        if style != "non_latin":
            counts[style] += 1

    dominant = counts.most_common(1)[0][0] if counts else "non_latin"
    outliers = [item for item in classified if item["style"] not in {dominant, "non_latin"}]
    return {
        "dominant_style": dominant,
        "consistent": len(outliers) == 0,
        "style_counts": dict(counts),
        "outliers": outliers,
        "items": classified,
    }


def suggest_plain_language(text: str) -> dict[str, Any]:
    """Replace stiff or technical jargon with plain-language UI equivalents."""
    if not isinstance(text, str):
        raise ValueError("text must be a string")
    out = text
    replacements: list[dict[str, str]] = []

    for jargon, plain in _PLAIN_LANGUAGE_MAP:
        if re.search(rf"\b{re.escape(jargon)}\b", out, flags=re.IGNORECASE):
            def _sub_preserve_case(m: re.Match[str], repl: str = plain) -> str:
                src = m.group(0)
                if src[0].isupper():
                    return repl[0].upper() + repl[1:]
                return repl

            out = re.sub(rf"\b{re.escape(jargon)}\b", _sub_preserve_case, out, flags=re.IGNORECASE)
            replacements.append({"from": jargon, "to": plain})

    return {
        "original": text,
        "suggested": out,
        "replacement_count": len(replacements),
        "replacements": replacements,
    }


def audit_ui_strings(items: list[dict[str, Any]]) -> dict[str, Any]:
    """Audit a batch of UI microcopy strings for clarity, jargon, and tone."""
    if not isinstance(items, list) or not items:
        raise ValueError("items must be a non-empty list")
    issues: list[dict[str, str]] = []
    buttons: list[str] = []

    for idx, item in enumerate(items):
        if not isinstance(item, dict) or "text" not in item:
            raise ValueError(f"Item at index {idx} must be an object with 'text'")
        iid = str(item.get("id") or f"item-{idx + 1}")
        text = str(item["text"]).strip()
        kind = str(item.get("kind") or "body").lower()
        low = text.lower().rstrip(".!？。")

        if kind == "button":
            buttons.append(text)
            if low in _AMBIGUOUS_BUTTONS:
                issues.append({"id": iid, "severity": "error", "rule": "ambiguous-button", "message": f"Button '{text}' is vague; name the specific action."})
        if re.search(_PASSIVE_RE, text.lower()):
            issues.append({"id": iid, "severity": "info", "rule": "passive-voice", "message": "Prefer active voice for clearer UI instructions."})
        plain = suggest_plain_language(text)
        if plain["replacement_count"] > 0:
            pairs = ", ".join(f"{r['from']}->{r['to']}" for r in plain["replacements"])
            issues.append({"id": iid, "severity": "warning", "rule": "jargon-detected", "message": f"Consider plain language: {pairs}."})
        if text.count("!") >= 2 or text.count("！") >= 2:
            issues.append({"id": iid, "severity": "warning", "rule": "exclamation-overuse", "message": "Avoid multiple exclamation marks in UI copy."})

    if len(buttons) >= 2:
        casing = check_casing_consistency(buttons)
        if not casing["consistent"]:
            issues.append({"id": "buttons", "severity": "warning", "rule": "inconsistent-casing", "message": f"Mixed button casing styles detected: {casing['style_counts']}."})

    penalty = sum(20 if i["severity"] == "error" else (10 if i["severity"] == "warning" else 4) for i in issues)
    return {
        "checked_count": len(items),
        "score": max(0, 100 - penalty),
        "healthy": not any(i["severity"] == "error" for i in issues),
        "issue_count": len(issues),
        "issues": issues,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for superai-ux-copy-read-qa."""
    args = arguments or {}
    if name == "audit_ui_strings":
        if "items" not in args:
            raise ValueError("Missing required argument: items")
        return audit_ui_strings(args["items"])
    if name == "check_casing_consistency":
        if "labels" not in args:
            raise ValueError("Missing required argument: labels")
        return check_casing_consistency(args["labels"])
    if name == "compute_readability_grade":
        if "text" not in args:
            raise ValueError("Missing required argument: text")
        return compute_readability_grade(str(args["text"]))
    if name == "suggest_plain_language":
        if "text" not in args:
            raise ValueError("Missing required argument: text")
        return suggest_plain_language(str(args["text"]))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="UI Microcopy Clarity, Jargon & Tone Linter")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specification as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide either --list-tools or --tool <name>")
    args = json.loads(parsed.args)
    if not isinstance(args, dict):
        parser.error("--args must decode to a JSON object")
    result = handle_tool_call(parsed.tool, args)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
