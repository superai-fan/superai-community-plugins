# Button vs Link Semantics & Clickable QA (`aria-btn-link-qa`)

按钮与链接语义误用静态无障碍审计器。

Pure Python 3.12 stdlib `html.parser` auditor catching the most common interactive-element semantic bugs in HTML markup: `<a href="#">` or `javascript:` links used as buttons, clickable `<div>`/`<span>` elements missing keyboard/role semantics, nested interactive elements (`<button>` inside `<a>`, `<a>` inside `<button>`), unlabeled icon-only buttons, missing `type="button"` inside forms, and generic link text ("click here", "read more").

纯 Python 3.12 标准库 `html.parser` 交互语义审计工具，识别伪按钮链接、可点击 `div`/`span`、嵌套交互控件、空图标按钮、缺失 `type` 属性的按钮及泛化链接文案。

## MCP Tools / 工具列表

1. **`audit_interactive_semantics`**: Checks button vs link semantics, clickable non-interactive elements, `href="#"` / `javascript:` misuse, `button` missing `type`, and nested interactive elements.
   全面检查按钮与链接语义误用、伪按钮、非语义点击容器及嵌套交互元素。
2. **`audit_accessible_names`**: Inspects every interactive control (`<a>`, `<button>`, `role="button"`, `role="link"`) for empty accessible names and vague generic link labels ("click here", "more", "点击这里").
   检查所有交互控件的无障碍名称完整性及泛化模糊文案。
3. **`audit_controls_markup`**: Runs both semantic and accessible-name audits together with a compliance score and remediation summary.
   联合运行语义与名称检查并输出合规评分和修复建议。
4. **`classify_action_element`**: Recommends whether a described UI action should use `<a href>`, `<button type="button">`, or `<button type="submit">` based on navigation vs mutation semantics.
   根据交互行为（跳转、提交、触发状态变更）推荐正确的原生 HTML 元素。

## CLI Usage / 命令行用法

```bash
python -m src.aria_btn_link_qa --list-tools
python -m src.aria_btn_link_qa --tool audit_controls_markup --args '{"html":"<div onclick=\"go()\">Open</div><a href=\"#\">Save</a>"}'
python -m src.aria_btn_link_qa --tool audit_accessible_names --args '{"html":"<button><svg></svg></button><a href=\"/docs\">click here</a>"}'
python -m src.aria_btn_link_qa --tool classify_action_element --args '{"changes_url":false,"submits_form":false,"opens_modal":true}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community
