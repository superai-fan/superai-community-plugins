"""Multi-file Markdown cross-reference, case-sensitivity, and orphan-asset auditor."""

from __future__ import annotations

import argparse
from collections import defaultdict
import json
import posixpath
import re
import sys
from typing import Any

PLUGIN_ID = "superai-doc-broken-ref"

_FENCE_PAT = r"^\s*(```+|~~~+)"
_LINK_PAT = r"(!?)\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)"
_EXTERNAL_PREFIXES = ("http://", "https://", "mailto:", "tel:", "data:", "javascript:")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_doc_tree_refs",
        "description": "Audit relative Markdown links and image paths for broken refs, case drift, and orphan assets.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "docs": {"type": "object"},
                "assets": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["docs"],
        },
    },
    {
        "name": "find_orphan_assets",
        "description": "Return asset paths from an inventory that are never referenced by any Markdown doc.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "docs": {"type": "object"},
                "assets": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["docs", "assets"],
        },
    },
    {
        "name": "build_ref_graph",
        "description": "Build directed reference edges and inbound/outbound counts across a doc tree.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "docs": {"type": "object"},
                "assets": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["docs"],
        },
    },
    {
        "name": "render_broken_ref_report",
        "description": "Render a Markdown QA report listing broken links, case mismatches, and orphan assets.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "docs": {"type": "object"},
                "assets": {"type": "array", "items": {"type": "string"}},
                "title": {"type": "string"},
            },
            "required": ["docs"],
        },
    },
]


def _norm_posix(path: str) -> str:
    cleaned = path.replace("\\", "/").strip()
    if cleaned.startswith("./"):
        cleaned = cleaned[2:]
    return posixpath.normpath(cleaned).lstrip("/")


def _extract_links(doc_path: str, markdown: str) -> list[dict[str, Any]]:
    refs: list[dict[str, Any]] = []
    in_fence = False
    fence_char = ""
    fence_len = 0
    doc_dir = posixpath.dirname(_norm_posix(doc_path))

    for line_no, line in enumerate(markdown.splitlines(), start=1):
        fm = re.match(_FENCE_PAT, line)
        if fm:
            mk = fm.group(1)
            if not in_fence:
                in_fence, fence_char, fence_len = True, mk[0], len(mk)
            elif mk[0] == fence_char and len(mk) >= fence_len:
                in_fence = False
            continue
        if in_fence:
            continue
        clean_line = re.sub(r"`+[^`]*`+", " ", line)
        for m in re.finditer(_LINK_PAT, clean_line):
            is_img = bool(m.group(1))
            raw_target = m.group(2).strip()
            if not raw_target or raw_target.startswith("#"):
                continue
            if raw_target.lower().startswith(_EXTERNAL_PREFIXES):
                continue
            target_no_frag = raw_target.split("#", 1)[0].split("?", 1)[0]
            if not target_no_frag:
                continue
            if target_no_frag.startswith("/"):
                resolved = _norm_posix(target_no_frag)
            else:
                joined = posixpath.join(doc_dir, target_no_frag) if doc_dir else target_no_frag
                resolved = posixpath.normpath(joined)
            refs.append(
                {
                    "source": _norm_posix(doc_path),
                    "line": line_no,
                    "is_image": is_img,
                    "raw_target": raw_target,
                    "resolved": resolved,
                }
            )
    return refs


def audit_doc_tree_refs(
    docs: dict[str, str],
    assets: list[str] | None = None,
) -> dict[str, Any]:
    """Check relative refs across docs and assets for broken paths, case drift, and orphans."""
    if not isinstance(docs, dict) or not docs:
        raise ValueError("docs must be a non-empty dict")
    norm_docs = {_norm_posix(k): str(v) for k, v in docs.items()}
    norm_assets = sorted({_norm_posix(a) for a in (assets or []) if str(a).strip()})
    known_exact = set(norm_docs.keys()) | set(norm_assets)
    known_lower = {p.lower(): p for p in known_exact}

    issues: list[dict[str, Any]] = []
    referenced_assets: set[str] = set()
    total_refs = 0

    for doc_path, content in sorted(norm_docs.items()):
        for ref in _extract_links(doc_path, content):
            total_refs += 1
            res = ref["resolved"]
            if res in known_exact:
                if res in norm_assets:
                    referenced_assets.add(res)
                continue
            if res.lower() in known_lower:
                actual = known_lower[res.lower()]
                if actual in norm_assets:
                    referenced_assets.add(actual)
                issues.append(
                    {
                        "source": doc_path,
                        "line": ref["line"],
                        "severity": "error",
                        "code": "case_mismatch",
                        "target": ref["raw_target"],
                        "message": f"Case mismatch: '{res}' vs actual '{actual}'",
                    }
                )
            else:
                issues.append(
                    {
                        "source": doc_path,
                        "line": ref["line"],
                        "severity": "error",
                        "code": "broken_ref",
                        "target": ref["raw_target"],
                        "message": f"Target '{res}' not found in docs or assets",
                    }
                )

    orphans = sorted(set(norm_assets) - referenced_assets)
    for orp in orphans:
        issues.append(
            {
                "source": orp,
                "line": 0,
                "severity": "warning",
                "code": "orphan_asset",
                "target": orp,
                "message": f"Asset '{orp}' is never referenced by any doc",
            }
        )

    errors = sum(1 for i in issues if i["severity"] == "error")
    return {
        "valid": errors == 0,
        "doc_count": len(norm_docs),
        "asset_count": len(norm_assets),
        "ref_count": total_refs,
        "broken_count": sum(1 for i in issues if i["code"] == "broken_ref"),
        "case_mismatch_count": sum(1 for i in issues if i["code"] == "case_mismatch"),
        "orphan_assets": orphans,
        "error_count": errors,
        "warning_count": len(issues) - errors,
        "issues": issues,
    }


def find_orphan_assets(docs: dict[str, str], assets: list[str]) -> dict[str, Any]:
    """List declared asset paths not referenced by any document."""
    if not isinstance(assets, list):
        raise ValueError("assets must be a list")
    res = audit_doc_tree_refs(docs, assets=assets)
    return {
        "asset_count": res["asset_count"],
        "orphan_count": len(res["orphan_assets"]),
        "orphan_assets": res["orphan_assets"],
    }


def build_ref_graph(docs: dict[str, str], assets: list[str] | None = None) -> dict[str, Any]:
    """Build directed reference edges and inbound/outbound counts."""
    if not isinstance(docs, dict) or not docs:
        raise ValueError("docs must be a non-empty dict")
    norm_docs = {_norm_posix(k): str(v) for k, v in docs.items()}
    norm_assets = {_norm_posix(a) for a in (assets or []) if str(a).strip()}
    known = set(norm_docs.keys()) | norm_assets

    edges: list[dict[str, str]] = []
    inbound: dict[str, int] = defaultdict(int)
    outbound: dict[str, int] = defaultdict(int)
    for doc_path, content in sorted(norm_docs.items()):
        for ref in _extract_links(doc_path, content):
            tgt = ref["resolved"]
            kind = "image" if ref["is_image"] else "link"
            edges.append({"source": doc_path, "target": tgt, "kind": kind, "valid": "yes" if tgt in known else "no"})
            outbound[doc_path] += 1
            if tgt in known:
                inbound[tgt] += 1

    return {
        "node_count": len(known),
        "edge_count": len(edges),
        "edges": edges,
        "inbound_counts": dict(inbound),
        "outbound_counts": dict(outbound),
    }


def render_broken_ref_report(
    docs: dict[str, str],
    assets: list[str] | None = None,
    title: str = "Doc Cross-Ref & Asset Audit",
) -> dict[str, Any]:
    """Emit a Markdown QA report summarizing broken refs, case drift, and orphans."""
    res = audit_doc_tree_refs(docs, assets=assets)
    status = "PASS" if res["valid"] else "FAIL"
    lines = [
        f"# {title}",
        "",
        f"- **Status:** {status} | **Docs:** {res['doc_count']} | **Assets:** {res['asset_count']} | "
        f"**Broken:** {res['broken_count']} | **Case Mismatches:** {res['case_mismatch_count']} | **Orphans:** {len(res['orphan_assets'])}",
    ]
    if res["issues"]:
        lines.extend(["", "| Source | Line | Severity | Code | Message |", "| --- | ---: | :---: | --- | --- |"])
        for iss in res["issues"]:
            ln = str(iss["line"]) if iss["line"] else "-"
            lines.append(f"| `{iss['source']}` | {ln} | {iss['severity']} | `{iss['code']}` | {iss['message']} |")
    return {"valid": res["valid"], "markdown": "\n".join(lines) + "\n"}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations."""
    args = arguments or {}
    if name == "audit_doc_tree_refs":
        return audit_doc_tree_refs(args.get("docs", {}), assets=args.get("assets"))
    if name == "find_orphan_assets":
        return find_orphan_assets(args.get("docs", {}), assets=args.get("assets", []))
    if name == "build_ref_graph":
        return build_ref_graph(args.get("docs", {}), assets=args.get("assets"))
    if name == "render_broken_ref_report":
        return render_broken_ref_report(
            args.get("docs", {}),
            assets=args.get("assets"),
            title=str(args.get("title", "Doc Cross-Ref & Asset Audit")),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Multi-file doc broken-ref & orphan auditor CLI")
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
