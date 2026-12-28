"""Pure-stdlib destructive-action confirmation dialog copy linter and alertdialog previewer."""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-modal-copy-linter"

_VAGUE_LABELS = {
    "ok", "okay", "yes", "no", "confirm", "submit", "proceed", "continue", "done", "apply",
    "确定", "确认", "是", "否", "好的", "提交", "继续",
}

_ACTION_VERBS = ("delete", "remove", "destroy", "revoke", "archive", "overwrite", "reset", "discard", "publish", "cancel", "删除", "移除", "吊销", "撤销", "归档", "覆盖", "重置", "发布")

_CONSEQUENCE_HINTS = (
    "permanent", "cannot be undone", "will delete", "will remove", "all data", "lose", "stop working",
    "immediately", "affected", "replaced", "permanently", "unable to recover", "30 days", "trash",
    "永久", "无法恢复", "不可撤销", "将被删除", "所有数据", "立即生效", "影响", "覆盖", "回收站",
)

_UNDO_HINTS = ("undo", "restore", "recover", "trash", "recycle", "30 days", "reversible", "撤销", "恢复", "回收站")

_DOUBLE_NEG_PATTERNS = [
    r"\bdon'?t\s+cancel\b",
    r"\bdo\s+not\s+cancel\b",
    r"\bcancel\s+cancellation\b",
    r"\bno,\s*don'?t\b",
    r"不要取消|取消撤销",
]

_SAFE_TEMPLATES: dict[str, dict[str, tuple[str, str, str, str]]] = {
    "delete": {
        "en": (
            "Delete {name}?",
            "This permanently removes {name} and its associated data. This action cannot be undone.",
            "Delete {name}",
            "Keep {name}",
        ),
        "zh": (
            "确定删除「{name}」？",
            "删除后「{name}」及其关联数据将被永久移除，此操作无法恢复。",
            "永久删除",
            "保留",
        ),
    },
    "revoke": {
        "en": (
            "Revoke {name}?",
            "Any clients using {name} will lose access immediately. You will need to issue a new credential.",
            "Revoke {name}",
            "Keep active",
        ),
        "zh": (
            "吊销「{name}」？",
            "吊销后依赖「{name}」的调用将立即失效，需重新生成凭证。",
            "立即吊销",
            "保持有效",
        ),
    },
    "archive": {
        "en": (
            "Archive {name}?",
            "{name} will be hidden from active views but can be restored later from the archive.",
            "Archive {name}",
            "Keep active",
        ),
        "zh": (
            "归档「{name}」？",
            "「{name}」将移出当前列表，之后可随时从归档区恢复。",
            "归档",
            "取消",
        ),
    },
    "overwrite": {
        "en": (
            "Overwrite {name}?",
            "Existing contents of {name} will be replaced permanently. Back up before proceeding if needed.",
            "Overwrite {name}",
            "Keep existing",
        ),
        "zh": (
            "覆盖「{name}」？",
            "「{name}」的现有内容将被新内容替换且无法直接撤回。",
            "确认覆盖",
            "保留原内容",
        ),
    },
    "publish": {
        "en": (
            "Publish {name}?",
            "Changes in {name} will immediately become visible to all users.",
            "Publish now",
            "Keep editing",
        ),
        "zh": (
            "发布「{name}」？",
            "发布后「{name}」的更改将立即对所有用户可见。",
            "立即发布",
            "继续编辑",
        ),
    },
    "reset": {
        "en": (
            "Reset {name}?",
            "All custom settings in {name} will revert to defaults. This action cannot be undone.",
            "Reset defaults",
            "Keep settings",
        ),
        "zh": (
            "重置「{name}」？",
            "「{name}」中的所有自定义配置将恢复为默认值且无法撤回。",
            "确认重置",
            "保留设置",
        ),
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_confirmation_dialog",
        "description": "Audit destructive-action confirmation copy for vague labels, consequences, and safeguards.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "body": {"type": "string"},
                "confirm_label": {"type": "string"},
                "cancel_label": {"type": "string", "default": "Cancel"},
                "reversible": {"type": "boolean", "default": False},
                "severity": {"type": "string", "enum": ["low", "medium", "high", "critical"], "default": "high"},
                "require_type_confirm": {"type": "boolean", "default": False},
            },
            "required": ["title", "body", "confirm_label"],
        },
    },
    {
        "name": "suggest_safe_copy",
        "description": "Generate safe bilingual EN/ZH confirmation dialog copy for a destructive action.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": list(_SAFE_TEMPLATES.keys())},
                "resource_name": {"type": "string"},
                "reversible": {"type": "boolean", "default": False},
            },
            "required": ["action", "resource_name"],
        },
    },
    {
        "name": "check_button_separation",
        "description": "Check visual styling, label clarity, and default focus separation of confirm/cancel buttons.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "confirm_label": {"type": "string"},
                "cancel_label": {"type": "string"},
                "confirm_style": {"type": "string", "default": "danger"},
                "cancel_style": {"type": "string", "default": "secondary"},
                "default_focus": {"type": "string", "default": "cancel"},
                "reversible": {"type": "boolean", "default": False},
            },
            "required": ["confirm_label", "cancel_label"],
        },
    },
    {
        "name": "render_dialog_preview_html",
        "description": "Render a self-contained zero-CDN accessible HTML5 alertdialog preview.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "body": {"type": "string"},
                "confirm_label": {"type": "string"},
                "cancel_label": {"type": "string", "default": "Cancel"},
            },
            "required": ["title", "body", "confirm_label"],
        },
    },
]


def _add_finding(
    findings: list[dict[str, str]],
    severity: str,
    rule: str,
    en: str,
    zh: str,
) -> None:
    findings.append({"severity": severity, "rule": rule, "message_en": en, "message_zh": zh})


def audit_confirmation_dialog(
    title: str,
    body: str,
    confirm_label: str,
    cancel_label: str = "Cancel",
    reversible: bool = False,
    severity: str = "high",
    require_type_confirm: bool = False,
) -> dict[str, Any]:
    """Audit a destructive-action confirmation dialog specification."""
    if not isinstance(title, str) or not isinstance(body, str) or not isinstance(confirm_label, str):
        raise ValueError("title, body, and confirm_label must be strings")
    findings: list[dict[str, str]] = []
    title_low = title.strip().lower()
    body_low = body.strip().lower()
    confirm_low = confirm_label.strip().lower()
    cancel_low = cancel_label.strip().lower()

    if confirm_low in _VAGUE_LABELS:
        _add_finding(
            findings,
            "error",
            "vague-confirm-label",
            f"Confirm button '{confirm_label}' is vague; name the exact action (e.g., 'Delete project').",
            f"确认按钮文案「{confirm_label}」过于含糊，应明确写出操作动词与对象。",
        )
    if re.fullmatch(r"are you sure\??|是否确定[？?]?|确定吗[？?]?", title_low):
        _add_finding(
            findings,
            "warning",
            "generic-title",
            "Replace generic 'Are you sure?' title with the specific action and target resource.",
            "避免使用泛化的「是否确定？」标题，应指明具体操作与对象。",
        )
    if not any(hint in body_low for hint in _CONSEQUENCE_HINTS):
        _add_finding(
            findings,
            "error",
            "missing-consequence",
            "Body copy should clearly explain what happens and what data/users are affected.",
            "正文说明缺少具体后果描述，请告知用户将受影响的数据或范围。",
        )
    if reversible and not any(hint in body_low for hint in _UNDO_HINTS):
        _add_finding(
            findings,
            "info",
            "missing-undo-hint",
            "Action is reversible; mention how users can undo or restore it.",
            "该操作可恢复，建议在正文中提示撤销或找回方式。",
        )
    if not reversible and severity == "critical" and not require_type_confirm:
        _add_finding(
            findings,
            "warning",
            "missing-type-confirm",
            "Critical irreversible action should require typing the resource name or a secondary confirmation step.",
            "极高危不可逆操作建议增加输入资源名称等二次防误触确认。",
        )
    if any(re.search(pat, f"{confirm_low} {cancel_low}") for pat in _DOUBLE_NEG_PATTERNS):
        _add_finding(
            findings,
            "warning",
            "double-negative",
            "Avoid confusing double-negative button copy such as 'Don't cancel'.",
            "避免使用「不要取消」等易混淆的双重否定按钮文案。",
        )
    title_verbs = [v for v in _ACTION_VERBS if v in title_low]
    if title_verbs and confirm_low not in _VAGUE_LABELS and not any(v in confirm_low for v in title_verbs):
        _add_finding(
            findings,
            "warning",
            "verb-mismatch",
            f"Confirm button '{confirm_label}' should mirror the title verb ({title_verbs[0]}).",
            f"确认按钮文案应与标题中的核心动作（{title_verbs[0]}）保持一致。",
        )

    penalty = sum(25 if f["severity"] == "error" else (10 if f["severity"] == "warning" else 4) for f in findings)
    score = max(0, 100 - penalty)
    return {
        "score": score,
        "safe": score >= 80 and not any(f["severity"] == "error" for f in findings),
        "finding_count": len(findings),
        "findings": findings,
    }


def suggest_safe_copy(
    action: str,
    resource_name: str,
    reversible: bool = False,
) -> dict[str, Any]:
    """Generate safe bilingual EN/ZH confirmation dialog copy."""
    key = action.strip().lower()
    if key not in _SAFE_TEMPLATES:
        raise ValueError(f"Unsupported action '{action}'. Expected one of: {', '.join(_SAFE_TEMPLATES.keys())}")
    rname = resource_name.strip() or "item"
    tpl = _SAFE_TEMPLATES[key]
    en_t, en_b, en_c, en_x = tpl["en"]
    zh_t, zh_b, zh_c, zh_x = tpl["zh"]
    if reversible and key != "archive":
        en_b = f"{en_b.replace('This action cannot be undone.', '').strip()} You can restore it later."
        zh_b = f"{zh_b.replace('此操作无法恢复。', '').strip()} 稍后仍可恢复。"
    return {
        "action": key,
        "resource_name": rname,
        "reversible": reversible,
        "en": {
            "title": en_t.format(name=rname),
            "body": en_b.format(name=rname),
            "confirm_label": en_c.format(name=rname),
            "cancel_label": en_x.format(name=rname),
        },
        "zh": {
            "title": zh_t.format(name=rname),
            "body": zh_b.format(name=rname),
            "confirm_label": zh_c.format(name=rname),
            "cancel_label": zh_x.format(name=rname),
        },
    }


def check_button_separation(
    confirm_label: str,
    cancel_label: str,
    confirm_style: str = "danger",
    cancel_style: str = "secondary",
    default_focus: str = "cancel",
    reversible: bool = False,
) -> dict[str, Any]:
    """Verify confirm/cancel button visual separation and safe default focus."""
    findings: list[dict[str, str]] = []
    if confirm_style.lower() == cancel_style.lower():
        _add_finding(
            findings,
            "error",
            "identical-button-styles",
            "Destructive and cancel buttons must use distinct visual styles.",
            "危险按钮与取消按钮必须采用明显区分的视觉样式。",
        )
    if not reversible and confirm_style.lower() not in {"danger", "destructive", "error"}:
        _add_finding(
            findings,
            "warning",
            "non-danger-style",
            "Use danger/destructive visual styling for irreversible confirm actions.",
            "不可逆高危操作建议将确认按钮标记为 danger 危险色样式。",
        )
    if not reversible and default_focus.lower() != "cancel":
        _add_finding(
            findings,
            "error",
            "unsafe-default-focus",
            "Default initial focus on irreversible dialogs should rest on Cancel to prevent accidental Enter confirms.",
            "不可逆确认弹窗的默认焦点应落在取消按钮，防止用户误按回车键触发。",
        )
    if confirm_label.strip().lower() == cancel_label.strip().lower():
        _add_finding(
            findings,
            "error",
            "identical-labels",
            "Confirm and cancel labels cannot be identical.",
            "确认与取消按钮文案不能相同。",
        )
    penalty = sum(25 if f["severity"] == "error" else 10 for f in findings)
    return {
        "score": max(0, 100 - penalty),
        "safe": not any(f["severity"] == "error" for f in findings),
        "finding_count": len(findings),
        "findings": findings,
    }


def render_dialog_preview_html(
    title: str,
    body: str,
    confirm_label: str,
    cancel_label: str = "Cancel",
) -> dict[str, Any]:
    """Render a zero-CDN accessible HTML5 alertdialog preview card."""
    safe_title = html.escape(title)
    safe_body = html.escape(body)
    safe_confirm = html.escape(confirm_label)
    safe_cancel = html.escape(cancel_label)
    page = (
        "<!DOCTYPE html>\n"
        '<html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>{safe_title}</title>"
        "<style>"
        "body{font-family:system-ui,-apple-system,sans-serif;background:#e2e8f0;margin:0;padding:40px;display:flex;justify-content:center}"
        ".dlg{background:#fff;border:1px solid #cbd5e1;border-radius:12px;max-width:460px;width:100%;padding:24px;box-shadow:0 12px 28px rgba(15,23,42,.12)}"
        "h2{margin:0 0 10px;font-size:18px;color:#0f172a}p{margin:0 0 20px;font-size:14px;line-height:1.5;color:#475569}"
        ".actions{display:flex;justify-content:flex-end;gap:12px}"
        "button{padding:8px 16px;border-radius:6px;font-size:14px;font-weight:600;cursor:pointer}"
        ".cancel{background:#fff;color:#1e293b;border:1px solid #94a3b8}"
        ".danger{background:#b91c1c;color:#fff;border:1px solid #b91c1c}"
        "button:focus-visible{outline:3px solid #2563eb;outline-offset:2px}"
        "</style></head><body>"
        '<div class="dlg" role="alertdialog" aria-modal="true" aria-labelledby="dlg-t" aria-describedby="dlg-b">'
        f'<h2 id="dlg-t">{safe_title}</h2>'
        f'<p id="dlg-b">{safe_body}</p>'
        '<div class="actions">'
        f'<button type="button" class="cancel" autofocus>{safe_cancel}</button>'
        f'<button type="button" class="danger">{safe_confirm}</button>'
        "</div></div></body></html>"
    )
    return {"title": title, "html": page}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for superai-modal-copy-linter."""
    args = arguments or {}
    if name == "audit_confirmation_dialog":
        if "title" not in args or "body" not in args or "confirm_label" not in args:
            raise ValueError("Missing required arguments: title, body, confirm_label")
        return audit_confirmation_dialog(
            str(args["title"]),
            str(args["body"]),
            str(args["confirm_label"]),
            cancel_label=str(args.get("cancel_label", "Cancel")),
            reversible=bool(args.get("reversible", False)),
            severity=str(args.get("severity", "high")),
            require_type_confirm=bool(args.get("require_type_confirm", False)),
        )
    if name == "suggest_safe_copy":
        if "action" not in args or "resource_name" not in args:
            raise ValueError("Missing required arguments: action, resource_name")
        return suggest_safe_copy(
            str(args["action"]),
            str(args["resource_name"]),
            reversible=bool(args.get("reversible", False)),
        )
    if name == "check_button_separation":
        if "confirm_label" not in args or "cancel_label" not in args:
            raise ValueError("Missing required arguments: confirm_label, cancel_label")
        return check_button_separation(
            str(args["confirm_label"]),
            str(args["cancel_label"]),
            confirm_style=str(args.get("confirm_style", "danger")),
            cancel_style=str(args.get("cancel_style", "secondary")),
            default_focus=str(args.get("default_focus", "cancel")),
            reversible=bool(args.get("reversible", False)),
        )
    if name == "render_dialog_preview_html":
        if "title" not in args or "body" not in args or "confirm_label" not in args:
            raise ValueError("Missing required arguments: title, body, confirm_label")
        return render_dialog_preview_html(
            str(args["title"]),
            str(args["body"]),
            str(args["confirm_label"]),
            cancel_label=str(args.get("cancel_label", "Cancel")),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Destructive Action Dialog & Confirmation QA")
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
