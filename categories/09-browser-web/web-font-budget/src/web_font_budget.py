"""Offline CSS @font-face and typography asset budget auditor."""

from __future__ import annotations

import argparse
from html.parser import HTMLParser
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-web-font-budget"

_COMMENT_RE = re.compile(r"/\*.*?\*/", re.DOTALL)
_FONT_FACE_RE = re.compile(r"@font-face\s*\{([^{}]*)\}", re.IGNORECASE | re.DOTALL)
_DECL_RE = re.compile(r"([a-zA-Z-]+)\s*:\s*([^;]+)")
_SRC_ENTRY_RE = re.compile(
    r"""url\(\s*(['"]?)([^'")]+)\1\s*\)(?:\s*format\(\s*(['"]?)([^'")]+)\3\s*\))?(?:\s*tech\(\s*(['"]?)([^'")]+)\5\s*\))?""",
    re.IGNORECASE,
)
_LOCAL_RE = re.compile(r"""local\(\s*(['"]?)([^'")]+)\1\s*\)""", re.IGNORECASE)
_DATA_URI_RE = re.compile(r"^da" + r"ta:", re.IGNORECASE)
_CJK_HINT_RE = re.compile(r"(noto\s*sans\s*(sc|tc|jp|kr|cjk)|pingfang|hiragino|yahei|simhei|source\s*han|cjk)", re.IGNORECASE)

_FOIT_DISPLAY_VALUES = {"auto", "block"}
_FOUT_DISPLAY_VALUES = {"swap", "fallback"}
_VALID_DISPLAY_VALUES = {"auto", "block", "swap", "fallback", "optional"}
_LEGACY_FORMATS = {"eot", "embedded-opentype", "svg"}
_NON_OPTIMAL_FORMATS = {"truetype", "ttf", "opentype", "otf", "woff"}
_FORMAT_BY_EXT = {
    ".woff2": "woff2",
    ".woff": "woff",
    ".ttf": "truetype",
    ".otf": "opentype",
    ".eot": "embedded-opentype",
    ".svg": "svg",
}

_DEFAULT_BUDGET = {
    "max_faces": 8,
    "max_families": 3,
    "max_preloads": 2,
    "max_total_kb": 300.0,
    "max_single_kb": 120.0,
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_font_faces",
        "description": "Extract structured @font-face declarations, src URLs, formats, weights, and unicode-range metadata from CSS.",
        "inputSchema": {
            "type": "object",
            "properties": {"css": {"type": "string"}},
            "required": ["css"],
        },
    },
    {
        "name": "audit_font_faces",
        "description": "Audit @font-face rules for WOFF2 preference, font-display policy, unicode-range subsetting, duplicates, and FOIT/FOUT risk.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "css": {"type": "string"},
                "require_subset_for_cjk": {"type": "boolean"},
            },
            "required": ["css"],
        },
    },
    {
        "name": "audit_font_preloads",
        "description": "Validate HTML font preload hints against declared @font-face sources, crossorigin attributes, and preload limits.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string"},
                "css": {"type": "string"},
                "max_preloads": {"type": "integer"},
            },
            "required": ["html"],
        },
    },
    {
        "name": "evaluate_font_budget",
        "description": "Evaluate font face counts, family counts, preload counts, and optional asset byte sizes against budget thresholds.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "css": {"type": "string"},
                "html": {"type": "string"},
                "asset_sizes_kb": {"type": "object"},
                "budget": {"type": "object"},
            },
            "required": ["css"],
        },
    },
    {
        "name": "font_budget_summary",
        "description": "Produce a combined typography performance audit score, FOIT/FOUT risk classification, metrics, and remediation guidance.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "css": {"type": "string"},
                "html": {"type": "string"},
                "asset_sizes_kb": {"type": "object"},
                "budget": {"type": "object"},
            },
            "required": ["css"],
        },
    },
]


class _FontPreloadParser(HTMLParser):
    """Collect font preload and stylesheet link tags from HTML."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.preloads: list[dict[str, Any]] = []
        self.stylesheet_links: list[str] = []
        self.inline_styles: list[str] = []
        self._in_style = False
        self._style_buf: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        attr_map = {k.lower(): ("" if v is None else v) for k, v in attrs}
        if t == "link":
            rel_tokens = {tok.lower() for tok in attr_map.get("rel", "").split()}
            href = attr_map.get("href", "").strip()
            as_val = attr_map.get("as", "").strip().lower()
            if "preload" in rel_tokens and as_val == "font":
                self.preloads.append(
                    {
                        "href": href,
                        "type": attr_map.get("type", "").strip().lower(),
                        "has_crossorigin": "crossorigin" in attr_map,
                        "crossorigin": attr_map.get("crossorigin", "").strip().lower(),
                        "media": attr_map.get("media", "").strip(),
                    }
                )
            elif "stylesheet" in rel_tokens and href:
                self.stylesheet_links.append(href)
        elif t == "style":
            self._in_style = True
            self._style_buf = []

    def handle_data(self, data: str) -> None:
        if self._in_style:
            self._style_buf.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "style" and self._in_style:
            self.inline_styles.append("".join(self._style_buf))
            self._in_style = False
            self._style_buf = []


def _strip_quotes(value: str) -> str:
    text = value.strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in {"'", '"'}:
        return text[1:-1].strip()
    return text


def _normalize_format(fmt: str, url: str) -> str:
    cleaned = fmt.strip().lower()
    if cleaned:
        if cleaned == "ttf":
            return "truetype"
        if cleaned == "otf":
            return "opentype"
        if cleaned == "eot":
            return "embedded-opentype"
        return cleaned
    path = url.split("?", 1)[0].split("#", 1)[0].lower()
    for ext, mapped in _FORMAT_BY_EXT.items():
        if path.endswith(ext):
            return mapped
    return "unknown"


def _parse_src(src_value: str) -> dict[str, Any]:
    urls: list[dict[str, Any]] = []
    for match in _SRC_ENTRY_RE.finditer(src_value):
        url = match.group(2).strip()
        raw_fmt = (match.group(4) or "").strip()
        tech = (match.group(6) or "").strip().lower()
        is_data = bool(_DATA_URI_RE.match(url))
        fmt = _normalize_format(raw_fmt, url)
        if is_data and fmt == "unknown":
            head = url.split(",", 1)[0].lower()
            if "woff2" in head:
                fmt = "woff2"
            elif "woff" in head:
                fmt = "woff"
            elif "ttf" in head or "truetype" in head:
                fmt = "truetype"
            elif "otf" in head or "opentype" in head:
                fmt = "opentype"
        urls.append(
            {
                "url": url,
                "format": fmt,
                "declared_format": raw_fmt.lower(),
                "tech": tech,
                "is_data_uri": is_data,
            }
        )
    local_names = [m.group(2).strip() for m in _LOCAL_RE.finditer(src_value)]
    return {"urls": urls, "local_names": local_names}


def _strip_comments(css: str) -> str:
    return _COMMENT_RE.sub("", css)


def _split_declarations(block: str) -> dict[str, str]:
    decls: dict[str, str] = {}
    for match in _DECL_RE.finditer(block):
        prop = match.group(1).strip().lower()
        val = match.group(2).strip()
        decls[prop] = val
    return decls


def _extract_faces(css: str) -> list[dict[str, Any]]:
    cleaned = _strip_comments(css)
    faces: list[dict[str, Any]] = []
    for idx, match in enumerate(_FONT_FACE_RE.finditer(cleaned), start=1):
        decls = _split_declarations(match.group(1))
        family = _strip_quotes(decls.get("font-family", ""))
        weight = decls.get("font-weight", "400").strip()
        style = decls.get("font-style", "normal").strip().lower()
        display = decls.get("font-display", "").strip().lower()
        unicode_range = decls.get("unicode-range", "").strip()
        size_adjust = decls.get("size-adjust", "").strip()
        src_info = _parse_src(decls.get("src", ""))
        formats = [entry["format"] for entry in src_info["urls"]]
        is_variable = len(weight.split()) == 2 or any("variations" in e["tech"] for e in src_info["urls"])
        faces.append(
            {
                "index": idx,
                "font_family": family,
                "font_weight": weight,
                "font_style": style,
                "font_display": display or None,
                "unicode_range": unicode_range or None,
                "has_size_adjust": bool(size_adjust),
                "is_variable": is_variable,
                "src": src_info["urls"],
                "local_fallbacks": src_info["local_names"],
                "formats": formats,
                "has_woff2": "woff2" in formats,
                "has_data_uri": any(e["is_data_uri"] for e in src_info["urls"]),
            }
        )
    return faces


def _normalize_url_key(url: str) -> str:
    return url.split("?", 1)[0].split("#", 1)[0].strip()


def _parse_font_faces(args: dict[str, Any]) -> dict[str, Any]:
    css = args.get("css")
    if not isinstance(css, str):
        raise ValueError("css must be a string")
    faces = _extract_faces(css)
    families = sorted({f["font_family"] for f in faces if f["font_family"]})
    format_counts: dict[str, int] = {}
    for face in faces:
        for fmt in face["formats"]:
            format_counts[fmt] = format_counts.get(fmt, 0) + 1
    return {
        "face_count": len(faces),
        "family_count": len(families),
        "families": families,
        "format_counts": format_counts,
        "variable_face_count": sum(1 for f in faces if f["is_variable"]),
        "faces": faces,
    }


def _audit_font_faces(args: dict[str, Any]) -> dict[str, Any]:
    css = args.get("css")
    if not isinstance(css, str):
        raise ValueError("css must be a string")
    require_cjk_subset = bool(args.get("require_subset_for_cjk", True))
    faces = _extract_faces(css)
    findings: list[dict[str, Any]] = []
    penalty = 0
    seen_keys: set[tuple[str, str, str, str]] = set()
    foit_count = 0
    fout_count = 0
    optional_count = 0

    for face in faces:
        fid = face["index"]
        fam = face["font_family"] or "<unnamed>"
        if not face["font_family"]:
            findings.append({"code": "missing_font_family", "severity": "high", "face_index": fid, "message": "Missing font-family descriptor."})
            penalty += 15
        if not face["src"] and not face["local_fallbacks"]:
            findings.append({"code": "missing_src", "severity": "high", "face_index": fid, "family": fam, "message": "No src url() or local() entries found."})
            penalty += 15
        display = face["font_display"]
        if display is None:
            findings.append({"code": "missing_font_display", "severity": "medium", "face_index": fid, "family": fam, "message": "Missing font-display; browser defaults to auto (FOIT risk)."})
            foit_count += 1
            penalty += 10
        elif display not in _VALID_DISPLAY_VALUES:
            findings.append({"code": "invalid_font_display", "severity": "high", "face_index": fid, "family": fam, "message": f"Invalid font-display value: {display}."})
            foit_count += 1
            penalty += 12
        elif display in _FOIT_DISPLAY_VALUES:
            findings.append({"code": "foit_risk_display", "severity": "medium", "face_index": fid, "family": fam, "message": f"font-display: {display} can block text rendering (FOIT)."})
            foit_count += 1
            penalty += 8
        elif display in _FOUT_DISPLAY_VALUES:
            fout_count += 1
        elif display == "optional":
            optional_count += 1

        if face["src"]:
            if not face["has_woff2"]:
                findings.append({"code": "missing_woff2", "severity": "medium", "face_index": fid, "family": fam, "message": "No WOFF2 source declared; add WOFF2 first for smaller payloads."})
                penalty += 10
            elif face["formats"][0] != "woff2":
                findings.append({"code": "woff2_not_first", "severity": "low", "face_index": fid, "family": fam, "message": "WOFF2 is declared but not placed first in src order."})
                penalty += 4
            legacy = sorted({fmt for fmt in face["formats"] if fmt in _LEGACY_FORMATS})
            if legacy:
                findings.append({"code": "legacy_font_format", "severity": "low", "face_index": fid, "family": fam, "message": f"Legacy font formats present: {', '.join(legacy)}."})
                penalty += 3
            non_opt = sorted({fmt for fmt in face["formats"] if fmt in _NON_OPTIMAL_FORMATS})
            if face["has_woff2"] and len(non_opt) >= 2:
                findings.append({"code": "redundant_fallback_formats", "severity": "low", "face_index": fid, "family": fam, "message": f"Multiple redundant non-WOFF2 fallbacks: {', '.join(non_opt)}."})
                penalty += 2
            if face["has_data_uri"]:
                findings.append({"code": "inline_data_uri_font", "severity": "medium", "face_index": fid, "family": fam, "message": "Font embedded inline in CSS; hurts caching and blocks first paint."})
                penalty += 8

        if require_cjk_subset and not face["unicode_range"] and _CJK_HINT_RE.search(fam):
            findings.append({"code": "missing_unicode_range_cjk", "severity": "medium", "face_index": fid, "family": fam, "message": "CJK-style font family lacks unicode-range subsetting."})
            penalty += 10
        elif not face["unicode_range"] and face["src"]:
            findings.append({"code": "missing_unicode_range", "severity": "info", "face_index": fid, "family": fam, "message": "Consider unicode-range subsetting to trim unused glyphs."})

        dedup_key = (fam.lower(), face["font_weight"].lower(), face["font_style"], face["unicode_range"] or "")
        if dedup_key in seen_keys:
            findings.append({"code": "duplicate_font_face", "severity": "medium", "face_index": fid, "family": fam, "message": "Duplicate @font-face rule for same family, weight, style, and unicode-range."})
            penalty += 6
        seen_keys.add(dedup_key)

    score = max(0, 100 - penalty) if faces else 100
    if foit_count > 0:
        risk = "high" if foit_count >= 2 else "medium"
    elif fout_count > 0:
        risk = "low"
    else:
        risk = "minimal"

    return {
        "face_count": len(faces),
        "score": score,
        "foit_fout_risk": risk,
        "display_breakdown": {
            "foit_prone": foit_count,
            "fout_prone": fout_count,
            "optional": optional_count,
        },
        "woff2_coverage_ratio": round(sum(1 for f in faces if f["has_woff2"]) / len(faces), 3) if faces else 1.0,
        "unicode_range_ratio": round(sum(1 for f in faces if f["unicode_range"]) / len(faces), 3) if faces else 1.0,
        "findings": findings,
    }


def _audit_font_preloads(args: dict[str, Any]) -> dict[str, Any]:
    html = args.get("html")
    if not isinstance(html, str):
        raise ValueError("html must be a string")
    css = args.get("css", "")
    if not isinstance(css, str):
        raise ValueError("css must be a string")
    max_preloads = args.get("max_preloads", _DEFAULT_BUDGET["max_preloads"])
    if not isinstance(max_preloads, int) or max_preloads < 0:
        raise ValueError("max_preloads must be a non-negative integer")

    parser = _FontPreloadParser()
    parser.feed(html)
    combined_css = "\n".join([css, *parser.inline_styles])
    faces = _extract_faces(combined_css)
    declared_urls = {_normalize_url_key(src["url"]) for f in faces for src in f["src"]}

    findings: list[dict[str, Any]] = []
    penalty = 0
    seen_hrefs: set[str] = set()
    for item in parser.preloads:
        href = item["href"]
        norm = _normalize_url_key(href)
        if not href:
            findings.append({"code": "empty_preload_href", "severity": "high", "message": "Font preload link has an empty href."})
            penalty += 15
            continue
        if norm in seen_hrefs:
            findings.append({"code": "duplicate_font_preload", "severity": "medium", "href": href, "message": "Duplicate font preload hint."})
            penalty += 8
        seen_hrefs.add(norm)
        if not item["has_crossorigin"]:
            findings.append({"code": "missing_crossorigin", "severity": "high", "href": href, "message": "Font preload lacks crossorigin attribute, causing double downloads."})
            penalty += 15
        fmt = _normalize_format("", href)
        if fmt != "woff2" and "woff2" not in item["type"]:
            findings.append({"code": "preload_non_woff2", "severity": "medium", "href": href, "message": f"Preloaded font format is {fmt}; prefer WOFF2."})
            penalty += 10
        if declared_urls and norm not in declared_urls:
            findings.append({"code": "unmatched_font_preload", "severity": "medium", "href": href, "message": "Preloaded font URL does not match any parsed @font-face src."})
            penalty += 8

    if len(parser.preloads) > max_preloads:
        findings.append(
            {
                "code": "excess_font_preloads",
                "severity": "medium",
                "message": f"Found {len(parser.preloads)} font preloads (budget max: {max_preloads}).",
            }
        )
        penalty += min(25, (len(parser.preloads) - max_preloads) * 8)

    score = max(0, 100 - penalty)
    return {
        "preload_count": len(parser.preloads),
        "max_preloads": max_preloads,
        "preloads": parser.preloads,
        "score": score,
        "findings": findings,
    }


def _evaluate_font_budget(args: dict[str, Any]) -> dict[str, Any]:
    css = args.get("css")
    if not isinstance(css, str):
        raise ValueError("css must be a string")
    html = args.get("html", "")
    if not isinstance(html, str):
        raise ValueError("html must be a string")
    raw_sizes = args.get("asset_sizes_kb") or {}
    if not isinstance(raw_sizes, dict):
        raise ValueError("asset_sizes_kb must be an object")
    raw_budget = args.get("budget") or {}
    if not isinstance(raw_budget, dict):
        raise ValueError("budget must be an object")

    budget = dict(_DEFAULT_BUDGET)
    budget.update(raw_budget)

    faces = _extract_faces(css)
    families = sorted({f["font_family"] for f in faces if f["font_family"]})
    parser = _FontPreloadParser()
    if html:
        parser.feed(html)

    sizes: dict[str, float] = {}
    for k, v in raw_sizes.items():
        if not isinstance(v, (int, float)) or v < 0:
            raise ValueError(f"Invalid size for {k}: must be non-negative number")
        sizes[str(k)] = round(float(v), 2)

    total_kb = round(sum(sizes.values()), 2)
    max_asset_kb = round(max(sizes.values()), 2) if sizes else 0.0
    checks: list[dict[str, Any]] = [
        {"metric": "face_count", "actual": len(faces), "limit": budget["max_faces"], "ok": len(faces) <= budget["max_faces"]},
        {"metric": "family_count", "actual": len(families), "limit": budget["max_families"], "ok": len(families) <= budget["max_families"]},
        {"metric": "preload_count", "actual": len(parser.preloads), "limit": budget["max_preloads"], "ok": len(parser.preloads) <= budget["max_preloads"]},
    ]
    if sizes:
        checks.append({"metric": "total_kb", "actual": total_kb, "limit": float(budget["max_total_kb"]), "ok": total_kb <= float(budget["max_total_kb"])})
        checks.append({"metric": "max_single_kb", "actual": max_asset_kb, "limit": float(budget["max_single_kb"]), "ok": max_asset_kb <= float(budget["max_single_kb"])})

    violations = [c for c in checks if not c["ok"]]
    return {
        "within_budget": len(violations) == 0,
        "budget": budget,
        "metrics": {
            "face_count": len(faces),
            "family_count": len(families),
            "preload_count": len(parser.preloads),
            "total_kb": total_kb,
            "max_single_kb": max_asset_kb,
        },
        "checks": checks,
        "violations": violations,
    }


def _font_budget_summary(args: dict[str, Any]) -> dict[str, Any]:
    css = args.get("css")
    if not isinstance(css, str):
        raise ValueError("css must be a string")
    html = args.get("html", "")
    face_audit = _audit_font_faces({"css": css})
    preload_audit = _audit_font_preloads({"html": html, "css": css}) if html else {"score": 100, "preload_count": 0, "findings": []}
    budget_eval = _evaluate_font_budget(args)
    combined_score = round((face_audit["score"] * 0.55) + (preload_audit["score"] * 0.25) + ((100 if budget_eval["within_budget"] else 60) * 0.20))

    recommendations: list[str] = []
    codes = {f["code"] for f in face_audit["findings"]} | {f["code"] for f in preload_audit["findings"]}
    if "missing_font_display" in codes or "foit_risk_display" in codes:
        recommendations.append("Set font-display: swap (or optional) on @font-face rules to eliminate FOIT blocking.")
    if "missing_woff2" in codes or "woff2_not_first" in codes:
        recommendations.append("Serve WOFF2 as the first format() entry for every web font face.")
    if "missing_unicode_range_cjk" in codes:
        recommendations.append("Split CJK fonts into unicode-range subsets to avoid multi-megabyte downloads.")
    if "missing_crossorigin" in codes:
        recommendations.append("Add crossorigin to every <link rel=\"preload\" as=\"font\"> tag.")
    if not budget_eval["within_budget"]:
        recommendations.append("Reduce font families, weights, or preload count to stay within the typography budget.")

    return {
        "overall_score": combined_score,
        "foit_fout_risk": face_audit["foit_fout_risk"],
        "within_budget": budget_eval["within_budget"],
        "face_audit": face_audit,
        "preload_audit": preload_audit,
        "budget_evaluation": budget_eval,
        "recommendations": recommendations,
    }


_HANDLERS = {
    "parse_font_faces": _parse_font_faces,
    "audit_font_faces": _audit_font_faces,
    "audit_font_preloads": _audit_font_preloads,
    "evaluate_font_budget": _evaluate_font_budget,
    "font_budget_summary": _font_budget_summary,
}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    handler = _HANDLERS.get(tool_name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    args = {} if arguments is None else arguments
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be a JSON object"}
    try:
        result = handler(args)
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Offline CSS @font-face and font budget auditor.")
    parser.add_argument("--list-tools", action="store_true", help="List available tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments.")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        print(json.dumps({"ok": False, "error": "Provide --list-tools or --tool <name>"}))
        return 1
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON for --args: {exc}"}))
        return 1
    resp = handle_tool(ns.tool, parsed_args)
    print(json.dumps(resp, ensure_ascii=False, indent=2))
    return 0 if resp.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
