# Bilingual Release Note Checker / 双语发布说明对齐校验器

Pure-Python 3.12 stdlib EN/ZH release-note parity checker, glossary drift detector, and side-by-side bilingual formatter.
纯 Python 3.12 标准库离线中英双语发布说明校验插件，支持章节/条目/版本号对齐、术语一致性检测与并排排版输出。

- Homepage: <https://superai.fan/plugins/release-note-i18n>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Section & Token Parsing**: Parse Markdown headings, bullet items, SemVer version tokens, breaking-change flags, and security markers.
  **章节与标记解析**：提取标题、列表项、语义化版本号、破坏性变更与安全修复标记。
- **EN/ZH Parity Check**: Verify matched section counts, bullet counts, version tokens, and breaking/security flags between English and Chinese notes.
  **双语对齐校验**：比对中英文版本的章节数、条目数、版本号及关键风险标记。
- **Glossary Drift Detection**: Verify approved EN-to-ZH terminology mappings inside the translated release notes.
  **术语漂移检测**：确保双语版本遵循统一术语表。
- **Side-by-Side Formatter**: Render aligned publishable Markdown tables pairing English and Chinese items.
  **并排排版输出**：生成可直接发布的中英对照 Markdown 表格或堆叠文本。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `parse_release_note_sections` | Parse headings, bullets, version tokens, and breaking/security markers. |
| `check_bilingual_parity` | Check structural, version-token, and marker parity between EN and ZH notes. |
| `check_glossary_drift` | Verify approved EN-to-ZH glossary translations in Chinese release notes. |
| `score_translation_parity` | Compute weighted 0–100 bilingual parity score and grade (`A`–`F`). |
| `render_side_by_side_notes` | Render aligned EN/ZH release notes as Markdown table or stacked layout. |

## CLI Usage / 命令行用法

```bash
python -m src.release_note_i18n --list-tools
python -m src.release_note_i18n --tool parse_release_note_sections --args '{"markdown": "## Features\n- Added v1.2.0 batch mode.\n"}'
```

## Python API Example / Python 调用示例

```python
from src.release_note_i18n import handle_tool

en = "## Features\n- Added batch mode in v1.2.0.\n"
zh = "## 新功能\n- 在 v1.2.0 中新增批处理模式。\n"
out = handle_tool("check_bilingual_parity", {"en_markdown": en, "zh_markdown": zh})
print(out["ok"], out["result"]["parity_ok"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
