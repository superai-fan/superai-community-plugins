# DOM Tab-Order & Keyboard Focus Trap Auditor (`superai-focus-order-audit`)

## English

Pure Python 3.12 standard-library MCP plugin that parses HTML via `html.parser` to reconstruct exact browser Tab traversal order, audit keyboard navigation traps, verify skip-links and landmarks, and render zero-CDN SVG focus maps.

### Tools

- `extract_tab_sequence`: Reconstruct effective browser Tab order (positive `tabindex` ascending, then natural DOM order) and list programmatic (`tabindex="-1"`) elements.
- `audit_focus_traps`: Detect positive `tabindex` anti-patterns, clickable non-interactive elements (`div`/`span` with `onclick`), focusable elements inside `aria-hidden="true"`, missing skip-links, `outline:none` traps, and excessive `autofocus`.
- `audit_skip_and_landmarks`: Audit semantic landmarks (`header`, `nav`, `main`, `footer`) and verify skip-link `#target` anchor integrity.
- `render_focus_map_svg`: Emit a self-contained zero-CDN SVG diagram displaying numbered Tab-order steps and jump warnings.

### CLI Usage

```bash
python -m src.focus_order_audit --list-tools
python -m src.focus_order_audit --tool extract_tab_sequence --args '{"html":"<a href=\"#main\">Skip</a><button tabindex=\"2\">B</button><button tabindex=\"1\">A</button><main id=\"main\"><input type=\"text\"></main>"}'
python -m src.focus_order_audit --tool audit_focus_traps --args '{"html":"<div onclick=\"go()\">Click</div><button tabindex=\"3\">Jump</button>"}'
python -m src.focus_order_audit --tool audit_skip_and_landmarks --args '{"html":"<a href=\"#main\">Skip to main</a><main id=\"main\"></main>"}'
python -m src.focus_order_audit --tool render_focus_map_svg --args '{"html":"<button id=\"a\">A</button><input id=\"b\">"}'
```

---

## 中文说明

纯 Python 3.12 标准库实现的 DOM 焦点顺序与键盘导航陷阱审计器，零外部依赖、零 CDN 资源。

### 工具列表

- `extract_tab_sequence`：按浏览器规则重建真实 Tab 聚焦顺序（正数 `tabindex` 升序在前，自然 DOM 顺序在后）并统计 `tabindex="-1"` 节点。
- `audit_focus_traps`：检测正数 `tabindex`、可点击非按钮容器、`aria-hidden="true"` 内含可聚焦元素、缺失跳转链接、`outline:none` 与滥用 `autofocus`。
- `audit_skip_and_landmarks`：审计页面语义化地标区域与跳转链接目标锚点完整性。
- `render_focus_map_svg`：导出零 CDN 的内联 SVG 焦点序号流程图。

### 命令行用法

```bash
python -m src.focus_order_audit --list-tools
python -m src.focus_order_audit --tool audit_focus_traps --args '{"html":"<main><button>Save</button></main>"}'
```

### License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
