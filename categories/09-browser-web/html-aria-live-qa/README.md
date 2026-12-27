# HTML ARIA Live & Focus Auditor / HTML 动态区域与焦点审计器

Pure-Python 3.12 stdlib HTML dynamic-region (`aria-live`), dialog, and focus-management auditor.
纯 Python 3.12 标准库 HTML 动态通知区、对话框与焦点管理无障碍审计插件。

- Homepage: <https://superai.fan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Live Region Analysis**: Extracts `aria-live`, `role="status"`, `role="alert"`, `role="log"`, and `aria-atomic`/`aria-relevant` declarations via `html.parser`.
  **动态区域提取**：基于 `html.parser` 解析 `aria-live`、`status`/`alert`/`log` 与 `aria-atomic` 配置。
- **Focus & `tabindex` Auditing**: Flags positive `tabindex` traps (`tabindex > 0`), invalid `tabindex` values, and non-interactive elements forcing focus without roles.
  **焦点与 `tabindex` 审计**：识别正值 `tabindex` 焦点顺序陷阱与非法取值。
- **Modal & Dialog Checks**: Validates `role="dialog"`/`alertdialog` accessible names (`aria-label`/`aria-labelledby`), `aria-modal="true"`, and broken `aria-controls`/`aria-labelledby`/`aria-describedby` references.
  **对话框规范校验**：检查模态框可访问名称、`aria-modal` 及全部 ARIA ID 引用完整性。
- **Accessible Pattern Generator**: Emits ready-to-use live-region toast and dialog markup templates.
  **无障碍模板生成**：生成合规的动态通知与模态对话框 HTML 片段。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `extract_aria_regions` | Extract live regions, dialogs, `tabindex` nodes, and ARIA ID references from HTML. |
| `audit_aria_live_and_focus` | Audit dynamic regions, dialogs, `tabindex` traps, and broken ARIA ID links. |
| `check_tabindex_order` | Inspect all `tabindex` elements and flag positive focus-order anti-patterns. |
| `verify_aria_id_refs` | Verify `aria-labelledby`, `aria-describedby`, and `aria-controls` target existing IDs. |
| `generate_live_region` | Generate accessible `status`/`alert`/`dialog` HTML snippets. |

## CLI Usage / 命令行用法

```bash
python -m src.html_aria_live_qa --list-tools
python -m src.html_aria_live_qa --tool audit_aria_live_and_focus --args '{"html": "<div role=\"status\" aria-live=\"polite\">Saved</div>"}'
```

## Python API Example / Python 调用示例

```python
from src.html_aria_live_qa import handle_tool

out = handle_tool("audit_aria_live_and_focus", {"html": '<div role="alert">Error occurred</div>'})
print(out["ok"], out["result"]["grade"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
