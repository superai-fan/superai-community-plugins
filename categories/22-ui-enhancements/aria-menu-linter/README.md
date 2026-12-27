# Dropdown Menu, Menubar & Combobox QA (`aria-menu-linter`)

下拉菜单与组合框键盘无障碍审计器。

Pure Python 3.12 stdlib `html.parser` auditor checking WAI-ARIA authoring patterns for dropdown menus (`role="menu"`, `role="menubar"`, `role="menuitem"`, `menuitemcheckbox`, `menuitemradio`), menu triggers (`aria-haspopup`, `aria-expanded`, `aria-controls`), and combobox widgets (`role="combobox"`, `aria-activedescendant`, `aria-autocomplete`, listbox linkage).

纯 Python 3.12 标准库 `html.parser` 实现的无障碍审计插件，检查下拉菜单、菜单栏与组合框的 ARIA 角色嵌套、状态属性、ID 关联及键盘交互钩子。

## MCP Tools / 工具列表

1. **`audit_menu_aria`**: Checks `menu`/`menubar` containers, valid child `menuitem*` roles, trigger `aria-haspopup`/`aria-expanded`/`aria-controls` wiring, accessible names, and `aria-checked` state on checkbox/radio items.
   检查 `menu`/`menubar` 容器、`menuitem*` 子项角色、`aria-haspopup`/`aria-expanded`/`aria-controls` 关联及复选/单选菜单项 `aria-checked`。
2. **`audit_combobox_aria`**: Validates `role="combobox"` elements for accessible name, `aria-expanded`, `aria-controls` pointing to a `listbox`/`tree`/`grid`/`dialog`, `aria-activedescendant` target validity, and `aria-autocomplete` values.
   校验 `role="combobox"` 的无障碍名称、`aria-expanded`、`aria-controls` 弹窗关联、`aria-activedescendant` 目标及 `aria-autocomplete`。
3. **`audit_nav_widgets`**: Runs combined menu, combobox, and duplicate-ID checks over an HTML snippet with overall compliance score and prioritized remediation list.
   综合执行菜单、组合框与重复 ID 审计并计算合规评分。
4. **`generate_accessible_menu_html`**: Emits clean, zero-CDN accessible dropdown menu button + `role="menu"` HTML snippet with matching IDs and `aria-controls`.
   生成零外部 CDN 的 WAI-ARIA 合规下拉菜单 HTML 模板。

## CLI Usage / 命令行用法

```bash
python -m src.aria_menu_linter --list-tools
python -m src.aria_menu_linter --tool audit_menu_aria --args '{"html":"<button aria-haspopup=\"menu\" aria-expanded=\"false\" aria-controls=\"m1\">Actions</button><ul role=\"menu\" id=\"m1\" hidden><li role=\"menuitem\">Edit</li></ul>"}'
python -m src.aria_menu_linter --tool audit_combobox_aria --args '{"html":"<label for=\"cb\">City</label><input id=\"cb\" role=\"combobox\" aria-expanded=\"false\" aria-controls=\"lb1\"><ul id=\"lb1\" role=\"listbox\" hidden><li id=\"o1\" role=\"option\">Tokyo</li></ul>"}'
python -m src.aria_menu_linter --tool generate_accessible_menu_html --args '{"button_label":"File","items":[{"label":"New"},{"label":"Export"}]}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community
