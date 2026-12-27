# Cross-OS Terminal & Editor Font Fallback Map (`font-fallback-map`)

跨系统终端与编辑器字体回退映射器 — pure Python 3.12 stdlib MCP plugin for harmonized CJK + Latin + Nerd-symbol font stacks across Windows, WSL, macOS, and Linux.

## Overview / 简介

`font-fallback-map` builds deterministic monospace font fallback stacks covering Latin coding glyphs, Nerd/powerline symbols, and Simplified/Traditional CJK + emoji glyphs across Windows, WSL, macOS, and Linux. It audits custom stacks for missing glyph coverage, duplicate entries, proportional font mistakes, and unquoted multi-word CSS names, and renders ready-to-paste editor, terminal, and CSS configuration snippets.

本插件纯离线运行（零系统扫描、零网络请求），构建跨 Windows、WSL、macOS 与 Linux 的等宽字体回退栈（覆盖拉丁编程字符、Nerd 图标与中文/Emoji），审计自定义字体栈中的字形缺口、重复项、比例字体误用与 CSS 引号遗漏，并生成编辑器、终端与 CSS 配置片段。

## MCP Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `build_fallback_stack` | Build a harmonized Latin + symbol + CJK + emoji monospace fallback stack for a target OS and style preset. | 为指定操作系统与风格预设生成协同一致的拉丁、符号、中文与 Emoji 等宽字体回退栈。 |
| `audit_font_stack` | Audit a custom font stack for duplicates, missing CJK/symbol/generic fallbacks, and proportional font pitfalls. | 审计自定义字体栈中的重复项、缺失中文/符号/通用回退及比例字体误用问题。 |
| `export_editor_config` | Export normalized font stacks as `editor_json`, `terminal_json`, `css`, or `fontconfig_xml` snippets. | 将规范化字体栈导出为 `editor_json`、`terminal_json`、`css` 或 `fontconfig_xml` 片段。 |
| `compare_os_coverage` | Compare glyph coverage (latin, cjk, symbols, emoji) across Windows, WSL, macOS, and Linux stacks. | 对比 Windows、WSL、macOS 与 Linux 字体栈在四大字形覆盖维度上的一致性。 |

## CLI Usage / 命令行用法

```bash
python -m src.font_fallback_map --list-tools

python -m src.font_fallback_map --tool build_fallback_stack --args '{"os_name": "windows", "preset": "nerd_cjk", "primary_latin": "JetBrains Mono"}'

python -m src.font_fallback_map --tool audit_font_stack --args '{"stack": ["Arial", "Consolas", "Consolas"]}'

python -m src.font_fallback_map --tool export_editor_config --args '{"os_name": "linux", "preset": "nerd_cjk", "target_format": "css"}'

python -m src.font_fallback_map --tool compare_os_coverage --args '{"preset": "cjk_clean"}'
```
