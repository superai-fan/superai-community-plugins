"""Pure-stdlib assistant persona and brand-voice consistency auditor."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-persona-voice-lint"

_FORMAL_EN = (
    "therefore", "however", "regarding", "assist", "confirm", "verify", "sincerely",
    "recommend", "please", "thank you", "appreciate", "ensure", "additional", "provide",
)
_CASUAL_EN = (
    "hey", "yeah", "yep", "nope", "gonna", "wanna", "gotta", "kinda", "sorta",
    "awesome", "cool", "omg", "btw", "lol", "super", "totally", "stuff", "guy", "guys",
)
_CONTRACTIONS_RE = re.compile(r"\b(?:don't|can't|won't|isn't|aren't|wasn't|weren't|didn't|i'm|we're|you're|they're|it's|that's|we'll|i'll|you'll|let's|couldn't|shouldn't|wouldn't)\b", re.IGNORECASE)
_ALL_CAPS_RE = re.compile(r"\b[A-Z]{4,}\b")
_ALLOWED_ACRONYMS = {"HTTP", "HTTPS", "JSON", "YAML", "HTML", "REST", "GRPC", "OAUTH", "OIDC", "SAML", "RBAC", "GDPR", "CCPA", "SOC2", "WCAG", "SMTP", "DKIM", "DMARC", "CSV", "UTC", "GMT", "API", "SQL", "SDK"}
_CJK_RE = re.compile(r"[\u4e00-\u9fff]")
_LATIN_RE = re.compile(r"[A-Za-z]+")

_PRESETS: dict[str, dict[str, Any]] = {
    "enterprise": {
        "min_formality": 0.65,
        "max_formality": 1.0,
        "max_exclamations": 1,
        "allow_contractions": False,
        "max_all_caps": 0,
        "prohibited_phrases": ["omg", "lol", "guys", "nope", "gonna", "太坑了", "哈哈哈"],
        "max_words": 200,
    },
    "developer": {
        "min_formality": 0.4,
        "max_formality": 0.9,
        "max_exclamations": 2,
        "allow_contractions": True,
        "max_all_caps": 2,
        "prohibited_phrases": ["synergy", "circle back", "dear valued customer", "亲"],
        "max_words": 260,
    },
    "friendly_support": {
        "min_formality": 0.35,
        "max_formality": 0.85,
        "max_exclamations": 3,
        "allow_contractions": True,
        "max_all_caps": 0,
        "prohibited_phrases": ["obviously", "you forgot", "wrong", "read the manual", "你自己看"],
        "max_words": 200,
    },
    "concise_ops": {
        "min_formality": 0.55,
        "max_formality": 1.0,
        "max_exclamations": 0,
        "allow_contractions": False,
        "max_all_caps": 1,
        "prohibited_phrases": ["hope this helps", "just checking in", "kind of", "sort of", "大概", "也许"],
        "max_words": 120,
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "measure_voice_metrics",
        "description": "Measure formality ratio, contractions, punctuation habits, caps usage, and bilingual register.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
            },
            "required": ["text"],
        },
    },
    {
        "name": "lint_persona_voice",
        "description": "Audit a reply against a built-in preset or custom brand-voice profile.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "preset": {"type": "string", "enum": list(_PRESETS.keys())},
                "profile": {"type": "object"},
            },
            "required": ["text"],
        },
    },
    {
        "name": "check_multi_turn_consistency",
        "description": "Detect formality swings, punctuation spikes, and register drift across assistant responses.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "responses": {"type": "array", "items": {"type": "string"}},
                "max_formality_spread": {"type": "number"},
            },
            "required": ["responses"],
        },
    },
    {
        "name": "list_voice_presets",
        "description": "Return built-in brand-voice preset profiles and rule thresholds.",
        "inputSchema": {
            "type": "object",
            "properties": {},
        },
    },
    {
        "name": "render_voice_audit_report",
        "description": "Render a voice lint or consistency audit result as Markdown or JSON.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "audit": {"type": "object"},
                "fmt": {"type": "string", "enum": ["markdown", "json"]},
                "title": {"type": "string"},
            },
            "required": ["audit"],
        },
    },
]


def measure_voice_metrics(text: str) -> dict[str, Any]:
    """Measure formality, contractions, punctuation habits, and ZH register cues."""
    if not isinstance(text, str) or not text.strip():
        raise ValueError("text must be a non-empty string")
    raw = text.strip()
    low = raw.lower()
    latin_words = _LATIN_RE.findall(raw)
    cjk_chars = len(_CJK_RE.findall(raw))
    word_units = len(latin_words) + round(cjk_chars / 2)

    formal_hits = sum(len(re.findall(r"(?<!\w)" + re.escape(w) + r"(?!\w)", low)) for w in _FORMAL_EN)
    casual_hits = sum(len(re.findall(r"(?<!\w)" + re.escape(w) + r"(?!\w)", low)) for w in _CASUAL_EN)
    zh_formal = raw.count("您") + raw.count("您好") + raw.count("敬请") + raw.count("烦请")
    zh_casual = raw.count("哈喽") + raw.count("嗨") + raw.count("哈哈哈") + raw.count("亲") + raw.count("咱")
    contractions = _CONTRACTIONS_RE.findall(raw)

    total_formal = formal_hits + zh_formal
    total_casual = casual_hits + zh_casual + len(contractions)
    if total_formal + total_casual == 0:
        formality = 0.65
    else:
        formality = total_formal / (total_formal + total_casual)

    exclamations = raw.count("!") + raw.count("！")
    questions = raw.count("?") + raw.count("？")
    ellipses = raw.count("...") + raw.count("…")
    caps_words = [w for w in _ALL_CAPS_RE.findall(raw) if w not in _ALLOWED_ACRONYMS]

    dominant_lang = "mixed" if (latin_words and cjk_chars) else ("zh" if cjk_chars > 0 else "en")
    zh_register = "mixed" if (raw.count("您") > 0 and raw.count("你") > 0) else ("formal" if raw.count("您") > 0 else "neutral")

    return {
        "word_units": word_units,
        "formality_ratio": round(formality, 3),
        "formal_markers": total_formal,
        "casual_markers": total_casual,
        "contraction_count": len(contractions),
        "contractions": contractions,
        "exclamation_count": exclamations,
        "question_count": questions,
        "ellipsis_count": ellipses,
        "all_caps_words": caps_words,
        "dominant_language": dominant_lang,
        "zh_register": zh_register,
    }


def lint_persona_voice(
    text: str,
    preset: str = "enterprise",
    profile: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Audit a single reply against a preset or custom voice profile."""
    if preset not in _PRESETS and profile is None:
        raise ValueError(f"Unknown preset '{preset}'; expected one of {list(_PRESETS.keys())}")
    rules = dict(_PRESETS.get(preset, _PRESETS["enterprise"]))
    if profile is not None:
        if not isinstance(profile, dict):
            raise ValueError("profile must be an object")
        rules.update(profile)

    metrics = measure_voice_metrics(text)
    low = text.lower()
    violations: list[dict[str, str]] = []

    if metrics["formality_ratio"] < float(rules["min_formality"]):
        violations.append({"rule": "formality_too_low", "detail": f"{metrics['formality_ratio']} < {rules['min_formality']}"})
    if metrics["formality_ratio"] > float(rules["max_formality"]):
        violations.append({"rule": "formality_too_high", "detail": f"{metrics['formality_ratio']} > {rules['max_formality']}"})
    if metrics["exclamation_count"] > int(rules["max_exclamations"]):
        violations.append({"rule": "too_many_exclamations", "detail": f"{metrics['exclamation_count']} > {rules['max_exclamations']}"})
    if not rules.get("allow_contractions", True) and metrics["contraction_count"] > 0:
        violations.append({"rule": "contractions_disallowed", "detail": ", ".join(metrics["contractions"][:5])})
    if len(metrics["all_caps_words"]) > int(rules.get("max_all_caps", 2)):
        violations.append({"rule": "excessive_all_caps", "detail": ", ".join(metrics["all_caps_words"][:5])})
    if metrics["word_units"] > int(rules.get("max_words", 300)):
        violations.append({"rule": "exceeds_max_words", "detail": f"{metrics['word_units']} > {rules['max_words']}"})
    if metrics["zh_register"] == "mixed":
        violations.append({"rule": "mixed_zh_pronoun_register", "detail": "Both '您' and '你' appear in the same reply"})
    for bad in rules.get("prohibited_phrases", []):
        b = str(bad).strip()
        if not b:
            continue
        if _CJK_RE.search(b):
            if b in text:
                violations.append({"rule": "prohibited_phrase", "detail": b})
        elif re.search(r"(?<!\w)" + re.escape(b) + r"(?!\w)", low):
            violations.append({"rule": "prohibited_phrase", "detail": b})

    score = max(0, 100 - len(violations) * 16)
    return {
        "preset": preset,
        "passed": len(violations) == 0,
        "score": score,
        "violation_count": len(violations),
        "violations": violations,
        "metrics": metrics,
    }


def check_multi_turn_consistency(
    responses: list[str],
    max_formality_spread: float = 0.35,
) -> dict[str, Any]:
    """Check formality, punctuation, and language consistency across multiple assistant replies."""
    if not isinstance(responses, list) or len(responses) < 2:
        raise ValueError("responses must be a list of at least 2 strings")
    if not (0.05 <= max_formality_spread <= 1.0):
        raise ValueError("max_formality_spread must be between 0.05 and 1.0")

    per_turn = [measure_voice_metrics(str(r)) for r in responses]
    formalities = [m["formality_ratio"] for m in per_turn]
    spread = round(max(formalities) - min(formalities), 3)
    langs = {m["dominant_language"] for m in per_turn}
    excl_vals = [m["exclamation_count"] for m in per_turn]

    drift_flags: list[str] = []
    if spread > max_formality_spread:
        drift_flags.append(f"formality_spread_high:{spread}>{max_formality_spread}")
    if len(langs) > 1 and ("en" in langs and "zh" in langs):
        drift_flags.append("language_switch_detected")
    if max(excl_vals) - min(excl_vals) >= 3:
        drift_flags.append("exclamation_style_shift")

    consistency_score = max(0, 100 - len(drift_flags) * 28)
    return {
        "turn_count": len(responses),
        "consistent": len(drift_flags) == 0,
        "consistency_score": consistency_score,
        "formality_min": min(formalities),
        "formality_max": max(formalities),
        "formality_spread": spread,
        "languages_seen": sorted(langs),
        "drift_flags": drift_flags,
    }


def list_voice_presets() -> dict[str, Any]:
    """Return built-in brand-voice preset profiles."""
    return {"preset_count": len(_PRESETS), "presets": _PRESETS}


def render_voice_audit_report(
    audit: dict[str, Any],
    fmt: str = "markdown",
    title: str = "Persona Voice Audit Report",
) -> dict[str, Any]:
    """Render a lint or consistency audit result as Markdown or JSON."""
    if not isinstance(audit, dict):
        raise ValueError("audit must be an object")
    if fmt not in ("markdown", "json"):
        raise ValueError("fmt must be 'markdown' or 'json'")
    if fmt == "json":
        return {"format": "json", "rendered": json.dumps({"title": title, **audit}, ensure_ascii=False, indent=2)}

    score = audit.get("score", audit.get("consistency_score", 0))
    passed = audit.get("passed", audit.get("consistent", False))
    lines = [
        f"# {title}",
        f"- **Score**: {score}/100 | **Passed**: {'Yes' if passed else 'No'}",
    ]
    if "violations" in audit:
        lines.append("")
        lines.append("## Violations")
        if not audit["violations"]:
            lines.append("- _No violations found._")
        else:
            for v in audit["violations"]:
                lines.append(f"- `{v['rule']}`: {v['detail']}")
    if "drift_flags" in audit:
        lines.append("")
        lines.append("## Drift Flags")
        for f in audit["drift_flags"] or ["None"]:
            lines.append(f"- {f}")
    return {"format": "markdown", "rendered": "\n".join(lines)}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    payload = {} if args is None else args
    if not isinstance(payload, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": "args must be an object"}
    try:
        if name == "measure_voice_metrics":
            result = measure_voice_metrics(payload["text"])
        elif name == "lint_persona_voice":
            result = lint_persona_voice(
                payload["text"],
                str(payload.get("preset", "enterprise")),
                payload.get("profile"),
            )
        elif name == "check_multi_turn_consistency":
            result = check_multi_turn_consistency(
                payload["responses"],
                float(payload.get("max_formality_spread", 0.35)),
            )
        elif name == "list_voice_presets":
            result = list_voice_presets()
        elif name == "render_voice_audit_report":
            result = render_voice_audit_report(
                payload["audit"],
                str(payload.get("fmt", "markdown")),
                str(payload.get("title", "Persona Voice Audit Report")),
            )
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Assistant persona and brand-voice consistency auditor")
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
