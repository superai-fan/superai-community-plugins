# Modal, Drawer & Combobox ARIA Pattern Auditor (`superai-aria-dialog-lint`)

## English

Pure Python 3.12 standard-library MCP plugin that statically parses HTML with `html.parser` to audit WAI-ARIA Authoring Practices Guide (APG) patterns for dialogs, drawers, tabs, accordions, and comboboxes.

### Tools

- `audit_dialog_pattern`: Validate `role="dialog"`, `role="alertdialog"`, and `<dialog>` elements for accessible names, `aria-modal`, broken `aria-labelledby`/`aria-describedby` references, close button hints, and Escape/focus-trap contract attributes.
- `audit_tabs_pattern`: Audit `role="tablist"`, `role="tab"`, and `role="tabpanel"` wiring including `aria-selected`, `aria-controls`, `aria-labelledby`, and roving `tabindex`.
- `audit_combobox_accordion`: Audit `role="combobox"` inputs and accordion disclosure buttons for `aria-expanded`, `aria-controls`, valid target IDs, and accessible labels.
- `audit_aria_components`: Run all component auditors in one pass and emit an overall compliance score (0–100) with bilingual EN/ZH remediation notes.

### CLI Usage

```bash
python -m src.aria_dialog_lint --list-tools
python -m src.aria_dialog_lint --tool audit_dialog_pattern --args '{"html":"<div role=\"dialog\" aria-modal=\"true\" aria-labelledby=\"t\"><h2 id=\"t\">Settings</h2><button aria-label=\"Close\">X</button></div>"}'
python -m src.aria_dialog_lint --tool audit_tabs_pattern --args '{"html":"<div role=\"tablist\"><button role=\"tab\" aria-selected=\"true\" aria-controls=\"p1\" tabindex=\"0\">One</button></div><div role=\"tabpanel\" id=\"p1\">Body</div>"}'
python -m src.aria_dialog_lint --tool audit_combobox_accordion --args '{"html":"<input role=\"combobox\" aria-expanded=\"false\" aria-controls=\"lb\" aria-label=\"Country\"><ul id=\"lb\" role=\"listbox\"></ul>"}'
python -m src.aria_dialog_lint --tool audit_aria_components --args '{"html":"<dialog open aria-labelledby=\"d\"><h2 id=\"d\">Info</h2></dialog>"}'
```

---

## 中文说明

纯 Python 3.12 标准库实现的弹窗、抽屉、标签页、手风琴与组合下拉框 ARIA 模式静态审计器，零外部依赖、零网络请求。

### 工具列表

- `audit_dialog_pattern`：校验弹窗/抽屉的可访问名称、`aria-modal`、`aria-labelledby` 目标有效性、关闭按钮与键盘交互契约。
- `audit_tabs_pattern`：审计标签页的 `aria-selected`、`aria-controls`、`aria-labelledby` 及 roving `tabindex` 实现。
- `audit_combobox_accordion`：检查组合下拉框与手风琴触发按钮的展开状态、受控面板引用与标签完整性。
- `audit_aria_components`：一次扫描所有组件并输出 0–100 合规评分与中英双语修复建议。

### 命令行用法

```bash
python -m src.aria_dialog_lint --list-tools
python -m src.aria_dialog_lint --tool audit_aria_components --args '{"html":"<div role=\"dialog\"><h2>Oops</h2></div>"}'
```

### License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
