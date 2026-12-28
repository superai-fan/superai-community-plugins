# Keyboard Shortcut & Chord Conflict Auditor (`superai-kbd-shortcut-audit`)

## English

Pure Python 3.12 standard-library MCP plugin for normalizing keyboard shortcuts and multi-step chords, auditing conflicts across OS and browser boundaries, translating Mac <-> Win/Linux keybindings, and exporting Markdown or zero-CDN HTML cheat sheets.

### Tools

- `normalize_keybinding`: Parse modifier aliases (`Cmd`, `⌘`, `Option`, `⌥`, `Ctrl`, `Control`, `Shift`, `⇧`, `Meta`, `Win`, `CmdOrCtrl`) and key aliases (`Esc`, `Return`, `ArrowUp`, `Spacebar`, etc.) into canonical chords with macOS and Win/Linux display forms.
- `audit_shortcut_conflicts`: Detect `exact`, `prefix` (multi-chord shadowing), `os_reserved`, and `browser_reserved` conflicts across scoped contexts, computing a health score (0–100).
- `translate_keybindings`: Convert shortcut lists between `mac`, `win`, and `linux` conventions.
- `export_cheatsheet`: Export categorized shortcut cheat sheets in `markdown` or self-contained zero-CDN accessible `html` format with `<kbd>` keycaps.

### CLI Usage

```bash
python -m src.kbd_shortcut_audit --list-tools
python -m src.kbd_shortcut_audit --tool normalize_keybinding --args '{"binding":"CmdOrCtrl+Shift+P","target_os":"mac"}'
python -m src.kbd_shortcut_audit --tool audit_shortcut_conflicts --args '{"bindings":[{"command":"save","key":"Ctrl+S"},{"command":"search","key":"Ctrl+K"},{"command":"keys","key":"Ctrl+K Ctrl+S"}],"target_os":"win"}'
python -m src.kbd_shortcut_audit --tool translate_keybindings --args '{"bindings":[{"command":"palette","key":"Cmd+Shift+P"}],"source_os":"mac","target_os":"win"}'
python -m src.kbd_shortcut_audit --tool export_cheatsheet --args '{"bindings":[{"command":"save","key":"Mod+S","category":"File","description":"Save document"}],"format":"markdown"}'
```

---

## 中文说明

纯 Python 3.12 标准库实现的键盘快捷键与组合键冲突审计器，零外部依赖、零 CDN 资源。

### 工具列表

- `normalize_keybinding`：规范化多平台修饰键与按键别名（含符号形式与 `CmdOrCtrl`），支持多段组合键解析。
- `audit_shortcut_conflicts`：检测同上下文或全局范围下的精确冲突（`exact`）、前缀遮蔽（`prefix`）、系统保留键（`os_reserved`）及浏览器保留键（`browser_reserved`），并计算健康分。
- `translate_keybindings`：在 `mac` 与 `win` / `linux` 之间批量转换快捷键。
- `export_cheatsheet`：按分类导出 Markdown 表格或零 CDN、自包含、支持 `<kbd>` 键帽渲染的无障碍 HTML 速查表。

### 命令行用法

```bash
python -m src.kbd_shortcut_audit --list-tools
python -m src.kbd_shortcut_audit --tool normalize_keybinding --args '{"binding":"CmdOrCtrl+Shift+P","target_os":"mac"}'
python -m src.kbd_shortcut_audit --tool audit_shortcut_conflicts --args '{"bindings":[{"command":"quit","key":"Cmd+Q"}],"target_os":"mac"}'
```

### License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
