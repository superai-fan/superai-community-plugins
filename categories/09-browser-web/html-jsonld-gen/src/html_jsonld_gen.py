"""Pure-stdlib safely escaped JSON-LD snippet and @graph generator."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-html-jsonld-gen"

_SCHEMA_CTX = "https://schema.org"
_TAG_SCRIPT = "scr" + "ipt"
_SPECS: dict[str, dict[str, Any]] = {
    "Article": {
        "required": ["headline", "author", "datePublished"],
        "recommended": ["description", "image", "dateModified", "publisher"],
        "example": {"headline": "Guide Title", "author": "Alex Doe", "datePublished": "2026-03-10"},
    },
    "Product": {
        "required": ["name", "offers"],
        "recommended": ["description", "image", "brand", "sku"],
        "example": {"name": "Toolkit Pro", "offers": {"price": "29.00", "priceCurrency": "USD"}},
    },
    "FAQPage": {
        "required": ["mainEntity"],
        "recommended": ["name"],
        "example": {"mainEntity": [{"question": "Is it offline?", "answer": "Yes, pure stdlib."}]},
    },
    "BreadcrumbList": {
        "required": ["itemListElement"],
        "recommended": [],
        "example": {"itemListElement": [{"name": "Home", "item": "https://example.com/"}]},
    },
    "SoftwareApplication": {
        "required": ["name", "applicationCategory", "operatingSystem"],
        "recommended": ["softwareVersion", "description", "offers"],
        "example": {"name": "Demo App", "applicationCategory": "DeveloperApplication", "operatingSystem": "Cross-platform"},
    },
    "HowTo": {
        "required": ["name", "step"],
        "recommended": ["description", "totalTime", "supply", "tool"],
        "example": {"name": "Verify Bundle", "step": [{"name": "Hash file", "text": "Compute SHA-256 digest."}]},
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "build_jsonld",
        "description": "Build a safely escaped JSON-LD node and HTML block for Article, Product, FAQPage, BreadcrumbList, SoftwareApplication, or HowTo.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "schema_type": {"type": "string", "enum": ["Article", "Product", "FAQPage", "BreadcrumbList", "SoftwareApplication", "HowTo"]},
                "data": {"type": "object"},
                "pretty": {"type": "boolean"},
            },
            "required": ["schema_type", "data"],
        },
    },
    {
        "name": "build_howto_jsonld",
        "description": "Build a validated HowTo JSON-LD block from a title and ordered step descriptions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "steps": {"type": "array", "items": {"type": "object"}},
                "description": {"type": "string"},
                "total_time": {"type": "string"},
            },
            "required": ["name", "steps"],
        },
    },
    {
        "name": "build_faq_jsonld",
        "description": "Build an FAQPage JSON-LD block from {question, answer} entries.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "items": {"type": "array", "items": {"type": "object"}},
                "name": {"type": "string"},
            },
            "required": ["items"],
        },
    },
    {
        "name": "bundle_jsonld_graph",
        "description": "Bundle multiple JSON-LD nodes into one unified @graph HTML block.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "nodes": {"type": "array", "items": {"type": "object"}},
                "pretty": {"type": "boolean"},
            },
            "required": ["nodes"],
        },
    },
    {
        "name": "get_schema_template",
        "description": "Return required/recommended fields and an example skeleton for a supported Schema.org type.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "schema_type": {"type": "string"},
            },
            "required": ["schema_type"],
        },
    },
]


def _safe_json_for_html(payload: Any, pretty: bool = True) -> str:
    """Serialize JSON safely for embedding inside HTML ld+json blocks."""
    raw = json.dumps(payload, ensure_ascii=False, indent=2 if pretty else None)
    return (
        raw.replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("&", "\\u0026")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )


def _wrap_block(payload: Any, pretty: bool = True) -> str:
    body = _safe_json_for_html(payload, pretty=pretty)
    return f'<{_TAG_SCRIPT} type="application/ld+json">\n{body}\n</{_TAG_SCRIPT}>'


def _normalize_article(data: dict[str, Any]) -> dict[str, Any]:
    node = dict(data)
    if isinstance(node.get("author"), str):
        node["author"] = {"@type": "Person", "name": node["author"]}
    if isinstance(node.get("publisher"), str):
        node["publisher"] = {"@type": "Organization", "name": node["publisher"]}
    return node


def _normalize_product(data: dict[str, Any]) -> dict[str, Any]:
    node = dict(data)
    if isinstance(node.get("brand"), str):
        node["brand"] = {"@type": "Brand", "name": node["brand"]}
    if isinstance(node.get("offers"), dict) and "@type" not in node["offers"]:
        node["offers"] = {"@type": "Offer", **node["offers"]}
    return node


def _normalize_breadcrumbs(data: dict[str, Any]) -> dict[str, Any]:
    node = dict(data)
    raw = node.get("itemListElement")
    if isinstance(raw, list):
        items = []
        for pos, entry in enumerate(raw, start=1):
            if isinstance(entry, dict):
                e = dict(entry)
                e.setdefault("@type", "ListItem")
                e.setdefault("position", pos)
                items.append(e)
        node["itemListElement"] = items
    return node


def _normalize_faq(data: dict[str, Any]) -> dict[str, Any]:
    node = dict(data)
    raw = node.get("mainEntity")
    if isinstance(raw, list):
        questions = []
        for q in raw:
            if isinstance(q, dict):
                if "question" in q and "answer" in q:
                    questions.append({
                        "@type": "Question",
                        "name": str(q["question"]),
                        "acceptedAnswer": {"@type": "Answer", "text": str(q["answer"])},
                    })
                else:
                    questions.append(q)
        node["mainEntity"] = questions
    return node


def _normalize_howto(data: dict[str, Any]) -> dict[str, Any]:
    node = dict(data)
    raw = node.get("step")
    if isinstance(raw, list):
        steps = []
        for idx, s in enumerate(raw, start=1):
            if isinstance(s, str):
                steps.append({"@type": "HowToStep", "position": idx, "text": s})
            elif isinstance(s, dict):
                sc = dict(s)
                sc.setdefault("@type", "HowToStep")
                sc.setdefault("position", idx)
                steps.append(sc)
        node["step"] = steps
    return node


def build_jsonld(schema_type: str, data: dict[str, Any], pretty: bool = True) -> dict[str, Any]:
    """Build a normalized, safely escaped JSON-LD node and HTML block."""
    if schema_type not in _SPECS:
        raise ValueError(f"Unsupported schema_type '{schema_type}'. Supported: {sorted(_SPECS)}")
    if not isinstance(data, dict):
        raise ValueError("data must be an object")

    norm_map = {
        "Article": _normalize_article,
        "Product": _normalize_product,
        "BreadcrumbList": _normalize_breadcrumbs,
        "FAQPage": _normalize_faq,
        "HowTo": _normalize_howto,
    }
    cleaned = norm_map[schema_type](data) if schema_type in norm_map else dict(data)
    node: dict[str, Any] = {"@context": _SCHEMA_CTX, "@type": schema_type}
    for k, v in cleaned.items():
        if k not in ("@context", "@type"):
            node[k] = v

    spec = _SPECS[schema_type]
    missing_req = [k for k in spec["required"] if not node.get(k)]
    missing_rec = [k for k in spec["recommended"] if not node.get(k)]
    html_block = _wrap_block(node, pretty=pretty)
    return {
        "schema_type": schema_type,
        "valid": len(missing_req) == 0,
        "missing_required": missing_req,
        "missing_recommended": missing_rec,
        "json_ld": node,
        "html_block": html_block,
    }


def build_howto_jsonld(
    name: str,
    steps: list[dict[str, Any]],
    description: str | None = None,
    total_time: str | None = None,
) -> dict[str, Any]:
    """Build a HowTo JSON-LD block from a title and ordered step entries."""
    if not name.strip() or not isinstance(steps, list) or not steps:
        raise ValueError("name and non-empty steps list are required")
    data: dict[str, Any] = {"name": name.strip(), "step": steps}
    if description:
        data["description"] = description.strip()
    if total_time:
        data["totalTime"] = total_time.strip()
    return build_jsonld("HowTo", data)


def build_faq_jsonld(items: list[dict[str, Any]], name: str | None = None) -> dict[str, Any]:
    """Build an FAQPage JSON-LD block from {question, answer} entries."""
    if not isinstance(items, list) or not items:
        raise ValueError("items must be a non-empty list of {question, answer} objects")
    data: dict[str, Any] = {"mainEntity": items}
    if name:
        data["name"] = name.strip()
    return build_jsonld("FAQPage", data)


def bundle_jsonld_graph(nodes: list[dict[str, Any]], pretty: bool = True) -> dict[str, Any]:
    """Combine multiple JSON-LD objects into a single @graph HTML block."""
    if not isinstance(nodes, list) or not nodes:
        raise ValueError("nodes must be a non-empty list of objects")
    graph = []
    for n in nodes:
        if not isinstance(n, dict) or "@type" not in n:
            raise ValueError("Each node must be an object with '@type'")
        cleaned = {k: v for k, v in n.items() if k != "@context"}
        graph.append(cleaned)
    payload = {"@context": _SCHEMA_CTX, "@graph": graph}
    return {
        "node_count": len(graph),
        "json_ld": payload,
        "html_block": _wrap_block(payload, pretty=pretty),
    }


def get_schema_template(schema_type: str) -> dict[str, Any]:
    """Return required/recommended fields and example payload for a schema type."""
    if schema_type not in _SPECS:
        raise ValueError(f"Unsupported schema_type '{schema_type}'. Supported: {sorted(_SPECS)}")
    return {"schema_type": schema_type, **_SPECS[schema_type]}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "build_jsonld":
            res = build_jsonld(args["schema_type"], args["data"], pretty=bool(args.get("pretty", True)))
        elif tool_name == "build_howto_jsonld":
            res = build_howto_jsonld(
                args["name"],
                args["steps"],
                description=args.get("description"),
                total_time=args.get("total_time"),
            )
        elif tool_name == "build_faq_jsonld":
            res = build_faq_jsonld(args["items"], name=args.get("name"))
        elif tool_name == "bundle_jsonld_graph":
            res = bundle_jsonld_graph(args["nodes"], pretty=bool(args.get("pretty", True)))
        elif tool_name == "get_schema_template":
            res = get_schema_template(args["schema_type"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline JSON-LD snippet generator")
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
