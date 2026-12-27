# HTML ARIA Widget Auditor (`superai-html-aria-grid`)

Offline HTML/ARIA complex-widget (`grid`, `tablist`, `tree`, `combobox`, `listbox`, `menu`) required-attribute and focus-contract auditor.
离线审计 HTML/ARIA 复合交互组件的角色层级、必需属性与键盘焦点管理契约。

## Features / 核心功能

- Parse widget role trees (`grid`, `treegrid`, `tablist`, `tree`, `combobox`, `listbox`, `menu`, `menubar`) using `html.parser`.
- Verify required child roles (e.g., `tablist -> tab`, `grid -> row -> gridcell/columnheader`, `listbox -> option`, `menu -> menuitem*`).
- Check required ARIA state attributes (`aria-expanded`, `aria-controls`, `aria-selected`, `aria-checked`, `aria-activedescendant`) and broken ID references.
- Audit roving-tabindex focus contracts (multiple `tabindex="0"` items or zero focusable items inside composite widgets).
- Produce a combined WAI-ARIA authoring-practices score with remediation guidance.

## Tools / 工具列表

| Tool | Description |
| --- | --- |
| `extract_aria_widgets` | Extract complex ARIA widget containers, descendant roles, labels, and tabindex values from HTML. |
| `audit_widget_contracts` | Validate required child roles, required state attributes, and ID reference integrity. |
| `audit_focus_contracts` | Check roving-tabindex and `aria-activedescendant` keyboard focus hygiene inside widgets. |
| `list_widget_requirements` | Return the built-in WAI-ARIA contract rules for supported composite widget roles. |
| `aria_grid_summary` | Combine widget extraction, contract audit, and focus audit into a single readiness report. |

## CLI Usage / 命令行用法

```bash
python -m src.html_aria_grid --list-tools
python -m src.html_aria_grid --tool audit_widget_contracts --args '{"html": "<div role=\"tablist\"><button role=\"tab\" aria-selected=\"true\">One</button></div>"}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

html = '<div role="listbox" aria-label="Colors"><div role="option" aria-selected="true" tabindex="0">Blue</div></div>'
res = handle_tool("aria_grid_summary", {"html": html})
assert res["ok"] is True
print(res["result"]["overall_score"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
