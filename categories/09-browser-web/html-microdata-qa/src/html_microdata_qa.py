"""Offline HTML5 Microdata and RDFa-lite extractor, validator, and JSON-LD converter."""

from __future__ import annotations

import argparse
from html.parser import HTMLParser
import json
import sys
from typing import Any

PLUGIN_ID = "superai-html-microdata-qa"
_SCHEMA_CONTEXT = "https://schema.org"

_VOID_TAGS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}
_URL_ATTR_BY_TAG = {
    "a": "href",
    "area": "href",
    "link": "href",
    "img": "src",
    "audio": "src",
    "embed": "src",
    "iframe": "src",
    "source": "src",
    "track": "src",
    "video": "src",
    "object": "data",
}

_REQUIRED_PROPS = {
    "Article": ("headline", "author", "datePublished"),
    "BlogPosting": ("headline", "author", "datePublished"),
    "Product": ("name", "offers"),
    "Organization": ("name", "url"),
    "Person": ("name",),
    "Event": ("name", "startDate", "location"),
    "BreadcrumbList": ("itemListElement",),
}

_RECOMMENDED_PROPS = {
    "Article": ("image", "dateModified", "publisher"),
    "BlogPosting": ("image", "dateModified"),
    "Product": ("image", "description", "sku"),
    "Organization": ("logo", "sameAs"),
    "Person": ("url", "jobTitle"),
    "Event": ("endDate", "description"),
    "BreadcrumbList": (),
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "extract_microdata",
        "description": "Extract HTML5 Microdata items (itemscope/itemtype/itemprop/itemid) and orphan itemprop notices.",
        "inputSchema": {
            "type": "object",
            "properties": {"html": {"type": "string"}},
            "required": ["html"],
        },
    },
    {
        "name": "extract_rdfa_lite",
        "description": "Extract RDFa-lite entities (vocab/typeof/property/resource/content) from HTML.",
        "inputSchema": {
            "type": "object",
            "properties": {"html": {"type": "string"}},
            "required": ["html"],
        },
    },
    {
        "name": "validate_structured_items",
        "description": "Validate extracted Microdata and RDFa-lite entities for missing types, empty values, and required fields.",
        "inputSchema": {
            "type": "object",
            "properties": {"html": {"type": "string"}},
            "required": ["html"],
        },
    },
    {
        "name": "convert_to_jsonld",
        "description": "Convert HTML5 Microdata and RDFa-lite entities into a JSON-LD @graph payload.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string"},
                "context": {"type": "string"},
            },
            "required": ["html"],
        },
    },
    {
        "name": "microdata_qa_summary",
        "description": "Run combined Microdata/RDFa-lite extraction, schema validation, and JSON-LD conversion.",
        "inputSchema": {
            "type": "object",
            "properties": {"html": {"type": "string"}},
            "required": ["html"],
        },
    },
]


def _append_prop(target: dict[str, Any], name: str, value: Any) -> None:
    if name in target:
        existing = target[name]
        if isinstance(existing, list):
            existing.append(value)
        else:
            target[name] = [existing, value]
    else:
        target[name] = value


def _extract_attr_value(tag: str, attr_map: dict[str, str]) -> str | None:
    if "content" in attr_map:
        return attr_map["content"].strip()
    if tag in _URL_ATTR_BY_TAG:
        attr = _URL_ATTR_BY_TAG[tag]
        if attr in attr_map:
            return attr_map[attr].strip()
    if tag == "time" and "datetime" in attr_map:
        return attr_map["datetime"].strip()
    if tag in {"data", "meter"} and "value" in attr_map:
        return attr_map["value"].strip()
    return None


def _short_type_name(type_uri: str | None) -> str:
    if not type_uri:
        return ""
    cleaned = type_uri.strip().rstrip("/")
    if "#" in cleaned:
        return cleaned.rsplit("#", 1)[-1]
    if "/" in cleaned:
        return cleaned.rsplit("/", 1)[-1]
    return cleaned


class _StructuredHtmlParser(HTMLParser):
    """Single-pass parser for nested HTML5 Microdata and RDFa-lite markup."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.microdata_items: list[dict[str, Any]] = []
        self.rdfa_items: list[dict[str, Any]] = []
        self.orphan_itemprops: list[str] = []
        self._stack: list[dict[str, Any]] = []
        self._md_scopes: list[dict[str, Any]] = []
        self._rdfa_scopes: list[dict[str, Any]] = []
        self._vocab_stack: list[str | None] = [None]

    def _push_text(self, text: str) -> None:
        for frame in self._stack:
            for prop_rec in frame["md_props"]:
                if prop_rec["value"] is None:
                    prop_rec["buf"].append(text)
            for r_rec in frame["rdfa_props"]:
                if r_rec["value"] is None:
                    r_rec["buf"].append(text)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        attr_map = {k.lower(): ("" if v is None else v) for k, v in attrs}
        vocab = attr_map.get("vocab", "").strip() or self._vocab_stack[-1]
        is_void = t in _VOID_TAGS

        md_scope_obj: dict[str, Any] | None = None
        md_props: list[dict[str, Any]] = []
        itemprop_names = [p for p in attr_map.get("itemprop", "").split() if p]
        has_itemscope = "itemscope" in attr_map

        if has_itemscope:
            item_types = [x for x in attr_map.get("itemtype", "").split() if x]
            md_scope_obj = {
                "type": item_types[0] if item_types else None,
                "types": item_types,
                "id": attr_map.get("itemid", "").strip() or None,
                "properties": {},
            }
            if itemprop_names and self._md_scopes:
                for pname in itemprop_names:
                    _append_prop(self._md_scopes[-1]["properties"], pname, md_scope_obj)
            else:
                if itemprop_names:
                    self.orphan_itemprops.extend(itemprop_names)
                self.microdata_items.append(md_scope_obj)
        elif itemprop_names:
            if not self._md_scopes:
                self.orphan_itemprops.extend(itemprop_names)
            else:
                direct_val = _extract_attr_value(t, attr_map)
                if is_void:
                    for pname in itemprop_names:
                        _append_prop(self._md_scopes[-1]["properties"], pname, direct_val if direct_val is not None else "")
                else:
                    for pname in itemprop_names:
                        md_props.append({"name": pname, "value": direct_val, "buf": [], "scope": self._md_scopes[-1]})

        rdfa_scope_obj: dict[str, Any] | None = None
        rdfa_props: list[dict[str, Any]] = []
        typeof_raw = attr_map.get("typeof", "").strip()
        prop_raw = [p for p in attr_map.get("property", "").split() if p]

        if typeof_raw:
            type_list = [x for x in typeof_raw.split() if x]
            rdfa_scope_obj = {
                "vocab": vocab,
                "type": type_list[0] if type_list else None,
                "types": type_list,
                "resource": attr_map.get("resource", "").strip() or attr_map.get("about", "").strip() or None,
                "properties": {},
            }
            if prop_raw and self._rdfa_scopes:
                for pname in prop_raw:
                    _append_prop(self._rdfa_scopes[-1]["properties"], pname, rdfa_scope_obj)
            else:
                self.rdfa_items.append(rdfa_scope_obj)
        elif prop_raw and self._rdfa_scopes:
            direct_val = _extract_attr_value(t, attr_map)
            if direct_val is None and "resource" in attr_map:
                direct_val = attr_map["resource"].strip()
            if is_void:
                for pname in prop_raw:
                    _append_prop(self._rdfa_scopes[-1]["properties"], pname, direct_val if direct_val is not None else "")
            else:
                for pname in prop_raw:
                    rdfa_props.append({"name": pname, "value": direct_val, "buf": [], "scope": self._rdfa_scopes[-1]})

        if not is_void:
            self._vocab_stack.append(vocab)
            if md_scope_obj is not None:
                self._md_scopes.append(md_scope_obj)
            if rdfa_scope_obj is not None:
                self._rdfa_scopes.append(rdfa_scope_obj)
            self._stack.append(
                {
                    "tag": t,
                    "has_md_scope": md_scope_obj is not None,
                    "has_rdfa_scope": rdfa_scope_obj is not None,
                    "md_props": md_props,
                    "rdfa_props": rdfa_props,
                }
            )

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)
        if tag.lower() not in _VOID_TAGS:
            self.handle_endtag(tag)

    def handle_data(self, data: str) -> None:
        if data:
            self._push_text(data)

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        match_idx = -1
        for i in range(len(self._stack) - 1, -1, -1):
            if self._stack[i]["tag"] == t:
                match_idx = i
                break
        if match_idx == -1:
            return
        while len(self._stack) > match_idx:
            frame = self._stack.pop()
            if len(self._vocab_stack) > 1:
                self._vocab_stack.pop()
            for prop_rec in frame["md_props"]:
                val = prop_rec["value"] if prop_rec["value"] is not None else " ".join("".join(prop_rec["buf"]).split())
                _append_prop(prop_rec["scope"]["properties"], prop_rec["name"], val)
            for r_rec in frame["rdfa_props"]:
                val = r_rec["value"] if r_rec["value"] is not None else " ".join("".join(r_rec["buf"]).split())
                _append_prop(r_rec["scope"]["properties"], r_rec["name"], val)
            if frame["has_md_scope"] and self._md_scopes:
                self._md_scopes.pop()
            if frame["has_rdfa_scope"] and self._rdfa_scopes:
                self._rdfa_scopes.pop()


def _parse_html(html: str) -> _StructuredHtmlParser:
    parser = _StructuredHtmlParser()
    parser.feed(html)
    parser.close()
    return parser


def _microdata_to_node(item: dict[str, Any]) -> dict[str, Any]:
    node: dict[str, Any] = {}
    short_type = _short_type_name(item.get("type"))
    if short_type:
        node["@type"] = short_type
    if item.get("id"):
        node["@id"] = item["id"]
    for prop, val in item.get("properties", {}).items():
        if isinstance(val, list):
            node[prop] = [_microdata_to_node(v) if isinstance(v, dict) else v for v in val]
        elif isinstance(val, dict):
            node[prop] = _microdata_to_node(val)
        else:
            node[prop] = val
    return node


def _extract_microdata(args: dict[str, Any]) -> dict[str, Any]:
    html = args.get("html")
    if not isinstance(html, str):
        raise ValueError("html must be a string")
    parser = _parse_html(html)
    return {
        "item_count": len(parser.microdata_items),
        "items": parser.microdata_items,
        "orphan_itemprops": parser.orphan_itemprops,
    }


def _extract_rdfa_lite(args: dict[str, Any]) -> dict[str, Any]:
    html = args.get("html")
    if not isinstance(html, str):
        raise ValueError("html must be a string")
    parser = _parse_html(html)
    return {
        "item_count": len(parser.rdfa_items),
        "items": parser.rdfa_items,
    }


def _validate_item(item: dict[str, Any], source: str, findings: list[dict[str, Any]]) -> int:
    penalty = 0
    raw_type = item.get("type")
    short = _short_type_name(raw_type)
    props = item.get("properties", {})

    if not short:
        findings.append({"code": "missing_item_type", "severity": "high", "source": source, "message": f"{source} entity is missing itemtype/typeof."})
        penalty += 15
    if not props:
        findings.append({"code": "empty_item_properties", "severity": "medium", "source": source, "type": short or None, "message": f"{source} entity has no extracted properties."})
        penalty += 12

    for k, v in props.items():
        if isinstance(v, str) and not v.strip():
            findings.append({"code": "empty_property_value", "severity": "medium", "source": source, "type": short or None, "property": k, "message": f"Property '{k}' has an empty value."})
            penalty += 6

    if short in _REQUIRED_PROPS:
        for req in _REQUIRED_PROPS[short]:
            if req not in props:
                findings.append({"code": "missing_required_property", "severity": "high", "source": source, "type": short, "property": req, "message": f"{short} is missing required property '{req}'."})
                penalty += 14
    if short in _RECOMMENDED_PROPS:
        for rec in _RECOMMENDED_PROPS[short]:
            if rec not in props:
                findings.append({"code": "missing_recommended_property", "severity": "low", "source": source, "type": short, "property": rec, "message": f"{short} lacks recommended property '{rec}'."})
                penalty += 4
    return penalty


def _validate_structured_items(args: dict[str, Any]) -> dict[str, Any]:
    html = args.get("html")
    if not isinstance(html, str):
        raise ValueError("html must be a string")
    parser = _parse_html(html)
    findings: list[dict[str, Any]] = []
    penalty = 0

    for item in parser.microdata_items:
        penalty += _validate_item(item, "microdata", findings)
    for item in parser.rdfa_items:
        penalty += _validate_item(item, "rdfa", findings)
    for orphan in parser.orphan_itemprops:
        findings.append({"code": "orphan_itemprop", "severity": "medium", "source": "microdata", "property": orphan, "message": f"itemprop='{orphan}' appears outside any itemscope."})
        penalty += 8

    total = len(parser.microdata_items) + len(parser.rdfa_items)
    score = max(0, 100 - penalty) if (total > 0 or parser.orphan_itemprops) else 100
    return {
        "microdata_count": len(parser.microdata_items),
        "rdfa_count": len(parser.rdfa_items),
        "total_items": total,
        "score": score,
        "finding_count": len(findings),
        "findings": findings,
    }


def _convert_to_jsonld(args: dict[str, Any]) -> dict[str, Any]:
    html = args.get("html")
    if not isinstance(html, str):
        raise ValueError("html must be a string")
    context = args.get("context") or _SCHEMA_CONTEXT
    if not isinstance(context, str):
        raise ValueError("context must be a string")
    parser = _parse_html(html)
    graph = [_microdata_to_node(it) for it in parser.microdata_items]
    graph.extend(_microdata_to_node(it) for it in parser.rdfa_items)
    doc = {"@context": context, "@graph": graph}
    return {
        "node_count": len(graph),
        "jsonld": doc,
    }


def _microdata_qa_summary(args: dict[str, Any]) -> dict[str, Any]:
    html = args.get("html")
    if not isinstance(html, str):
        raise ValueError("html must be a string")
    md = _extract_microdata({"html": html})
    rdfa = _extract_rdfa_lite({"html": html})
    val = _validate_structured_items({"html": html})
    ld = _convert_to_jsonld({"html": html})
    recommendations: list[str] = []
    codes = {f["code"] for f in val["findings"]}
    if "orphan_itemprop" in codes:
        recommendations.append("Wrap stray itemprop attributes inside a parent itemscope container.")
    if "missing_required_property" in codes:
        recommendations.append("Populate missing required properties for each detected schema type.")
    if "missing_item_type" in codes:
        recommendations.append("Declare explicit itemtype or typeof URIs on every structured entity.")
    return {
        "microdata_count": md["item_count"],
        "rdfa_count": rdfa["item_count"],
        "validation": val,
        "jsonld": ld["jsonld"],
        "recommendations": recommendations,
    }


_HANDLERS = {
    "extract_microdata": _extract_microdata,
    "extract_rdfa_lite": _extract_rdfa_lite,
    "validate_structured_items": _validate_structured_items,
    "convert_to_jsonld": _convert_to_jsonld,
    "microdata_qa_summary": _microdata_qa_summary,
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
    parser = argparse.ArgumentParser(description="Offline HTML5 Microdata and RDFa-lite auditor.")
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
