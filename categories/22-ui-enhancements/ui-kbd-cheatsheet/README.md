# Interactive Shortcut Cheat-Sheet HTML Gen (`ui-kbd-cheatsheet`)

零脚本键盘快捷键速查表 HTML 生成器。

Pure Python 3.12 stdlib generator compiling categorized keyboard shortcuts into crisp, printable, zero-CDN HTML cheat sheets using semantic `<kbd>` keycaps with cross-OS glyph translation (`mac` `⌘/⌥/⇧/⌃` vs `win`/`linux` `Ctrl/Alt/Shift/Win`), conflict detection, and Markdown export.

纯 Python 3.12 标准库快捷键速查表生成器，将分组快捷键编译为零外部 CDN、可打印的语义化 `<kbd>` HTML 速查卡片，支持 macOS 与 Windows/Linux 键位符号转换、冲突检测与 Markdown 导出。

## MCP Tools / 工具列表

1. **`format_keycap_combo`**: Normalizes a shortcut string (e.g. `Mod+Shift+P`) into platform-specific tokens and HTML `<kbd>` markup for `mac`, `win`, or `linux`.
   将快捷键组合规范化为 `mac`/`win`/`linux` 平台按键符号与语义 `<kbd>` HTML。
2. **`detect_shortcut_duplicates`**: Scans categorized shortcuts for exact normalized duplicate bindings within the same platform and scope.
   检测同平台与同作用域下的重复快捷键绑定冲突。
3. **`render_cheatsheet_html`**: Compiles categorized shortcut lists into a responsive, printable, zero-CDN HTML cheat sheet with light/dark polarity and CSS `@media print` styling.
   编译输出响应式的零外部 CDN HTML 快捷键速查表，内置打印样式与明暗主题。
4. **`export_cheatsheet_markdown`**: Exports a clean bilingual-ready Markdown table comparing macOS and Windows/Linux bindings side by side.
   导出并排对比 macOS 与 Windows/Linux 按键的 Markdown 表格。

## CLI Usage / 命令行用法

```bash
python -m src.ui_kbd_cheatsheet --list-tools
python -m src.ui_kbd_cheatsheet --tool format_keycap_combo --args '{"combo":"Mod+Shift+P","os":"mac"}'
python -m src.ui_kbd_cheatsheet --tool render_cheatsheet_html --args '{"title":"Editor Keys","groups":[{"category":"File","items":[{"keys":"Mod+S","action":"Save"}]}]}'
python -m src.ui_kbd_cheatsheet --tool export_cheatsheet_markdown --args '{"title":"Keys","groups":[{"category":"Edit","items":[{"keys":"Mod+Z","action":"Undo"}]}]}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community
