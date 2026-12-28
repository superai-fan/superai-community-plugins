"""Cross-plugin license compatibility and LICENSE-text similarity verifier.

Pure Python 3.12 standard library implementation with zero network calls.
"""

from __future__ import annotations

import argparse
from collections import Counter
from itertools import combinations
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-plugin-license-qa"

_SPDX_PROFILES: dict[str, set[str]] = {
    "MIT": {
        "mit", "permission", "hereby", "granted", "free", "charge", "software",
        "without", "restriction", "publish", "distribute", "sublicense",
        "warranty", "implied", "merchantability", "noninfringement", "as", "is",
    },
    "Apache-2.0": {
        "apache", "license", "version", "2", "0", "patent", "trademark",
        "derivative", "works", "notice", "redistribution", "contribut",
        "granted", "perpetual", "worldwide", "royalty",
    },
    "BSD-3-Clause": {
        "redistribution", "binary", "forms", "modification", "permitted",
        "copyright", "notice", "disclaimer", "endorse", "promote",
        "products", "derived", "written", "permission", "neither", "contributors",
    },
    "BSD-2-Clause": {
        "redistribution", "binary", "forms", "modification", "permitted",
        "copyright", "notice", "disclaimer", "documentation", "materials",
        "provided", "distribution", "liability", "damages",
    },
    "ISC": {
        "isc", "permission", "use", "copy", "modify", "distribute", "software",
        "purpose", "with", "without", "fee", "hereby", "granted", "provided",
        "above", "copyright", "negligence", "tortious",
    },
    "MPL-2.0": {
        "mozilla", "public", "license", "covered", "software", "source", "code",
        "form", "executable", "larger", "work", "secondary", "incompatible",
    },
    "GPL-3.0": {
        "gnu", "general", "public", "license", "copyleft", "corresponding",
        "source", "convey", "program", "free", "software", "foundation", "warranty",
    },
}

_COPYLEFT = frozenset({"GPL-3.0", "AGPL-3.0"})
_PERMISSIVE = frozenset({"MIT", "Apache-2.0", "BSD-2-Clause", "BSD-3-Clause", "ISC"})
_COPYRIGHT_RE = re.compile(r"copyright\s*(?:\(c\)|©)?\s*(\d{4}(?:\s*-\s*\d{4})?)\s+(.+)", re.IGNORECASE)
_TOKEN_RE = re.compile(r"[a-z0-9]+")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "detect_spdx_from_text",
        "description": "Match actual LICENSE file text against canonical SPDX token fingerprints.",
        "inputSchema": {
            "type": "object",
            "required": ["license_text"],
            "properties": {
                "license_text": {"type": "string"},
            },
        },
    },
    {
        "name": "verify_manifest_license",
        "description": "Confirm a plugin's declared SPDX ID matches its actual LICENSE text and copyright notice.",
        "inputSchema": {
            "type": "object",
            "required": ["declared_spdx", "license_text"],
            "properties": {
                "plugin_id": {"type": "string"},
                "declared_spdx": {"type": "string"},
                "license_text": {"type": "string"},
                "min_confidence": {"type": "number"},
            },
        },
    },
    {
        "name": "audit_catalog_licenses",
        "description": "Batch-audit declared SPDX IDs, LICENSE text matches, and allowlist compliance.",
        "inputSchema": {
            "type": "object",
            "required": ["plugins"],
            "properties": {
                "plugins": {"type": "array"},
                "allowed_licenses": {"type": "array"},
            },
        },
    },
    {
        "name": "check_license_compatibility",
        "description": "Evaluate pairwise license compatibility across a plugin bundle.",
        "inputSchema": {
            "type": "object",
            "required": ["licenses"],
            "properties": {
                "licenses": {"type": "array"},
            },
        },
    },
    {
        "name": "render_license_qa_report",
        "description": "Render a Markdown license verification and compatibility audit report.",
        "inputSchema": {
            "type": "object",
            "required": ["plugins"],
            "properties": {
                "plugins": {"type": "array"},
                "title": {"type": "string"},
            },
        },
    },
]


def _detect_spdx(text: str) -> dict[str, Any]:
    if not isinstance(text, str) or not text.strip():
        return {"detected_spdx": "UNKNOWN", "confidence": 0.0, "copyright": None, "candidates": []}
    tokens = set(_TOKEN_RE.findall(text.lower()))
    scores: list[dict[str, Any]] = []
    for spdx, profile in _SPDX_PROFILES.items():
        # Match prefix tokens such as contribut -> contributor/contributions
        matched = sum(1 for kw in profile if kw in tokens or any(tok.startswith(kw) for tok in tokens if len(kw) >= 6))
        score = matched / max(1, len(profile))
        # Apply concise header bonus for exact title lines
        first_lines = " ".join(text.splitlines()[:4]).lower()
        if spdx == "MIT" and "mit license" in first_lines:
            score = min(1.0, score + 0.15)
        elif spdx == "Apache-2.0" and "apache license" in first_lines:
            score = min(1.0, score + 0.15)
        elif spdx == "ISC" and "isc license" in first_lines:
            score = min(1.0, score + 0.15)
        elif spdx == "GPL-3.0" and "gnu general public license" in first_lines:
            score = min(1.0, score + 0.15)
        elif spdx == "MPL-2.0" and "mozilla public license" in first_lines:
            score = min(1.0, score + 0.15)
        scores.append({"spdx": spdx, "confidence": round(min(1.0, score), 4)})

    scores.sort(key=lambda s: (-s["confidence"], s["spdx"]))
    top = scores[0]
    detected = top["spdx"] if top["confidence"] >= 0.35 else "UNKNOWN"
    cp_match = _COPYRIGHT_RE.search(text)
    cp_info = {"year": cp_match.group(1).strip(), "holder": cp_match.group(2).strip()} if cp_match else None
    return {
        "detected_spdx": detected,
        "confidence": top["confidence"],
        "copyright": cp_info,
        "candidates": scores[:3],
    }


def _verify_one(declared: str, text: str, plugin_id: str | None = None, min_conf: float = 0.45) -> dict[str, Any]:
    declared_clean = str(declared or "").strip()
    det = _detect_spdx(text)
    issues: list[str] = []
    if not declared_clean:
        issues.append("missing_declared_spdx")
    if det["detected_spdx"] == "UNKNOWN":
        issues.append("unrecognized_license_text")
    elif declared_clean and det["detected_spdx"].lower() != declared_clean.lower():
        issues.append(f"spdx_mismatch:{declared_clean}!={det['detected_spdx']}")
    if det["confidence"] < min_conf:
        issues.append("low_similarity_confidence")
    if det["copyright"] is None:
        issues.append("missing_copyright_line")
    return {
        "plugin_id": plugin_id,
        "declared_spdx": declared_clean,
        "detected_spdx": det["detected_spdx"],
        "confidence": det["confidence"],
        "copyright": det["copyright"],
        "valid": len(issues) == 0,
        "issues": issues,
    }


def _tool_detect_spdx_from_text(args: dict[str, Any]) -> dict[str, Any]:
    if "license_text" not in args:
        raise ValueError("Missing required argument: 'license_text'.")
    return _detect_spdx(str(args["license_text"]))


def _tool_verify_manifest_license(args: dict[str, Any]) -> dict[str, Any]:
    if "declared_spdx" not in args or "license_text" not in args:
        raise ValueError("Missing required arguments: 'declared_spdx' and 'license_text'.")
    return _verify_one(
        str(args["declared_spdx"]),
        str(args["license_text"]),
        plugin_id=str(args.get("plugin_id") or "").strip() or None,
        min_conf=float(args.get("min_confidence", 0.45)),
    )


def _tool_audit_catalog_licenses(args: dict[str, Any]) -> dict[str, Any]:
    plugins = args.get("plugins")
    if not isinstance(plugins, list):
        raise ValueError("'plugins' must be a list.")
    allow_raw = args.get("allowed_licenses")
    allow = {str(x).strip().lower() for x in allow_raw} if isinstance(allow_raw, list) else {x.lower() for x in _PERMISSIVE}

    records: list[dict[str, Any]] = []
    counts: Counter[str] = Counter()
    for idx, entry in enumerate(plugins):
        if not isinstance(entry, dict):
            raise ValueError(f"Plugin entry #{idx} must be an object.")
        pid = str(entry.get("plugin_id") or entry.get("slug") or f"plugin-{idx + 1}").strip()
        declared = str(entry.get("declared_spdx") or entry.get("license") or "").strip()
        text = str(entry.get("license_text") or "")
        rec = _verify_one(declared, text, plugin_id=pid)
        if declared.lower() not in allow:
            rec["issues"].append(f"not_in_allowlist:{declared}")
            rec["valid"] = False
        counts[declared or "MISSING"] += 1
        records.append(rec)

    valid_count = sum(1 for r in records if r["valid"])
    return {
        "records": records,
        "license_counts": dict(counts.most_common()),
        "summary": {
            "total": len(records),
            "valid_count": valid_count,
            "flagged_count": len(records) - valid_count,
        },
    }


def _tool_check_license_compatibility(args: dict[str, Any]) -> dict[str, Any]:
    raw_lics = args.get("licenses")
    if not isinstance(raw_lics, list):
        raise ValueError("'licenses' must be a list of SPDX strings.")
    unique = sorted({str(x).strip() for x in raw_lics if str(x).strip()})
    conflicts: list[dict[str, str]] = []
    for left, right in combinations(unique, 2):
        if (left in _COPYLEFT and right == "MPL-2.0") or (right in _COPYLEFT and left == "MPL-2.0"):
            conflicts.append({"left": left, "right": right, "severity": "warning", "reason": "copyleft_weak_copyleft_review"})
        elif (left == "GPL-3.0" and right == "BSD-3-Clause") or (right == "GPL-3.0" and left == "BSD-3-Clause"):
            continue
        elif (left in _COPYLEFT and right in _PERMISSIVE) or (right in _COPYLEFT and left in _PERMISSIVE):
            conflicts.append({"left": left, "right": right, "severity": "warning", "reason": "copyleft_contaminates_bundle"})
    return {
        "licenses": unique,
        "compatible": all(c["severity"] != "error" for c in conflicts) and len(conflicts) == 0,
        "conflicts": conflicts,
    }


def _tool_render_license_qa_report(args: dict[str, Any]) -> dict[str, Any]:
    audit = _tool_audit_catalog_licenses(args)
    compat = _tool_check_license_compatibility({"licenses": list(audit["license_counts"].keys())})
    title = str(args.get("title") or "Plugin License QA Report").strip()
    sm = audit["summary"]
    lines = [
        f"# {title}",
        "",
        f"- Plugins audited: **{sm['total']}** | Valid: **{sm['valid_count']}** | Flagged: **{sm['flagged_count']}**",
        f"- Bundle license compatibility: **{'OK' if compat['compatible'] else 'REVIEW_REQUIRED'}**",
        "",
        "## License Counts",
        "",
    ]
    for lic, cnt in audit["license_counts"].items():
        lines.append(f"- `{lic}`: **{cnt}**")
    if sm["flagged_count"] > 0:
        lines.extend(["", "## Flagged Plugins", ""])
        for rec in audit["records"]:
            if not rec["valid"]:
                lines.append(f"- `{rec['plugin_id']}`: {', '.join(rec['issues'])}")
    return {"markdown": "\n".join(lines) + "\n", "summary": sm, "compatible": compat["compatible"]}


_DISPATCH = {
    "detect_spdx_from_text": _tool_detect_spdx_from_text,
    "verify_manifest_license": _tool_verify_manifest_license,
    "audit_catalog_licenses": _tool_audit_catalog_licenses,
    "check_license_compatibility": _tool_check_license_compatibility,
    "render_license_qa_report": _tool_render_license_qa_report,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool call and return a standardized envelope."""
    handler = _DISPATCH.get(name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {name}"}
    payload = {} if args is None else args
    if not isinstance(payload, dict):
        return {"ok": False, "error": "Tool arguments must be a JSON object."}
    try:
        result = handler(payload)
    except (ValueError, TypeError) as exc:
        return {"ok": False, "error": str(exc)}
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog="plugin-license-qa")
    parser.add_argument("--list-tools", action="store_true", help="List available tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments.")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        print(json.dumps({"ok": False, "error": "Specify --list-tools or --tool <name>."}))
        return 2
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON for --args: {exc.msg}"}))
        return 2
    response = handle_tool(ns.tool, parsed_args)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
