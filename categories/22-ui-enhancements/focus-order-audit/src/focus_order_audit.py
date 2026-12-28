"""Pure-stdlib DOM tab-order reconstructor, keyboard focus trap auditor, and SVG focus-map renderer."""

from __future__ import annotations

import argparse
import html
from html.parser import HTMLParser
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-focus-order-audit"

_VOID_TAGS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}
_INTERACTIVE_ROLES = {"button", "link", "checkbox", "radio", "switch", "tab", "menuitem", "option", "combobox", "slider"}
_LANDMARK_ROLES = {"banner", "navigation", "main", "contentinfo", "complementary", "search"}
_LANDMARK_TAGS = {"header", "nav", "main", "footer", "aside"}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "extract_tab_sequence",
        "description": "Reconstruct exact browser Tab traversal order from HTML markup.",
        "inputSchema": {
            "type": "object",
            "properties": {"html": {"type": "string"}},
            "required": ["html"],
        },
    },
    {
        "name": "audit_focus_traps",
        "description": "Audit HTML for keyboard focus traps, positive tabindex, clickable divs, and outline suppression.",
        "inputSchema": {
            "type": "object",
            "properties": {"html": {"type": "string"}},
            "required": ["html"],
        },
    },
    {
        "name": "audit_skip_and_landmarks",
        "description": "Audit skip-to-content links and semantic page landmarks.",
        "inputSchema": {
            "type": "object",
            "properties": {"html": {"type": "string"}},
            "required": ["html"],
        },
    },
    {
        "name": "render_focus_map_svg",
        "description": "Render a zero-CDN inline SVG diagram of Tab focus sequence.",
        "inputSchema": {
            "type": "object",
            "properties": {"html": {"type": "string"}},
            "required": ["html"],
        },
    },
]


class _FocusParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.nodes: list[dict[str, Any]] = []
        self.ids: set[str] = set()
        self.landmarks: list[str] = []
        self.skip_links: list[dict[str, str]] = []
        self._aria_hidden_depth = 0
        self._tag_stack: list[tuple[str, bool]] = []
        self._pending_link: dict[str, str] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        amap = {k.lower(): ("" if v is None else v) for k, v in attrs}
        nid = amap.get("id", "").strip()
        if nid:
            self.ids.add(nid)

        is_hidden = amap.get("aria-hidden", "").lower() == "true"
        if is_hidden:
            self._aria_hidden_depth += 1
        if t not in _VOID_TAGS:
            self._tag_stack.append((t, is_hidden))

        role = amap.get("role", "").lower().strip()
        if t in _LANDMARK_TAGS:
            self.landmarks.append(t)
        elif role in _LANDMARK_ROLES:
            self.landmarks.append(f"role={role}")

        if t == "a" and amap.get("href", "").startswith("#"):
            self._pending_link = {"href": amap["href"], "text": ""}

        self.nodes.append(
            {
                "dom_index": len(self.nodes),
                "tag": t,
                "attrs": amap,
                "inside_aria_hidden": self._aria_hidden_depth > 0,
            }
        )

    def handle_data(self, data: str) -> None:
        if self._pending_link is not None:
            self._pending_link["text"] += data

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t == "a" and self._pending_link is not None:
            txt = self._pending_link["text"].strip()
            if "skip" in txt.lower() or "跳转" in txt or "跳到" in txt or len(txt) <= 24:
                self.skip_links.append({"href": self._pending_link["href"], "text": txt})
            self._pending_link = None
        for idx in range(len(self._tag_stack) - 1, -1, -1):
            st_tag, was_hidden = self._tag_stack[idx]
            if st_tag == t:
                for _, hid in self._tag_stack[idx:]:
                    if hid and self._aria_hidden_depth > 0:
                        self._aria_hidden_depth -= 1
                del self._tag_stack[idx:]
                break


def _parse(markup: str) -> _FocusParser:
    if not isinstance(markup, str) or not markup.strip():
        raise ValueError("html must be a non-empty string")
    parser = _FocusParser()
    parser.feed(markup)
    return parser


def _is_natively_focusable(node: dict[str, Any]) -> bool:
    t = node["tag"]
    amap = node["attrs"]
    if "disabled" in amap or "hidden" in amap:
        return False
    if t == "button":
        return True
    if t in {"input", "select", "textarea"}:
        return amap.get("type", "").lower() != "hidden"
    if t == "a" and "href" in amap:
        return True
    if t == "summary":
        return True
    return False


def _tabindex_value(node: dict[str, Any]) -> int | None:
    raw = node["attrs"].get("tabindex")
    if raw is None or raw == "":
        return None
    try:
        return int(raw)
    except ValueError:
        return None


def extract_tab_sequence(markup: str) -> dict[str, Any]:
    """Compute exact browser Tab order and programmatic focus targets."""
    parser = _parse(markup)
    positive: list[dict[str, Any]] = []
    natural: list[dict[str, Any]] = []
    programmatic: list[dict[str, Any]] = []

    for node in parser.nodes:
        ti = _tabindex_value(node)
        native = _is_natively_focusable(node)
        if "disabled" in node["attrs"] or "hidden" in node["attrs"]:
            continue
        if ti is not None and ti < 0:
            programmatic.append({"dom_index": node["dom_index"], "tag": node["tag"], "id": node["attrs"].get("id", ""), "tabindex": ti})
            continue
        if ti is not None and ti > 0:
            positive.append(
                {
                    "dom_index": node["dom_index"],
                    "tag": node["tag"],
                    "id": node["attrs"].get("id", ""),
                    "tabindex": ti,
                    "role": node["attrs"].get("role", ""),
                    "inside_aria_hidden": node["inside_aria_hidden"],
                }
            )
        elif native or ti == 0:
            natural.append(
                {
                    "dom_index": node["dom_index"],
                    "tag": node["tag"],
                    "id": node["attrs"].get("id", ""),
                    "tabindex": 0 if ti == 0 else None,
                    "role": node["attrs"].get("role", ""),
                    "inside_aria_hidden": node["inside_aria_hidden"],
                }
            )

    positive.sort(key=lambda item: (item["tabindex"], item["dom_index"]))
    ordered = positive + natural
    for step, item in enumerate(ordered, start=1):
        item["tab_step"] = step

    return {
        "total_tabbable": len(ordered),
        "positive_tabindex_count": len(positive),
        "programmatic_only_count": len(programmatic),
        "sequence": ordered,
        "programmatic_only": programmatic,
    }


def audit_skip_and_landmarks(markup: str) -> dict[str, Any]:
    """Audit skip-to-content links and semantic landmark coverage."""
    parser = _parse(markup)
    issues: list[dict[str, str]] = []
    has_main = any(lm in {"main", "role=main"} for lm in parser.landmarks)
    if not has_main:
        issues.append(
            {
                "severity": "warning",
                "rule": "missing-main-landmark",
                "message_en": "Add a <main> landmark so keyboard users can jump directly to primary content.",
                "message_zh": "建议添加 <main> 语义化主内容地标。",
            }
        )
    valid_skip = False
    for sl in parser.skip_links:
        target_id = sl["href"].lstrip("#")
        if target_id and target_id in parser.ids:
            if "skip" in sl["text"].lower() or "跳转" in sl["text"] or "跳到" in sl["text"] or target_id in {"main", "content"}:
                valid_skip = True
        elif target_id and target_id not in parser.ids:
            issues.append(
                {
                    "severity": "error",
                    "rule": "broken-skip-link",
                    "message_en": f"Skip/anchor link '{sl['href']}' points to missing id '{target_id}'.",
                    "message_zh": f"跳转链接 '{sl['href']}' 指向的 ID '{target_id}' 不存在。",
                }
            )
    if not valid_skip:
        issues.append(
            {
                "severity": "warning",
                "rule": "missing-skip-link",
                "message_en": "Provide a skip-to-main-content link targeting an existing landmark id.",
                "message_zh": "建议提供指向主内容 ID 的跳过导航链接。",
            }
        )
    return {
        "has_main": has_main,
        "has_valid_skip_link": valid_skip,
        "landmarks": parser.landmarks,
        "issue_count": len(issues),
        "issues": issues,
    }


def audit_focus_traps(markup: str) -> dict[str, Any]:
    """Audit HTML for focus order jumps, clickable non-buttons, and focus traps."""
    parser = _parse(markup)
    issues: list[dict[str, str]] = []
    autofocus_count = 0

    for node in parser.nodes:
        t = node["tag"]
        amap = node["attrs"]
        target = amap.get("id") or t
        ti = _tabindex_value(node)
        native = _is_natively_focusable(node)

        if ti is not None and ti > 0:
            issues.append(
                {
                    "severity": "warning",
                    "rule": "positive-tabindex",
                    "target": target,
                    "message_en": f"Avoid tabindex=\"{ti}\"; positive values disrupt natural DOM reading order.",
                    "message_zh": f"避免使用正数 tabindex=\"{ti}\"，应依赖自然的 DOM 顺序。",
                }
            )

        if "onclick" in amap and not native:
            role = amap.get("role", "").lower()
            if role not in _INTERACTIVE_ROLES or ti is None or ti < 0:
                issues.append(
                    {
                        "severity": "error",
                        "rule": "clickable-non-button",
                        "target": target,
                        "message_en": f"<{t}> with onclick must be a <button> or expose an interactive role and tabindex=\"0\".",
                        "message_zh": f"带 onclick 的 <{t}> 应改为 <button> 或补充交互 role 与 tabindex=\"0\"。",
                    }
                )

        if node["inside_aria_hidden"] and (native or (ti is not None and ti >= 0)) and not ("disabled" in amap):
            issues.append(
                {
                    "severity": "error",
                    "rule": "focusable-in-aria-hidden",
                    "target": target,
                    "message_en": "Focusable element sits inside an aria-hidden=\"true\" container (hidden focus trap).",
                    "message_zh": "可聚焦元素位于 aria-hidden=\"true\" 容器内，会导致隐藏焦点陷阱。",
                }
            )

        style_val = amap.get("style", "").lower()
        if re.search(r"outline[ \t]*:[ \t]*(?:none|0)\b", style_val):
            issues.append(
                {
                    "severity": "warning",
                    "rule": "outline-suppressed",
                    "target": target,
                    "message_en": "Inline style suppresses focus outline without guaranteeing a visible :focus-visible ring.",
                    "message_zh": "内联样式移除了默认焦点轮廓，请确保提供清晰可见的 :focus-visible 指示器。",
                }
            )

        if "autofocus" in amap:
            autofocus_count += 1

    if autofocus_count > 1:
        issues.append(
            {
                "severity": "warning",
                "rule": "multiple-autofocus",
                "target": "document",
                "message_en": f"Found {autofocus_count} autofocus attributes; keep at most 1 per view.",
                "message_zh": f"检测到 {autofocus_count} 处 autofocus，同一视图最多保留 1 处。",
            }
        )

    lm_report = audit_skip_and_landmarks(markup)
    for item in lm_report["issues"]:
        issues.append(
            {
                "severity": item["severity"],
                "rule": item["rule"],
                "target": "document",
                "message_en": item["message_en"],
                "message_zh": item["message_zh"],
            }
        )

    penalty = sum(20 if i["severity"] == "error" else 10 for i in issues)
    score = max(0, 100 - penalty)
    return {
        "score": score,
        "passed": score >= 80 and not any(i["severity"] == "error" for i in issues),
        "issue_count": len(issues),
        "issues": issues,
    }


def render_focus_map_svg(markup: str) -> dict[str, Any]:
    """Render a self-contained zero-CDN SVG diagram of browser Tab focus order."""
    seq_report = extract_tab_sequence(markup)
    seq = seq_report["sequence"]
    if not seq:
        svg = '<svg role="img" aria-label="No tabbable elements" viewBox="0 0 400 70" width="100%"><text x="16" y="40" font-family="monospace" font-size="13" fill="#475569">No tabbable elements</text></svg>'
        return {"total_tabbable": 0, "svg": svg}

    node_w = 110
    gap = 28
    width = len(seq) * node_w + (len(seq) - 1) * gap + 32
    elems: list[str] = []
    for idx, item in enumerate(seq):
        x = 16 + idx * (node_w + gap)
        y = 18
        is_pos = item["tabindex"] is not None and item["tabindex"] > 0
        stroke = "#dc2626" if is_pos else "#2563eb"
        fill = "#fef2f2" if is_pos else "#eff6ff"
        label = item["id"] or item["tag"]
        elems.append(f'<rect x="{x}" y="{y}" width="{node_w}" height="48" rx="8" fill="{fill}" stroke="{stroke}" stroke-width="2"/>')
        elems.append(f'<circle cx="{x + 14}" cy="{y + 14}" r="10" fill="{stroke}"/>')
        elems.append(f'<text x="{x + 14}" y="{y + 18}" text-anchor="middle" fill="#fff" font-family="monospace" font-size="10" font-weight="700">{item["tab_step"]}</text>')
        elems.append(f'<text x="{x + 30}" y="{y + 20}" fill="#0f172a" font-family="monospace" font-size="11">{html.escape(label[:11])}</text>')
        sub = f"ti={item['tabindex']}" if item["tabindex"] is not None else item["tag"]
        elems.append(f'<text x="{x + 12}" y="{y + 39}" fill="#475569" font-family="monospace" font-size="10">{html.escape(sub)}</text>')
        if idx < len(seq) - 1:
            ax1 = x + node_w
            ax2 = ax1 + gap
            elems.append(f'<line x1="{ax1}" y1="{y + 24}" x2="{ax2 - 4}" y2="{y + 24}" stroke="#64748b" stroke-width="1.5"/>')

    svg = (
        f'<svg role="img" aria-label="DOM Tab focus order map" viewBox="0 0 {width} 84" '
        f'width="100%" style="max-width:{min(960, width)}px;display:block">'
        + "".join(elems)
        + "</svg>"
    )
    return {"total_tabbable": len(seq), "svg": svg}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for superai-focus-order-audit."""
    args = arguments or {}
    if name in {"extract_tab_sequence", "audit_focus_traps", "audit_skip_and_landmarks", "render_focus_map_svg"}:
        if "html" not in args:
            raise ValueError("Missing required argument: html")
    if name == "extract_tab_sequence":
        return extract_tab_sequence(str(args["html"]))
    if name == "audit_focus_traps":
        return audit_focus_traps(str(args["html"]))
    if name == "audit_skip_and_landmarks":
        return audit_skip_and_landmarks(str(args["html"]))
    if name == "render_focus_map_svg":
        return render_focus_map_svg(str(args["html"]))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="DOM Tab-Order & Keyboard Focus Trap Auditor")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specification as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide either --list-tools or --tool <name>")
    args = json.loads(parsed.args)
    if not isinstance(args, dict):
        parser.error("--args must decode to a JSON object")
    result = handle_tool_call(parsed.tool, args)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
