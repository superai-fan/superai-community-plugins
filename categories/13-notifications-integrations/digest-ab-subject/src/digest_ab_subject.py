"""Email Digest Subject-Line & Preview QA (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any
import unicodedata

PLUGIN_ID = "superai-digest-ab-subject"

CLIENT_WIDTH_CAPS = {
    "ios_mail": 36,
    "android_mail": 32,
    "desktop_web": 60,
}

PREHEADER_CAPS = {
    "ios_mail": 90,
    "android_mail": 70,
    "desktop_web": 110,
}

SPAM_TRIGGERS = (
    "act now",
    "free!!!",
    "limited time",
    "click here",
    "buy now",
    "guaranteed",
    "100% free",
    "urgent!!!",
    "winner",
    "立即抢购",
    "免费领取",
    "稳赚",
    "点此查看",
)

URGENCY_TOKENS = ("urgent", "action required", "critical", "asap", "emergency", "紧急", "立即处理")


def _display_width(text: str) -> int:
    width = 0
    for ch in text:
        width += 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1
    return width


def _truncate_width(text: str, cap: int) -> str:
    if _display_width(text) <= cap:
        return text
    out: list[str] = []
    cur = 0
    target = max(1, cap - 1)
    for ch in text:
        w = 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1
        if cur + w > target:
            break
        out.append(ch)
        cur += w
    return "".join(out).rstrip() + "…"


def _has_cjk(text: str) -> bool:
    return any(unicodedata.east_asian_width(ch) in ("W", "F") for ch in text)


def _has_all_caps_shout(text: str) -> bool:
    words = [w.strip(".,!?:;()[]{}") for w in text.split()]
    shout_words = [w for w in words if len(w) >= 4 and w.isascii() and w.isalpha() and w.isupper()]
    return len(shout_words) >= 2


def preview_client_truncations(
    subject: str,
    preheader: str = "",
) -> dict[str, Any]:
    """Preview how a subject line and preheader truncate on iOS, Android, and desktop."""
    subj = str(subject).strip()
    pre = str(preheader).strip()
    if not subj:
        raise ValueError("subject cannot be empty.")

    previews: dict[str, dict[str, Any]] = {}
    subj_w = _display_width(subj)
    pre_w = _display_width(pre)
    for client, s_cap in CLIENT_WIDTH_CAPS.items():
        p_cap = PREHEADER_CAPS[client]
        previews[client] = {
            "subject_cap": s_cap,
            "subject_truncated": subj_w > s_cap,
            "subject_preview": _truncate_width(subj, s_cap),
            "preheader_cap": p_cap,
            "preheader_truncated": pre_w > p_cap,
            "preheader_preview": _truncate_width(pre, p_cap) if pre else "",
        }
    return {
        "subject": subj,
        "subject_char_len": len(subj),
        "subject_display_width": subj_w,
        "preheader_display_width": pre_w,
        "previews": previews,
    }


def audit_subject_line(
    subject: str,
    preheader: str = "",
    allow_urgency: bool = False,
) -> dict[str, Any]:
    """Audit an email digest subject and preheader for readability, width, and spam cues."""
    subj = str(subject).strip()
    pre = str(preheader).strip()
    if not subj:
        raise ValueError("subject cannot be empty.")

    subj_w = _display_width(subj)
    pre_w = _display_width(pre)
    low_subj = subj.lower()
    low_pre = pre.lower()
    issues: list[dict[str, str]] = []

    if subj_w > CLIENT_WIDTH_CAPS["desktop_web"]:
        issues.append(
            {
                "severity": "high",
                "code": "desktop_truncation",
                "detail": f"Subject visual width ({subj_w}) exceeds desktop cap ({CLIENT_WIDTH_CAPS['desktop_web']}).",
            }
        )
    elif subj_w > CLIENT_WIDTH_CAPS["ios_mail"]:
        issues.append(
            {
                "severity": "low",
                "code": "mobile_truncation",
                "detail": f"Subject visual width ({subj_w}) will truncate on mobile clients (iOS {CLIENT_WIDTH_CAPS['ios_mail']}).",
            }
        )
    if subj_w < 10:
        issues.append(
            {
                "severity": "medium",
                "code": "subject_too_short",
                "detail": f"Subject visual width ({subj_w}) may lack informative context.",
            }
        )

    if not pre:
        issues.append(
            {
                "severity": "medium",
                "code": "missing_preheader",
                "detail": "Missing preheader preview text; clients may pull raw header/footer boilerplate.",
            }
        )
    elif pre.lower() == low_subj:
        issues.append(
            {
                "severity": "medium",
                "code": "preheader_duplicates_subject",
                "detail": "Preheader repeats the subject verbatim instead of adding summary value.",
            }
        )
    elif pre_w > PREHEADER_CAPS["desktop_web"]:
        issues.append(
            {
                "severity": "low",
                "code": "preheader_too_long",
                "detail": f"Preheader visual width ({pre_w}) exceeds desktop cap ({PREHEADER_CAPS['desktop_web']}).",
            }
        )

    combined_low = f"{low_subj} {low_pre}"
    hits = [kw for kw in SPAM_TRIGGERS if kw in combined_low]
    if hits:
        issues.append(
            {
                "severity": "high",
                "code": "spam_trigger_phrase",
                "detail": f"Contains spam-prone phrase(s): {', '.join(hits)}.",
            }
        )
    if "!!" in subj or "??" in subj or "！！" in subj or "？？" in subj:
        issues.append(
            {
                "severity": "medium",
                "code": "excessive_punctuation",
                "detail": "Avoid repeated exclamation or question marks in subject lines.",
            }
        )
    if _has_all_caps_shout(subj):
        issues.append(
            {
                "severity": "medium",
                "code": "all_caps_words",
                "detail": "Multiple ALL-CAPS words resemble spammy shouting.",
            }
        )
    if not allow_urgency and any(tok in low_subj for tok in URGENCY_TOKENS):
        issues.append(
            {
                "severity": "low",
                "code": "unverified_urgency",
                "detail": "Urgency wording detected on a digest email; verify alert priority.",
            }
        )

    penalties = {"high": 25, "medium": 12, "low": 5}
    score = max(0, 100 - sum(penalties.get(i["severity"], 5) for i in issues))
    if any(ch.isdigit() for ch in subj) and 16 <= subj_w <= 44:
        score = min(100, score + 3)

    grade = "A" if score >= 90 else ("B" if score >= 75 else ("C" if score >= 60 else "D"))
    return {
        "subject": subj,
        "preheader": pre,
        "subject_display_width": subj_w,
        "preheader_display_width": pre_w,
        "contains_cjk": _has_cjk(subj),
        "score": score,
        "grade": grade,
        "issue_count": len(issues),
        "issues": issues,
    }


def compare_ab_subjects(
    variants: list[dict[str, Any]],
    allow_urgency: bool = False,
) -> dict[str, Any]:
    """Audit and rank multiple A/B candidate subject + preheader variants."""
    if not isinstance(variants, list) or len(variants) < 2:
        raise ValueError("variants must contain at least 2 candidate objects.")
    scored: list[dict[str, Any]] = []
    for idx, var in enumerate(variants):
        vid = str(var.get("id", f"V{idx + 1}")).strip()
        audit = audit_subject_line(
            subject=str(var.get("subject", "")),
            preheader=str(var.get("preheader", "")),
            allow_urgency=allow_urgency,
        )
        scored.append(
            {
                "id": vid,
                "subject": audit["subject"],
                "preheader": audit["preheader"],
                "score": audit["score"],
                "grade": audit["grade"],
                "subject_display_width": audit["subject_display_width"],
                "issue_count": audit["issue_count"],
                "issue_codes": [i["code"] for i in audit["issues"]],
            }
        )
    scored.sort(key=lambda r: (-r["score"], r["issue_count"], r["subject_display_width"], r["id"]))
    return {
        "variant_count": len(scored),
        "winner": scored[0],
        "ranking": scored,
    }


def lint_digest_batch(
    digests: list[dict[str, Any]],
    min_score: int = 75,
) -> dict[str, Any]:
    """Lint a batch of scheduled digest headers for duplicates and quality floor."""
    if not isinstance(digests, list) or not digests:
        raise ValueError("digests must be a non-empty list.")
    seen_subjects: dict[str, str] = {}
    duplicates: list[dict[str, str]] = []
    failed: list[str] = []
    results: list[dict[str, Any]] = []

    for idx, entry in enumerate(digests):
        did = str(entry.get("id", f"digest-{idx + 1}")).strip()
        audit = audit_subject_line(
            subject=str(entry.get("subject", "")),
            preheader=str(entry.get("preheader", "")),
            allow_urgency=bool(entry.get("allow_urgency", False)),
        )
        norm_subj = audit["subject"].lower()
        if norm_subj in seen_subjects:
            duplicates.append({"id": did, "duplicates_id": seen_subjects[norm_subj]})
        else:
            seen_subjects[norm_subj] = did
        passed = audit["score"] >= min_score
        if not passed:
            failed.append(did)
        results.append({"id": did, "score": audit["score"], "grade": audit["grade"], "passed": passed})

    return {
        "total": len(results),
        "min_score": min_score,
        "failed_count": len(failed),
        "failed_ids": failed,
        "duplicates": duplicates,
        "all_passed": not failed and not duplicates,
        "results": results,
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_subject_line",
        "description": "Audit an email digest subject line and preheader for truncation, CJK width, and spam cues.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "subject": {"type": "string"},
                "preheader": {"type": "string", "default": ""},
                "allow_urgency": {"type": "boolean", "default": False},
            },
            "required": ["subject"],
        },
    },
    {
        "name": "preview_client_truncations",
        "description": "Preview truncated subject and preheader strings across iOS, Android, and desktop clients.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "subject": {"type": "string"},
                "preheader": {"type": "string", "default": ""},
            },
            "required": ["subject"],
        },
    },
    {
        "name": "compare_ab_subjects",
        "description": "Rank multiple A/B candidate subject lines and preheaders by quality score.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "variants": {"type": "array", "items": {"type": "object"}},
                "allow_urgency": {"type": "boolean", "default": False},
            },
            "required": ["variants"],
        },
    },
    {
        "name": "lint_digest_batch",
        "description": "Audit a batch of scheduled digest emails for duplicates and minimum quality score.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "digests": {"type": "array", "items": {"type": "object"}},
                "min_score": {"type": "integer", "default": 75},
            },
            "required": ["digests"],
        },
    },
]

TOOL_HANDLERS = {
    "audit_subject_line": audit_subject_line,
    "preview_client_truncations": preview_client_truncations,
    "compare_ab_subjects": compare_ab_subjects,
    "lint_digest_batch": lint_digest_batch,
}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    if name not in TOOL_HANDLERS:
        return {"ok": False, "plugin_id": PLUGIN_ID, "error": f"Unknown tool: {name}"}
    try:
        result = TOOL_HANDLERS[name](**(arguments or {}))
    except (TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "error": str(exc)}
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Email Digest Subject-Line & Preview QA CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP TOOL_SPEC JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
    args = parser.parse_args(argv)

    if args.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not args.tool:
        parser.print_help()
        return 1
    try:
        parsed_args = json.loads(args.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    output = handle_tool_call(args.tool, parsed_args)
    print(json.dumps(output, ensure_ascii=False, indent=2))
    return 0 if output.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
