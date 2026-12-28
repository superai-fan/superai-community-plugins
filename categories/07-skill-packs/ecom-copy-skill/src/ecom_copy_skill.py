"""Pure-Python stdlib engine for the SuperAI E-Commerce Copywriting Skill."""

from __future__ import annotations

import argparse
from collections import Counter
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-ecom-copy-skill"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "generate_copy",
        "description": "Generate structured e-commerce selling-point copy using AIDA, PAS, or FAB.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "product_name": {"type": "string"},
                "framework": {"type": "string", "enum": ["AIDA", "PAS", "FAB"]},
                "language": {"type": "string", "enum": ["en", "zh"]},
                "audience": {"type": "string"},
                "features": {"type": "array", "items": {"type": "string"}},
                "pain_points": {"type": "array", "items": {"type": "string"}},
                "benefits": {"type": "array", "items": {"type": "string"}},
                "cta": {"type": "string"},
            },
            "required": ["product_name", "framework"],
        },
    },
    {
        "name": "score_title_seo",
        "description": "Score an e-commerce product title (0-100) for length, keyword coverage, specs, and readability.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "keywords": {"type": "array", "items": {"type": "string"}},
                "language": {"type": "string", "enum": ["en", "zh", "auto"]},
            },
            "required": ["title"],
        },
    },
    {
        "name": "lint_forbidden_words",
        "description": "Scan e-commerce copy for advertising compliance forbidden words and suggest safer replacements.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "extra_forbidden": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["text"],
        },
    },
]

_CJK_RE = re.compile(r"[\u4e00-\u9fff]")
_WORD_RE = re.compile(r"[A-Za-z0-9]+")
_SPEC_RE = re.compile(
    r"\b\d+(?:\.\d+)?\s*(?:ml|l|g|kg|w|kw|v|mah|cm|mm|m|pcs|pack|gb|tb|hz|db|h|hr|hrs|%|°c)\b"
    r"|\d+(?:\.\d+)?(?:毫升|升|克|千克|公斤|瓦|毫安|厘米|毫米|米|件|装|包|小时|分钟|%|度|核|倍)",
    re.IGNORECASE,
)
_NOISE_SYM_RE = re.compile(r"[!！?？★☆◆◇●■~～^@#$&*]{2,}")

_VALUE_TRIGGERS_EN = (
    "portable", "wireless", "quiet", "fast", "lightweight", "waterproof", "foldable",
    "rechargeable", "durable", "compact", "travel", "office", "home", "bedroom", "gift",
)
_VALUE_TRIGGERS_ZH = (
    "便携", "无线", "静音", "快充", "轻量化", "防水", "折叠", "耐用",
    "小巧", "家用", "办公", "宿舍", "旅行", "户外", "礼盒", "升级款",
)

# (category, severity, pattern, replacement_hint)
_COMPLIANCE_RULES: tuple[tuple[str, str, re.Pattern[str], str], ...] = (
    (
        "absolute_superlative",
        "high",
        re.compile(r"(?:国家级|世界级|全网第一|销量第一|行业第一|顶级|极致|史无前例|独一无二|绝无仅有|最[好强快便宜省优高大])"),
        "替换为可核验的客观描述（如“热销款”“实验室测试数据”）。",
    ),
    (
        "absolute_superlative",
        "high",
        re.compile(r"(?:\bthe\s+best\b|#1\b|\bnumber\s+one\b|\bworld'?s\s+(?:best|first|only)\b|\bunmatched\b|\bultimate\b)", re.IGNORECASE),
        "Replace with verifiable claims backed by specs or dated rankings.",
    ),
    (
        "medical_claim",
        "high",
        re.compile(r"(?:根治|包治|治愈|药到病除|消炎杀菌|治疗.{0,4}病|防癌|抗癌|降血压|降血糖|无副作用)"),
        "删除医疗疗效宣称，改用日常护理/舒适体验表述。",
    ),
    (
        "medical_claim",
        "high",
        re.compile(r"(?:\bcure(?:s|d)?\s+for\b|\bheals?\s+disease\b|\b100%\s+safe\b|\bzero\s+side\s+effects\b|\bclinically\s+guaranteed\b)", re.IGNORECASE),
        "Avoid unsubstantiated medical claims; describe non-clinical comfort or usage.",
    ),
    (
        "guaranteed_effect",
        "medium",
        re.compile(r"(?:100%有效|百分百有效|立竿见影|永久有效|永不褪色|保证赚钱|零风险|稳赚不赔|无效退款包过)"),
        "改为限定使用条件与实际售后政策（如“支持 7 天无理由退换”）。",
    ),
    (
        "guaranteed_effect",
        "medium",
        re.compile(r"(?:\bguaranteed\s+(?:results|cure|income|success)\b|\b100%\s+effective\b|\bforever\b|\bno\s+risk\s+ever\b)", re.IGNORECASE),
        "State specific conditions, warranty terms, or return policy instead.",
    ),
    (
        "fake_urgency",
        "low",
        re.compile(r"(?:仅限今天|错过再等一年|最后一秒|马上抢光|再不买就没了)"),
        "仅在真实活动周期内标注具体起止时间。",
    ),
    (
        "fake_urgency",
        "low",
        re.compile(r"(?:\bbuy\s+now\s+or\s+lose\s+forever\b|\blast\s+chance\s+ever\b|\bact\s+in\s+\d+\s+seconds\b)", re.IGNORECASE),
        "Use transparent promotion start/end dates instead of artificial urgency.",
    ),
)


def _clean_str_list(value: Any) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, list):
        raise ValueError("Expected a list of strings")
    items = [str(item).strip() for item in value if str(item).strip()]
    return items


def generate_copy(
    product_name: str,
    framework: str,
    language: str = "en",
    audience: str = "",
    features: list[str] | None = None,
    pain_points: list[str] | None = None,
    benefits: list[str] | None = None,
    cta: str = "",
) -> dict[str, Any]:
    """Build structured AIDA, PAS, or FAB e-commerce copy from product facts."""
    name = str(product_name).strip()
    if not name:
        raise ValueError("product_name must be a non-empty string")
    fw = str(framework).strip().upper()
    if fw not in {"AIDA", "PAS", "FAB"}:
        raise ValueError("framework must be one of: AIDA, PAS, FAB")
    lang = str(language).strip().lower()
    if lang not in {"en", "zh"}:
        raise ValueError("language must be 'en' or 'zh'")

    feats = _clean_str_list(features)
    pains = _clean_str_list(pain_points)
    bens = _clean_str_list(benefits)
    target = str(audience).strip() or ("日常消费者" if lang == "zh" else "everyday shoppers")
    call_to_action = str(cta).strip() or (
        "点击查看规格参数并加入购物车。" if lang == "zh" else "Check the full specs and add to cart today."
    )

    primary_feat = feats[0] if feats else ("精简实用设计" if lang == "zh" else "thoughtful practical design")
    primary_pain = pains[0] if pains else ("日常使用效率低、体验繁琐" if lang == "zh" else "slow, frustrating daily routines")
    primary_ben = bens[0] if bens else ("节省时间并提升使用体验" if lang == "zh" else "saves time and simplifies your routine")
    extra_feats = "、".join(feats[:3]) if lang == "zh" else ", ".join(feats[:3])
    if not extra_feats:
        extra_feats = primary_feat

    if fw == "AIDA":
        if lang == "zh":
            sections = [
                {"stage": "Attention (注意)", "text": f"专为{target}打造的 {name}，一眼解决“{primary_pain}”。"},
                {"stage": "Interest (兴趣)", "text": f"核心配置涵盖：{extra_feats}，聚焦高频刚需场景。"},
                {"stage": "Desire (欲望)", "text": f"让你{primary_ben}，把繁琐留给工具、把轻松留给自己。"},
                {"stage": "Action (行动)", "text": call_to_action},
            ]
        else:
            sections = [
                {"stage": "Attention", "text": f"Meet {name} — built for {target} tired of {primary_pain}."},
                {"stage": "Interest", "text": f"Key highlights include {extra_feats}, focused on real daily needs."},
                {"stage": "Desire", "text": f"Enjoy how it {primary_ben} without extra setup or clutter."},
                {"stage": "Action", "text": call_to_action},
            ]
    elif fw == "PAS":
        if lang == "zh":
            sections = [
                {"stage": "Problem (痛点)", "text": f"{target}在使用传统方案时，常常遇到“{primary_pain}”。"},
                {"stage": "Agitation (放大)", "text": "重复耗时的小麻烦不断积累，不仅打断节奏，也拉低了整体体验与满意度。"},
                {"stage": "Solution (方案)", "text": f"{name} 采用 {extra_feats}，帮助你{primary_ben}。{call_to_action}"},
            ]
        else:
            sections = [
                {"stage": "Problem", "text": f"Many {target} still struggle with {primary_pain}."},
                {"stage": "Agitation", "text": "Every small friction point adds up, wasting time and making daily tasks harder than they need to be."},
                {"stage": "Solution", "text": f"{name} combines {extra_feats} so it {primary_ben}. {call_to_action}"},
            ]
    else:  # FAB
        if lang == "zh":
            sections = [
                {"stage": "Feature (属性)", "text": f"{name} 具备：{extra_feats}。"},
                {"stage": "Advantage (优势)", "text": f"相比普通方案，更能针对性缓解“{primary_pain}”。"},
                {"stage": "Benefit (利益)", "text": f"为{target}直接带来“{primary_ben}”的实际体验。{call_to_action}"},
            ]
        else:
            sections = [
                {"stage": "Feature", "text": f"{name} features {extra_feats}."},
                {"stage": "Advantage", "text": f"Designed directly to reduce {primary_pain} compared to generic alternatives."},
                {"stage": "Benefit", "text": f"For {target}, that means it {primary_ben}. {call_to_action}"},
            ]

    markdown = "\n\n".join(f"**{sec['stage']}**: {sec['text']}" for sec in sections)
    return {
        "product_name": name,
        "framework": fw,
        "language": lang,
        "audience": target,
        "sections": sections,
        "markdown": markdown,
        "compliance_note": "Verify every spec, claim, and promotion term before publishing.",
    }


def _detect_language(text: str, requested: str = "auto") -> str:
    req = str(requested).strip().lower()
    if req in {"en", "zh"}:
        return req
    return "zh" if _CJK_RE.search(text) else "en"


def score_title_seo(
    title: str,
    keywords: list[str] | None = None,
    language: str = "auto",
) -> dict[str, Any]:
    """Score an e-commerce product title on a 0-100 SEO scale."""
    raw = str(title).strip()
    if not raw:
        raise ValueError("title must be a non-empty string")
    lang = _detect_language(raw, language)
    kw_list = _clean_str_list(keywords)
    length = len(raw)

    tips: list[str] = []
    # 1. Length suitability (25)
    low, high = (20, 60) if lang == "zh" else (40, 120)
    if low <= length <= high:
        length_score = 25
    elif length < low:
        length_score = max(5, int(25 * (length / low)))
        tips.append(f"Title is short ({length} chars); target {low}-{high} chars.")
    else:
        over = length - high
        length_score = max(5, 25 - min(20, over // 3))
        tips.append(f"Title may be truncated ({length} chars); keep within {low}-{high} chars.")

    # 2. Keyword coverage (30)
    lowered = raw.lower()
    matched_kw: list[str] = []
    missing_kw: list[str] = []
    if kw_list:
        for kw in kw_list:
            if kw.lower() in lowered:
                matched_kw.append(kw)
            else:
                missing_kw.append(kw)
        ratio = len(matched_kw) / len(kw_list)
        kw_score = round(30 * ratio)
        if missing_kw:
            tips.append(f"Include missing keywords: {', '.join(missing_kw)}.")
    else:
        kw_score = 18
        tips.append("Provide target keywords to verify exact search coverage.")

    # 3. Spec / numeric clarity (15)
    has_spec = bool(_SPEC_RE.search(raw))
    spec_score = 15 if has_spec else 4
    if not has_spec:
        tips.append("Add a concrete numeric spec (e.g., capacity, wattage, pack count, or size).")

    # 4. Value / scenario trigger (15)
    triggers = _VALUE_TRIGGERS_ZH if lang == "zh" else _VALUE_TRIGGERS_EN
    hit_triggers = [t for t in triggers if t in lowered]
    if hit_triggers:
        value_score = min(15, 9 + 3 * len(hit_triggers))
    else:
        value_score = 4
        tips.append("Add a scenario or benefit trigger (e.g., portable, quiet, office, 家用, 便携).")

    # 5. Anti-stuffing & readability (15)
    readability = 15
    if _NOISE_SYM_RE.search(raw):
        readability -= 6
        tips.append("Remove repeated punctuation or decorative symbols.")
    tokens = [t.lower() for t in _WORD_RE.findall(raw) if len(t) >= 3]
    repeated = [w for w, c in Counter(tokens).items() if c >= 3]
    if repeated:
        readability -= 6
        tips.append(f"Avoid keyword stuffing; repeated terms: {', '.join(repeated)}.")
    readability = max(0, readability)

    total = length_score + kw_score + spec_score + value_score + readability
    tier = "A" if total >= 85 else "B" if total >= 70 else "C" if total >= 50 else "D"
    return {
        "title": raw,
        "language": lang,
        "length": length,
        "score": total,
        "tier": tier,
        "breakdown": {
            "length": length_score,
            "keywords": kw_score,
            "specs": spec_score,
            "value_triggers": value_score,
            "readability": readability,
        },
        "matched_keywords": matched_kw,
        "missing_keywords": missing_kw,
        "value_triggers_found": hit_triggers,
        "tips": tips,
    }


def lint_forbidden_words(
    text: str,
    extra_forbidden: list[str] | None = None,
) -> dict[str, Any]:
    """Lint e-commerce copy for advertising compliance risks."""
    raw = str(text)
    if not raw.strip():
        raise ValueError("text must be a non-empty string")
    extras = _clean_str_list(extra_forbidden)

    issues: list[dict[str, Any]] = []
    for category, severity, pattern, hint in _COMPLIANCE_RULES:
        for match in pattern.finditer(raw):
            line_no = raw.count("\n", 0, match.start()) + 1
            issues.append({
                "term": match.group(0),
                "category": category,
                "severity": severity,
                "line": line_no,
                "offset": match.start(),
                "suggestion": hint,
            })

    for custom in extras:
        pat = re.compile(re.escape(custom), re.IGNORECASE)
        for match in pat.finditer(raw):
            line_no = raw.count("\n", 0, match.start()) + 1
            issues.append({
                "term": match.group(0),
                "category": "custom_forbidden",
                "severity": "high",
                "line": line_no,
                "offset": match.start(),
                "suggestion": f"Remove custom forbidden term '{custom}' or replace with compliant phrasing.",
            })

    issues.sort(key=lambda item: (item["offset"], item["term"]))
    sev_counts = Counter(item["severity"] for item in issues)
    status = "FAIL" if sev_counts.get("high", 0) > 0 else "WARN" if issues else "PASS"
    return {
        "status": status,
        "issue_count": len(issues),
        "severity_counts": {
            "high": sev_counts.get("high", 0),
            "medium": sev_counts.get("medium", 0),
            "low": sev_counts.get("low", 0),
        },
        "issues": issues,
        "disclaimer": "Automated keyword screening only; not formal legal advice.",
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP/DSH tool calls with a uniform response envelope."""
    args = arguments if arguments is not None else {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be a JSON object"}
    try:
        if tool_name == "generate_copy":
            return {
                "ok": True,
                "result": generate_copy(
                    product_name=args["product_name"],
                    framework=args["framework"],
                    language=args.get("language", "en"),
                    audience=args.get("audience", ""),
                    features=args.get("features"),
                    pain_points=args.get("pain_points"),
                    benefits=args.get("benefits"),
                    cta=args.get("cta", ""),
                ),
            }
        if tool_name == "score_title_seo":
            return {
                "ok": True,
                "result": score_title_seo(
                    title=args["title"],
                    keywords=args.get("keywords"),
                    language=args.get("language", "auto"),
                ),
            }
        if tool_name == "lint_forbidden_words":
            return {
                "ok": True,
                "result": lint_forbidden_words(
                    text=args["text"],
                    extra_forbidden=args.get("extra_forbidden"),
                ),
            }
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except KeyError as exc:
        return {"ok": False, "error": f"Missing required argument: {exc.args[0]}"}
    except (TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="SuperAI E-Commerce Copywriting Skill CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available tool schemas")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Specify --list-tools or --tool <name>")
    try:
        arguments = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON for --args: {exc}"}, ensure_ascii=False))
        return 1

    response = handle_tool(parsed.tool, arguments)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
