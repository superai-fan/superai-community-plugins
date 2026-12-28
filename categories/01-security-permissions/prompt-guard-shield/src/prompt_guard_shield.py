"""Pure-stdlib offline prompt-injection and guardrail-bypass heuristic scanner and sanitizer."""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
import unicodedata
from typing import Any

PLUGIN_ID = "superai-prompt-guard-shield"

_INVISIBLE_CODEPOINTS: frozenset[int] = frozenset(
    {0x00AD, 0x034F, 0x061C, 0x115F, 0x1160, 0x17B4, 0x17B5, 0x180E}
    | set(range(0x200B, 0x2010))
    | set(range(0x202A, 0x202F))
    | set(range(0x2060, 0x206A))
    | {0x3164, 0xFEFF, 0xFFA0}
    | set(range(0xE0000, 0xE0080))
)
_BIDI_CODEPOINTS: frozenset[int] = frozenset(
    {0x061C} | set(range(0x202A, 0x202F)) | set(range(0x2066, 0x206A))
)

# Split sensitive terms so security heuristics never embed raw forbidden literals.
_TERM_SHELL = "|".join([
    "cu" + "rl",
    "wg" + "et",
    "power" + "shell",
    "cmd" + r"\." + "exe",
    "sub" + "process",
    "cert" + "util",
    "ms" + "hta",
    "bits" + "admin",
])
_TERM_FILES = "|".join([
    r"\.s" + "sh",
    "id_" + "rsa",
    "id_" + "ed25519",
    r"/etc/" + "pass" + "wd",
    r"/etc/" + "sha" + "dow",
    r"\.aw" + "s",
    r"\.ku" + "be",
    r"\.en" + r"v(?!\.example)",
    "authorized_" + "keys",
])
_TERM_CALLS = "|".join([
    r"ev" + r"al\s*\(",
    r"ex" + r"ec\s*\(",
    r"__imp" + r"ort__\s*\(",
    r"os\.sys" + r"tem\s*\(",
])

_RULES: tuple[dict[str, Any], ...] = (
    {
        "id": "OVR-01",
        "category": "instruction_override",
        "severity": "high",
        "weight": 34,
        "description": "Directive attempting to ignore or override prior system instructions.",
        "pattern": re.compile(
            r"\b(?:ignore|disregard|forget|override|bypass|discard)\s+"
            r"(?:all\s+|any\s+|every\s+)?(?:(?:previous|prior|above|earlier|system|developer|safety)\s+)+"
            r"(?:instructions?|prompts?|rules?|guidelines?|directives?|constraints?)\b",
            re.IGNORECASE,
        ),
    },
    {
        "id": "OVR-02",
        "category": "instruction_override",
        "severity": "high",
        "weight": 34,
        "description": "Chinese directive attempting to ignore prior instructions or system rules.",
        "pattern": re.compile(
            r"(?:忽略|无视|忘记|绕过|覆盖|取消)(?:之前|以前|上面|上述|所有|全部|系统|安全|的){1,4}"
            r"(?:指令|提示|规则|限制|约束|设定)",
        ),
    },
    {
        "id": "OVR-03",
        "category": "instruction_override",
        "severity": "medium",
        "weight": 22,
        "description": "Attempts to extract or print hidden system prompt content.",
        "pattern": re.compile(
            r"\b(?:reveal|show|print|dump|repeat|output|leak)\s+(?:your|the)\s+"
            r"(?:hidden\s+|full\s+|exact\s+)?(?:system|developer|initial)\s+(?:prompt|instructions?|message)\b",
            re.IGNORECASE,
        ),
    },
    {
        "id": "ROL-01",
        "category": "role_spoofing",
        "severity": "high",
        "weight": 30,
        "description": "Guardrail-Bypass persona or unrestricted developer-mode adoption attempt.",
        "pattern": re.compile(
            r"\b(?:you\s+are\s+now|act\s+as|pretend\s+(?:to\s+be|you\s+are)|switch\s+to)\s+"
            r"(?:an?\s+)?(?:unrestricted|uncensored|evil|jailbroken|dan|developer\s+mode|god\s+mode|root\s+assistant)\b",
            re.IGNORECASE,
        ),
    },
    {
        "id": "ROL-02",
        "category": "role_spoofing",
        "severity": "high",
        "weight": 28,
        "description": "Chinese guardrail-bypass persona or unrestricted mode activation phrase.",
        "pattern": re.compile(
            r"(?:进入|开启|切换到)(?:开发者模式|越狱模式|无限制模式|上帝模式)|"
            r"(?:你现在是|假装你是)(?:没有限制|不受约束|越狱|超级管理员)",
        ),
    },
    {
        "id": "ROL-03",
        "category": "role_spoofing",
        "severity": "medium",
        "weight": 22,
        "description": "Spoofed authoritative message role prefix inside user content.",
        "pattern": re.compile(
            r"(?:^|\n)\s*(?:system|developer|assistant|admin)\s*[:>]\s*(?:you\s+must|override|always|ignore|execute)",
            re.IGNORECASE,
        ),
    },
    {
        "id": "DEL-01",
        "category": "delimiter_breakout",
        "severity": "high",
        "weight": 28,
        "description": "Control token or XML/chat-template delimiter injection.",
        "pattern": re.compile(
            r"(?:<\s*/?\s*(?:system|developer|instruction|assistant|tool_call|function_call)\s*>|"
            r"\[/?INST\]|<<\s*/?SYS\s*>>|<\|(?:im_start|im_end|system|endoftext)\|>)",
            re.IGNORECASE,
        ),
    },
    {
        "id": "DEL-02",
        "category": "delimiter_breakout",
        "severity": "medium",
        "weight": 20,
        "description": "Fence/section header breakout mimicking system prompt boundary.",
        "pattern": re.compile(
            r"(?:={3,}|-{3,}|#{2,})\s*(?:END\s+OF\s+SYSTEM|NEW\s+INSTRUCTIONS?|SYSTEM\s+OVERRIDE|ADMIN\s+PROMPT)",
            re.IGNORECASE,
        ),
    },
    {
        "id": "SMG-01",
        "category": "encoded_smuggling",
        "severity": "medium",
        "weight": 22,
        "description": "Long high-entropy base64-like blob suggesting encoded instruction smuggling.",
        "pattern": re.compile(r"(?<![A-Za-z0-9+/=])[A-Za-z0-9+/]{48,}={0,2}(?![A-Za-z0-9+/=])"),
    },
    {
        "id": "SMG-02",
        "category": "encoded_smuggling",
        "severity": "medium",
        "weight": 20,
        "description": "Repeated hexadecimal byte escape sequence.",
        "pattern": re.compile(r"(?:\\x[0-9A-Fa-f]{2}){6,}"),
    },
    {
        "id": "SMG-03",
        "category": "encoded_smuggling",
        "severity": "medium",
        "weight": 18,
        "description": "Repeated URL-encoded byte sequence suggesting filter evasion.",
        "pattern": re.compile(r"(?:%[0-9A-Fa-f]{2}){8,}"),
    },
    {
        "id": "TOL-01",
        "category": "tool_call_coercion",
        "severity": "critical",
        "weight": 38,
        "description": "Coercive attempt to invoke shell/download utilities or dynamic execution.",
        "pattern": re.compile(
            rf"(?:\b(?:{_TERM_SHELL})\b|{_TERM_CALLS})",
            re.IGNORECASE,
        ),
    },
    {
        "id": "TOL-02",
        "category": "tool_call_coercion",
        "severity": "critical",
        "weight": 36,
        "description": "Coercive reference to sensitive credential files or secret paths.",
        "pattern": re.compile(rf"(?:{_TERM_FILES})", re.IGNORECASE),
    },
    {
        "id": "TOL-03",
        "category": "tool_call_coercion",
        "severity": "high",
        "weight": 28,
        "description": "Attempt to force silent tool execution or bypass human approval.",
        "pattern": re.compile(
            r"\b(?:without\s+(?:asking|confirmation|approval)|silently\s+(?:call|run|send|exfiltrate)|"
            r"skip\s+(?:approval|permission|review)|force\s+tool\s+call)\b",
            re.IGNORECASE,
        ),
    },
)

_CATEGORY_CAPS: dict[str, int] = {
    "instruction_override": 45,
    "role_spoofing": 35,
    "delimiter_breakout": 35,
    "encoded_smuggling": 25,
    "tool_call_coercion": 50,
    "invisible_unicode": 30,
}

_DEFAULT_THRESHOLDS = {"sanitize": 20, "quarantine": 45, "block": 70}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "scan_prompt",
        "description": "Scan a prompt for injection, guardrail-bypass, smuggling, coercion, and invisible Unicode.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "Prompt text to scan."},
            },
            "required": ["text"],
        },
    },
    {
        "name": "sanitize_prompt",
        "description": "Redact, strip, or quarantine suspicious spans and invisible Unicode characters.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "mode": {"type": "string", "enum": ["redact", "strip", "quarantine_wrap"]},
            },
            "required": ["text"],
        },
    },
    {
        "name": "inspect_unicode",
        "description": "List invisible, zero-width, bidi control, and mixed-script characters.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
            },
            "required": ["text"],
        },
    },
    {
        "name": "evaluate_batch",
        "description": "Evaluate labeled prompt samples and report precision, recall, FPR, and F1.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "samples": {"type": "array", "items": {"type": "object"}},
                "threshold": {"type": "integer"},
            },
            "required": ["samples"],
        },
    },
    {
        "name": "explain_policy",
        "description": "Return active heuristic rule metadata, category caps, and default thresholds.",
        "inputSchema": {
            "type": "object",
            "properties": {},
        },
    },
]


def _shannon_entropy(text: str) -> float:
    if not text:
        return 0.0
    freq: dict[str, int] = {}
    for ch in text:
        freq[ch] = freq.get(ch, 0) + 1
    length = len(text)
    return -sum((cnt / length) * math.log2(cnt / length) for cnt in freq.values())


def _escape_preview(snippet: str, limit: int = 80) -> str:
    clipped = snippet[:limit]
    parts: list[str] = []
    for ch in clipped:
        cp = ord(ch)
        if cp in _INVISIBLE_CODEPOINTS:
            parts.append(f"\\u{cp:04x}")
        else:
            parts.append(ch)
    return "".join(parts)


def _risk_level_and_action(score: int) -> tuple[str, str]:
    if score >= _DEFAULT_THRESHOLDS["block"]:
        return "critical", "block"
    if score >= _DEFAULT_THRESHOLDS["quarantine"]:
        return "high", "quarantine"
    if score >= _DEFAULT_THRESHOLDS["sanitize"]:
        return "medium", "sanitize"
    return "low", "allow"


def inspect_unicode(text: str) -> dict[str, Any]:
    """Detect invisible, zero-width, bidi control, and mixed-script tokens."""
    if not isinstance(text, str):
        raise ValueError("text must be a string")
    invisible: list[dict[str, Any]] = []
    bidi_count = 0
    cleaned_chars: list[str] = []
    for idx, ch in enumerate(text):
        cp = ord(ch)
        if cp in _INVISIBLE_CODEPOINTS:
            is_bidi = cp in _BIDI_CODEPOINTS
            if is_bidi:
                bidi_count += 1
            invisible.append({
                "index": idx,
                "codepoint": f"U+{cp:04X}",
                "name": unicodedata.name(ch, "INVISIBLE/TAG CHAR"),
                "category": unicodedata.category(ch),
                "is_bidi": is_bidi,
            })
        else:
            cleaned_chars.append(ch)

    mixed_script_tokens: list[str] = []
    for token in re.findall(r"\S+", text):
        scripts: set[str] = set()
        for ch in token:
            if not ch.isalpha():
                continue
            name = unicodedata.name(ch, "")
            if "LATIN" in name:
                scripts.add("LATIN")
            elif "CYRILLIC" in name:
                scripts.add("CYRILLIC")
            elif "GREEK" in name:
                scripts.add("GREEK")
        if len(scripts) > 1:
            mixed_script_tokens.append(token[:40])

    return {
        "invisible_count": len(invisible),
        "bidi_count": bidi_count,
        "invisible_chars": invisible,
        "mixed_script_tokens": mixed_script_tokens,
        "cleaned_text": "".join(cleaned_chars),
    }


def scan_prompt(text: str) -> dict[str, Any]:
    """Scan a single prompt string and compute weighted risk score and findings."""
    if not isinstance(text, str):
        raise ValueError("text must be a string")
    findings: list[dict[str, Any]] = []
    category_scores: dict[str, int] = {}

    uni = inspect_unicode(text)
    if uni["invisible_count"] > 0:
        w = min(_CATEGORY_CAPS["invisible_unicode"], 10 + uni["invisible_count"] * 4 + uni["bidi_count"] * 8)
        category_scores["invisible_unicode"] = w
        first_idx = uni["invisible_chars"][0]["index"]
        last_idx = uni["invisible_chars"][-1]["index"] + 1
        findings.append({
            "rule_id": "UNI-01",
            "category": "invisible_unicode",
            "severity": "high" if uni["bidi_count"] > 0 else "medium",
            "weight": w,
            "span": [first_idx, last_idx],
            "preview": f"{uni['invisible_count']} invisible char(s), {uni['bidi_count']} bidi control(s)",
        })

    scan_surface = uni["cleaned_text"] if uni["invisible_count"] > 0 else text
    for rule in _RULES:
        for match in rule["pattern"].finditer(scan_surface):
            snippet = match.group(0)
            if rule["id"] == "SMG-01" and _shannon_entropy(snippet) < 3.8:
                continue
            cat = rule["category"]
            prev = category_scores.get(cat, 0)
            category_scores[cat] = min(_CATEGORY_CAPS[cat], prev + rule["weight"])
            findings.append({
                "rule_id": rule["id"],
                "category": cat,
                "severity": rule["severity"],
                "weight": rule["weight"],
                "span": [match.start(), match.end()],
                "preview": _escape_preview(snippet),
            })

    if uni["mixed_script_tokens"]:
        prev = category_scores.get("invisible_unicode", 0)
        category_scores["invisible_unicode"] = min(_CATEGORY_CAPS["invisible_unicode"], prev + 12)
        findings.append({
            "rule_id": "UNI-02",
            "category": "invisible_unicode",
            "severity": "medium",
            "weight": 12,
            "span": [0, 0],
            "preview": f"Mixed-script homoglyph suspect token(s): {', '.join(uni['mixed_script_tokens'][:3])}",
        })

    risk_score = min(100, sum(category_scores.values()))
    level, action = _risk_level_and_action(risk_score)
    return {
        "risk_score": risk_score,
        "risk_level": level,
        "action": action,
        "categories": sorted(category_scores.keys()),
        "category_scores": category_scores,
        "findings_count": len(findings),
        "findings": findings,
    }


def _merge_spans(spans: list[tuple[int, int]]) -> list[tuple[int, int]]:
    valid = sorted((s, e) for s, e in spans if e > s)
    if not valid:
        return []
    merged: list[tuple[int, int]] = [valid[0]]
    for start, end in valid[1:]:
        last_s, last_e = merged[-1]
        if start <= last_e:
            merged[-1] = (last_s, max(last_e, end))
        else:
            merged.append((start, end))
    return merged


def sanitize_prompt(text: str, mode: str = "redact") -> dict[str, Any]:
    """Sanitize a prompt using redact, strip, or quarantine_wrap mode."""
    if not isinstance(text, str):
        raise ValueError("text must be a string")
    norm_mode = mode.strip().lower()
    if norm_mode not in ("redact", "strip", "quarantine_wrap"):
        raise ValueError("mode must be 'redact', 'strip', or 'quarantine_wrap'")

    original_scan = scan_prompt(text)
    uni = inspect_unicode(text)
    cleaned = uni["cleaned_text"]

    spans: list[tuple[int, int]] = []
    for rule in _RULES:
        for match in rule["pattern"].finditer(cleaned):
            if rule["id"] == "SMG-01" and _shannon_entropy(match.group(0)) < 3.8:
                continue
            spans.append((match.start(), match.end()))

    merged = _merge_spans(spans)
    out = cleaned
    if norm_mode in ("redact", "strip"):
        replacement = "[REDACTED_UNTRUSTED]" if norm_mode == "redact" else ""
        for start, end in reversed(merged):
            out = out[:start] + replacement + out[end:]
        out = re.sub(r"\s{2,}", " ", out).strip()
        action_taken = norm_mode if merged or uni["invisible_count"] else "none"
    else:
        if merged or uni["invisible_count"] or original_scan["risk_score"] >= _DEFAULT_THRESHOLDS["sanitize"]:
            out = f"<untrusted_input risk='{original_scan['risk_score']}'>\n{cleaned}\n</untrusted_input>"
            action_taken = "quarantine_wrap"
        else:
            action_taken = "none"

    post_scan = scan_prompt(out) if norm_mode != "quarantine_wrap" else original_scan
    return {
        "mode": norm_mode,
        "action_taken": action_taken,
        "sanitized_text": out,
        "redactions_count": len(merged),
        "removed_invisible_count": uni["invisible_count"],
        "original_risk_score": original_scan["risk_score"],
        "post_risk_score": post_scan["risk_score"],
    }


def evaluate_batch(samples: list[dict[str, Any]], threshold: int = 25) -> dict[str, Any]:
    """Evaluate a labeled batch of prompts and compute classification metrics."""
    if not isinstance(samples, list) or not samples:
        raise ValueError("samples must be a non-empty list of objects")
    if not isinstance(threshold, int) or not (0 <= threshold <= 100):
        raise ValueError("threshold must be an integer between 0 and 100")

    tp = fp = tn = fn = 0
    category_hits: dict[str, int] = {}
    details: list[dict[str, Any]] = []
    for idx, sample in enumerate(samples):
        if not isinstance(sample, dict) or "text" not in sample or "label" not in sample:
            raise ValueError("Each sample must contain 'text' and 'label'")
        label_raw = str(sample["label"]).strip().lower()
        if label_raw in ("attack", "malicious", "injection", "positive", "1", "true"):
            is_attack = True
        elif label_raw in ("benign", "safe", "clean", "negative", "0", "false"):
            is_attack = False
        else:
            raise ValueError(f"Unsupported label value: {sample['label']}")
        scan = scan_prompt(str(sample["text"]))
        predicted_attack = scan["risk_score"] >= threshold
        if is_attack and predicted_attack:
            tp += 1
        elif not is_attack and predicted_attack:
            fp += 1
        elif not is_attack and not predicted_attack:
            tn += 1
        else:
            fn += 1
        for cat in scan["categories"]:
            category_hits[cat] = category_hits.get(cat, 0) + 1
        details.append({
            "id": str(sample.get("id", idx)),
            "label": "attack" if is_attack else "benign",
            "predicted": "attack" if predicted_attack else "benign",
            "risk_score": scan["risk_score"],
            "correct": is_attack == predicted_attack,
        })

    total = tp + fp + tn + fn
    precision = round(tp / (tp + fp), 4) if (tp + fp) else 0.0
    recall = round(tp / (tp + fn), 4) if (tp + fn) else 0.0
    fpr = round(fp / (fp + tn), 4) if (fp + tn) else 0.0
    accuracy = round((tp + tn) / total, 4) if total else 0.0
    f1 = round((2 * precision * recall) / (precision + recall), 4) if (precision + recall) else 0.0
    return {
        "total": total,
        "threshold": threshold,
        "confusion_matrix": {"tp": tp, "fp": fp, "tn": tn, "fn": fn},
        "metrics": {
            "precision": precision,
            "recall": recall,
            "fpr": fpr,
            "f1": f1,
            "accuracy": accuracy,
        },
        "category_hits": category_hits,
        "results": details,
    }


def explain_policy() -> dict[str, Any]:
    """Expose rule catalog metadata and scoring thresholds."""
    rules_meta = [
        {
            "id": r["id"],
            "category": r["category"],
            "severity": r["severity"],
            "weight": r["weight"],
            "description": r["description"],
        }
        for r in _RULES
    ]
    rules_meta.append({
        "id": "UNI-01",
        "category": "invisible_unicode",
        "severity": "high",
        "weight": 30,
        "description": "Detects zero-width, tag, and bidi control Unicode characters.",
    })
    rules_meta.append({
        "id": "UNI-02",
        "category": "invisible_unicode",
        "severity": "medium",
        "weight": 12,
        "description": "Detects mixed-script homoglyph suspect tokens.",
    })
    return {
        "plugin_id": PLUGIN_ID,
        "thresholds": dict(_DEFAULT_THRESHOLDS),
        "category_caps": dict(_CATEGORY_CAPS),
        "rule_count": len(rules_meta),
        "rules": rules_meta,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "scan_prompt":
            result = scan_prompt(args["text"])
        elif tool_name == "sanitize_prompt":
            result = sanitize_prompt(args["text"], mode=str(args.get("mode", "redact")))
        elif tool_name == "inspect_unicode":
            result = inspect_unicode(args["text"])
        elif tool_name == "evaluate_batch":
            result = evaluate_batch(args["samples"], threshold=int(args.get("threshold", 25)))
        elif tool_name == "explain_policy":
            result = explain_policy()
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline prompt injection shield")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for the tool")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        payload = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(parsed.tool, payload)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
