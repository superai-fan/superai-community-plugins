# Clip Sync Formatter / 剪贴板跨系统格式化器

Pure Python 3.12 stdlib text payload normalizer for cross-OS clipboard workflows between Windows and WSL. Operates strictly on passed text payloads with zero clipboard hooks or host APIs.

纯 Python 3.12 标准库文本规范化插件，用于 Windows 与 WSL 之间的剪贴板文本处理。仅处理传入的文本载荷，不调用任何剪贴板钩子或系统监听 API。

- Homepage: <https://superai.fan>
- Source: <https://github.com/superai-fan>
- License: MIT

## Tools / 工具列表

1. **`normalize_text`**: Convert line endings (`lf`/`crlf`/`cr`/`preserve`), strip UTF-8 BOM, fold smart quotes/dashes/non-breaking spaces, trim trailing spaces, optionally mask secret tokens, and enforce byte size caps.
2. **`transform_format`**: Convert text between TSV/CSV Markdown tables, plain text from HTML/Markdown, pretty JSON, and bullet/numbered lists.
3. **`inspect_clipboard_text`**: Analyze a text payload for BOM, line-ending counts, smart punctuation, trailing whitespace, and secret-like pattern counts without exposing raw values.

## CLI Usage / 命令行用法

```bash
python src/clip_sync_formatter.py --list-tools
python src/clip_sync_formatter.py --tool normalize_text --args '{"text":"hello\r\nworld","eol":"lf"}'
```
