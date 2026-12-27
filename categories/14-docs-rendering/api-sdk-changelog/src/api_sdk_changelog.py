"""Multi-language SDK release parity, SemVer drift, and deprecation auditor."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-api-sdk-changelog"

_SEMVER_PAT = r"^v?(\d+)\.(\d+)\.(\d+)(?:-[0-9A-Za-z.-]+)?$"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_sdk_parity",
        "description": "Compare SDK feature matrices to find lagging or missing endpoints per language.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sdks": {"type": "object"},
                "baseline_features": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["sdks"],
        },
    },
    {
        "name": "detect_version_drift",
        "description": "Analyze SemVer version lag across SDK languages against the leading release.",
        "inputSchema": {
            "type": "object",
            "properties": {"sdks": {"type": "object"}},
            "required": ["sdks"],
        },
    },
    {
        "name": "extract_deprecations",
        "description": "List deprecated endpoints across SDKs and flag inconsistent deprecation markers.",
        "inputSchema": {
            "type": "object",
            "properties": {"sdks": {"type": "object"}},
            "required": ["sdks"],
        },
    },
    {
        "name": "render_parity_report",
        "description": "Render a Markdown feature parity matrix, version drift table, and action list.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sdks": {"type": "object"},
                "baseline_features": {"type": "array", "items": {"type": "string"}},
                "title": {"type": "string"},
            },
            "required": ["sdks"],
        },
    },
]


def _parse_semver(raw: str) -> tuple[int, int, int] | None:
    m = re.match(_SEMVER_PAT, str(raw).strip())
    if not m:
        return None
    return (int(m.group(1)), int(m.group(2)), int(m.group(3)))


def _normalize_sdks(sdks: dict[str, Any]) -> dict[str, dict[str, Any]]:
    if not isinstance(sdks, dict) or not sdks:
        raise ValueError("sdks must be a non-empty dict")
    norm: dict[str, dict[str, Any]] = {}
    for lang, info in sdks.items():
        if not isinstance(info, dict):
            raise ValueError(f"SDK entry '{lang}' must be a dict")
        feats = sorted({str(f).strip() for f in (info.get("features") or []) if str(f).strip()})
        deps_raw = info.get("deprecated") or []
        deps: list[dict[str, str]] = []
        for d in deps_raw:
            if isinstance(d, str) and d.strip():
                deps.append({"feature": d.strip(), "sunset": "", "replacement": ""})
            elif isinstance(d, dict) and str(d.get("feature") or "").strip():
                deps.append(
                    {
                        "feature": str(d["feature"]).strip(),
                        "sunset": str(d.get("sunset") or "").strip(),
                        "replacement": str(d.get("replacement") or "").strip(),
                    }
                )
        norm[str(lang).strip()] = {
            "version": str(info.get("version") or "0.0.0").strip(),
            "features": feats,
            "deprecated": deps,
            "release_date": str(info.get("release_date") or "").strip(),
            "notes": [str(n).strip() for n in (info.get("notes") or []) if str(n).strip()],
        }
    return norm


def audit_sdk_parity(
    sdks: dict[str, Any],
    baseline_features: list[str] | None = None,
) -> dict[str, Any]:
    """Compute feature coverage and missing endpoints across SDK languages."""
    norm = _normalize_sdks(sdks)
    if baseline_features:
        universe = sorted({str(f).strip() for f in baseline_features if str(f).strip()})
    else:
        feat_set: set[str] = set()
        for info in norm.values():
            feat_set.update(info["features"])
        universe = sorted(feat_set)

    per_sdk: dict[str, dict[str, Any]] = {}
    gaps: list[dict[str, str]] = []
    for lang, info in sorted(norm.items()):
        present = set(info["features"])
        missing = [f for f in universe if f not in present]
        extra = sorted(present - set(universe))
        coverage = round(len(set(universe) & present) / len(universe), 4) if universe else 1.0
        per_sdk[lang] = {
            "version": info["version"],
            "feature_count": len(info["features"]),
            "coverage": coverage,
            "missing": missing,
            "extra": extra,
        }
        for feat in missing:
            gaps.append({"sdk": lang, "feature": feat, "severity": "warning"})

    fully_aligned = all(len(d["missing"]) == 0 for d in per_sdk.values())
    return {
        "sdk_count": len(per_sdk),
        "baseline_count": len(universe),
        "baseline_features": universe,
        "fully_aligned": fully_aligned,
        "gap_count": len(gaps),
        "per_sdk": per_sdk,
        "gaps": gaps,
    }


def detect_version_drift(sdks: dict[str, Any]) -> dict[str, Any]:
    """Detect major, minor, or patch version drift relative to the newest SDK."""
    norm = _normalize_sdks(sdks)
    parsed: dict[str, tuple[int, int, int] | None] = {
        lang: _parse_semver(info["version"]) for lang, info in norm.items()
    }
    valid_versions = [v for v in parsed.values() if v is not None]
    if not valid_versions:
        raise ValueError("No valid SemVer versions found")
    leader = max(valid_versions)
    leader_str = f"{leader[0]}.{leader[1]}.{leader[2]}"

    entries: list[dict[str, Any]] = []
    invalid_langs: list[str] = []
    drifted_count = 0

    for lang in sorted(norm.keys()):
        raw = norm[lang]["version"]
        sv = parsed[lang]
        if sv is None:
            invalid_langs.append(lang)
            entries.append({"sdk": lang, "version": raw, "severity": "invalid_semver", "behind_by": None})
            continue
        if sv == leader:
            sev = "aligned"
            behind = "none"
        elif sv[0] < leader[0]:
            sev = "major_drift"
            behind = f"{leader[0] - sv[0]} major"
            drifted_count += 1
        elif sv[1] < leader[1]:
            sev = "minor_drift"
            behind = f"{leader[1] - sv[1]} minor"
            drifted_count += 1
        else:
            sev = "patch_drift"
            behind = f"{leader[2] - sv[2]} patch"
            drifted_count += 1
        entries.append(
            {
                "sdk": lang,
                "version": raw,
                "release_date": norm[lang]["release_date"],
                "severity": sev,
                "behind_by": behind,
            }
        )

    return {
        "leading_version": leader_str,
        "drifted_count": drifted_count,
        "invalid_semver_sdks": invalid_langs,
        "aligned": drifted_count == 0 and not invalid_langs,
        "sdks": entries,
    }


def extract_deprecations(sdks: dict[str, Any]) -> dict[str, Any]:
    """Collect deprecations across SDKs and detect uneven deprecation rollout."""
    norm = _normalize_sdks(sdks)
    all_langs = sorted(norm.keys())
    by_feature: dict[str, dict[str, dict[str, str]]] = {}

    for lang, info in norm.items():
        for dep in info["deprecated"]:
            by_feature.setdefault(dep["feature"], {})[lang] = {
                "sunset": dep["sunset"],
                "replacement": dep["replacement"],
            }

    items: list[dict[str, Any]] = []
    inconsistent: list[str] = []
    for feat in sorted(by_feature.keys()):
        marked = sorted(by_feature[feat].keys())
        unmarked_with_feat = [
            lg for lg in all_langs if lg not in marked and feat in norm[lg]["features"]
        ]
        if unmarked_with_feat:
            inconsistent.append(feat)
        items.append(
            {
                "feature": feat,
                "deprecated_in": marked,
                "missing_notice_in": unmarked_with_feat,
                "details": by_feature[feat],
            }
        )

    return {
        "deprecation_count": len(items),
        "inconsistent_features": inconsistent,
        "deprecations": items,
    }


def render_parity_report(
    sdks: dict[str, Any],
    baseline_features: list[str] | None = None,
    title: str = "SDK Release Parity Report",
) -> dict[str, Any]:
    """Build a Markdown report combining feature matrix, drift, and deprecations."""
    norm = _normalize_sdks(sdks)
    parity = audit_sdk_parity(sdks, baseline_features=baseline_features)
    drift = detect_version_drift(sdks)
    deps = extract_deprecations(sdks)
    langs = sorted(norm.keys())

    lines = [
        f"# {title}",
        "",
        f"- **Leading Version:** `{drift['leading_version']}` | **SDKs:** {len(langs)} | **Parity Gaps:** {parity['gap_count']} | **Deprecations:** {deps['deprecation_count']}",
        "",
        "## Version Alignment",
        "",
        "| SDK | Version | Status | Behind |",
        "| --- | :---: | :---: | --- |",
    ]
    for row in drift["sdks"]:
        lines.append(f"| {row['sdk']} | `{row['version']}` | {row['severity']} | {row['behind_by']} |")

    lines.extend(["", "## Feature Matrix", ""])
    head = "| Feature | " + " | ".join(langs) + " |"
    sep = "| --- | " + " | ".join(":---:" for _ in langs) + " |"
    lines.extend([head, sep])
    for feat in parity["baseline_features"]:
        marks = ["YES" if feat in norm[lg]["features"] else "NO" for lg in langs]
        lines.append(f"| `{feat}` | " + " | ".join(marks) + " |")

    if deps["deprecations"]:
        lines.extend(["", "## Deprecations", ""])
        for d in deps["deprecations"]:
            miss = f" (unmarked in: {', '.join(d['missing_notice_in'])})" if d["missing_notice_in"] else ""
            lines.append(f"- `{d['feature']}` deprecated in {', '.join(d['deprecated_in'])}{miss}")

    return {
        "markdown": "\n".join(lines) + "\n",
        "fully_aligned": parity["fully_aligned"] and drift["aligned"],
        "gap_count": parity["gap_count"],
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations."""
    args = arguments or {}
    if name == "audit_sdk_parity":
        return audit_sdk_parity(args.get("sdks"), baseline_features=args.get("baseline_features"))
    if name == "detect_version_drift":
        return detect_version_drift(args.get("sdks"))
    if name == "extract_deprecations":
        return extract_deprecations(args.get("sdks"))
    if name == "render_parity_report":
        return render_parity_report(
            args.get("sdks"),
            baseline_features=args.get("baseline_features"),
            title=str(args.get("title", "SDK Release Parity Report")),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Multi-language SDK parity auditor CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specs as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments payload")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps(TOOL_SPEC, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Specify --list-tools or --tool <name>")
    payload = json.loads(ns.args)
    print(json.dumps(handle_tool_call(ns.tool, payload), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
