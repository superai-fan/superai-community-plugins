# Line Ending Doctor / 行尾符与编码体检医生

Pure Python 3.12 stdlib auditor for cross-platform text encodings and line endings (CRLF / LF / CR / mixed) across Windows and WSL repositories.

纯 Python 3.12 标准库文本编码与行尾符体检插件，面向 Windows 与 WSL 混用仓库，提供 BOM 检测、规范化配置生成与无损修复计划。

- Homepage: <https://superai.fan>
- Source: <https://github.com/superai-fan>
- License: MIT

## Tools / 工具列表

1. **`audit_files`**: Inspect a list of file payloads (`content` or `content_base64`) for encoding, BOM, binary null bytes, EOL counts, mixed endings, and missing final newlines.
2. **`generate_config`**: Emit `.editorconfig` and/or `.gitattributes` templates tuned for mixed Windows + WSL teams.
3. **`plan_normalization`**: Produce a dry-run normalization plan against extension-aware EOL policies, with byte deltas and optional preview text.

## CLI Usage / 命令行用法

```bash
python src/line_ending_doctor.py --list-tools
python src/line_ending_doctor.py --tool generate_config --args '{"target":"both","default_eol":"lf"}'
```
