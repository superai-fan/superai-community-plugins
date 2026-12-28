"""Multi-language code tab generator and MkDocs/Docusaurus/zero-JS HTML converter."""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-md-code-tabs-gen"

_TARGETS = ("mkdocs", "docusaurus", "myst", "html")
_TAB_HEAD_PAT = r'^===[ \t]+"([^"]+)"[ \t]*$'

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "render_code_tabs",
        "description": "Compile snippet tabs into mkdocs, docusaurus, myst, or zero-JS CSS radio-tab HTML.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tabs": {"type": "array", "items": {"type": "object"}},
                "target": {"type": "string", "enum": list(_TARGETS)},
                "group_id": {"type": "string"},
            },
            "required": ["tabs", "target"],
        },
    },
    {
        "name": "parse_mkdocs_tabs",
        "description": "Parse MkDocs/PyMdown tabbed code groups (=== \"Label\") from Markdown.",
        "inputSchema": {
            "type": "object",
            "properties": {"markdown": {"type": "string"}},
            "required": ["markdown"],
        },
    },
    {
        "name": "convert_mkdocs_to_docusaurus",
        "description": "Convert MkDocs tabbed code blocks in Markdown to Docusaurus <Tabs>/<TabItem> syntax.",
        "inputSchema": {
            "type": "object",
            "properties": {"markdown": {"type": "string"}},
            "required": ["markdown"],
        },
    },
    {
        "name": "audit_code_tab_parity",
        "description": "Verify all MkDocs tab groups share a consistent set of language tabs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
                "expected_labels": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["markdown"],
        },
    },
]


def _slug(text: str) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", "-", text.strip().lower()).strip("-")
    return cleaned or "tab"


def _normalize_tabs(tabs: list[dict[str, Any]]) -> list[dict[str, str]]:
    if not isinstance(tabs, list) or not tabs:
        raise ValueError("tabs must be a non-empty list")
    norm: list[dict[str, str]] = []
    for idx, raw in enumerate(tabs):
        if not isinstance(raw, dict):
            raise ValueError(f"tab at index {idx} must be a dict")
        label = str(raw.get("label") or f"Tab {idx + 1}").strip()
        lang = str(raw.get("lang") or "text").strip().lower()
        code = str(raw.get("code") or "").rstrip("\n")
        norm.append({"label": label, "lang": lang, "code": code})
    return norm


def render_code_tabs(
    tabs: list[dict[str, Any]],
    target: str = "mkdocs",
    group_id: str = "code-tabs",
) -> dict[str, Any]:
    """Compile normalized snippet tabs into the requested documentation syntax."""
    if target not in _TARGETS:
        raise ValueError(f"Unsupported target: {target}")
    norm = _normalize_tabs(tabs)

    if target == "mkdocs":
        blocks: list[str] = []
        for t in norm:
            body_lines = [f"    ```{t['lang']}"]
            for ln in t["code"].splitlines():
                body_lines.append(f"    {ln}" if ln else "")
            body_lines.append("    ```")
            blocks.append(f'=== "{t["label"]}"\n\n' + "\n".join(body_lines))
        rendered = "\n\n".join(blocks) + "\n"
        return {"target": target, "tab_count": len(norm), "output": rendered}

    if target == "docusaurus":
        lines = ["<Tabs>"]
        for t in norm:
            val = _slug(t["label"])
            lines.append(f'  <TabItem value="{val}" label="{html.escape(t["label"], quote=True)}">')
            lines.append(f"    ```{t['lang']}")
            for ln in t["code"].splitlines():
                lines.append(f"    {ln}" if ln else "")
            lines.append("    ```")
            lines.append("  </TabItem>")
        lines.append("</Tabs>")
        return {"target": target, "tab_count": len(norm), "output": "\n".join(lines) + "\n"}

    if target == "myst":
        lines = ["::::{tab-set}"]
        for t in norm:
            lines.append(f":::{{tab-item}} {t['label']}")
            lines.append(f"```{t['lang']}")
            lines.append(t["code"])
            lines.append("```")
            lines.append(":::")
        lines.append("::::")
        return {"target": target, "tab_count": len(norm), "output": "\n".join(lines) + "\n"}

    # Zero-JS pure-CSS radio tabs HTML.
    gid = _slug(group_id)
    esc = html.escape
    css_rules = [
        f".{gid}{{font-family:system-ui,sans-serif;border:1px solid #cbd5e1;border-radius:8px;overflow:hidden}}",
        f".{gid} input{{display:none}}",
        f".{gid} label{{display:inline-block;padding:8px 14px;cursor:pointer;font-size:12px;font-weight:600;background:#f8fafc;border-right:1px solid #e2e8f0}}",
        f".{gid} .panel{{display:none;margin:0;padding:12px;background:#0f172a;color:#f8fafc;overflow-x:auto;font-size:12px}}",
    ]
    controls: list[str] = []
    panels: list[str] = []
    for idx, t in enumerate(norm):
        rid = f"{gid}-{idx}"
        checked = " checked" if idx == 0 else ""
        controls.append(f'<input type="radio" name="{gid}" id="{rid}"{checked}><label for="{rid}">{esc(t["label"])}</label>')
        panels.append(f'<pre class="panel p-{idx}"><code class="language-{esc(t["lang"])}">{esc(t["code"])}</code></pre>')
        css_rules.append(f"#{rid}:checked ~ .p-{idx}{{display:block}}")
    html_out = (
        f'<style>{"".join(css_rules)}</style>'
        f'<div class="{gid}">{"".join(controls)}{"".join(panels)}</div>'
    )
    return {"target": target, "tab_count": len(norm), "output": html_out}


def _scan_mkdocs_groups(markdown: str) -> list[dict[str, Any]]:
    if not isinstance(markdown, str):
        raise ValueError("markdown must be a string")
    lines = markdown.splitlines()
    groups: list[dict[str, Any]] = []
    i = 0

    while i < len(lines):
        m = re.match(_TAB_HEAD_PAT, lines[i])
        if not m:
            i += 1
            continue
        start = i
        tabs: list[dict[str, str]] = []
        while i < len(lines):
            tm = re.match(_TAB_HEAD_PAT, lines[i])
            if not tm:
                break
            label = tm.group(1).strip()
            i += 1
            while i < len(lines) and not lines[i].strip():
                i += 1
            body_lines: list[str] = []
            while i < len(lines):
                ln = lines[i]
                if ln.startswith("    "):
                    body_lines.append(ln[4:])
                    i += 1
                elif ln.startswith("\t"):
                    body_lines.append(ln[1:])
                    i += 1
                elif not ln.strip():
                    nxt = lines[i + 1] if i + 1 < len(lines) else ""
                    if nxt.startswith(("    ", "\t")):
                        body_lines.append("")
                        i += 1
                    else:
                        i += 1
                        break
                else:
                    break
            lang = "text"
            code = "\n".join(body_lines).strip()
            fm = re.match(r"^```([A-Za-z0-9_+-]*)\n(.*?)\n```$", code, flags=re.DOTALL)
            if fm:
                lang = (fm.group(1) or "text").lower()
                code = fm.group(2)
            tabs.append({"label": label, "lang": lang, "code": code})
        groups.append({"start": start, "end": i, "tabs": tabs})

    return groups


def parse_mkdocs_tabs(markdown: str) -> dict[str, Any]:
    """Extract all MkDocs tabbed code groups from Markdown."""
    groups = _scan_mkdocs_groups(markdown)
    public = [
        {
            "line_start": g["start"] + 1,
            "tab_count": len(g["tabs"]),
            "labels": [t["label"] for t in g["tabs"]],
            "tabs": g["tabs"],
        }
        for g in groups
    ]
    return {"group_count": len(public), "groups": public}


def convert_mkdocs_to_docusaurus(markdown: str) -> dict[str, Any]:
    """Convert all MkDocs tab groups in Markdown into Docusaurus <Tabs> markup."""
    lines = markdown.splitlines()
    groups = _scan_mkdocs_groups(markdown)
    if not groups:
        return {"converted_groups": 0, "markdown": markdown}

    out: list[str] = []
    cursor = 0
    for g in groups:
        out.extend(lines[cursor : g["start"]])
        rendered = render_code_tabs(g["tabs"], target="docusaurus")["output"].rstrip("\n")
        out.append(rendered)
        cursor = g["end"]
    out.extend(lines[cursor:])
    trailing = "\n" if markdown.endswith("\n") else ""
    return {
        "converted_groups": len(groups),
        "markdown": "\n".join(out) + trailing,
    }


def audit_code_tab_parity(
    markdown: str,
    expected_labels: list[str] | None = None,
) -> dict[str, Any]:
    """Check whether every MkDocs tab group includes the same language tabs."""
    groups = _scan_mkdocs_groups(markdown)
    if not groups:
        return {"consistent": True, "group_count": 0, "expected_labels": expected_labels or [], "missing": []}
    baseline = [str(l).strip() for l in (expected_labels or [t["label"] for t in groups[0]["tabs"]])]
    base_low = {b.lower(): b for b in baseline}
    missing: list[dict[str, Any]] = []
    for g in groups:
        present = {t["label"].lower() for t in g["tabs"]}
        gaps = [orig for low, orig in base_low.items() if low not in present]
        if gaps:
            missing.append({"line": g["start"] + 1, "missing_labels": gaps})
    return {
        "consistent": len(missing) == 0,
        "group_count": len(groups),
        "expected_labels": baseline,
        "missing": missing,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations."""
    args = arguments or {}
    if name == "render_code_tabs":
        return render_code_tabs(
            args.get("tabs", []),
            target=str(args.get("target", "mkdocs")),
            group_id=str(args.get("group_id", "code-tabs")),
        )
    if name == "parse_mkdocs_tabs":
        return parse_mkdocs_tabs(args.get("markdown", ""))
    if name == "convert_mkdocs_to_docusaurus":
        return convert_mkdocs_to_docusaurus(args.get("markdown", ""))
    if name == "audit_code_tab_parity":
        return audit_code_tab_parity(args.get("markdown", ""), expected_labels=args.get("expected_labels"))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Multi-language code tabs forge CLI")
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
