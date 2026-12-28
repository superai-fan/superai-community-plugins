# win-line-bom-fix — UTF-8 BOM, CRLF & Trailing-Space Doctor / UTF-8 BOM 换行符与行尾空白体检修复器

Clean-room, zero-dependency Python 3.12 MCP plugin that inspects and normalizes text buffers for UTF-8 BOM markers, mixed CRLF/LF/CR line endings, trailing whitespace, and missing final newlines across Windows and WSL workflows.

无外部依赖的纯 Python 3.12 MCP 插件，用于检测与修复跨 Windows/WSL 文本中的 UTF-8 BOM 头、混用 CRLF/LF/CR 换行符、行尾空白与缺失末尾换行，并输出精确统计信息。

## Tools / 工具列表

| Tool | Description (EN / ZH) |
|------|----------------------|
| `inspect_text_hygiene` | Analyze text for UTF-8 BOM, CRLF/LF/CR counts, mixed endings, trailing spaces, tab lines, and missing final newline. / 检测文本中的 UTF-8 BOM、CRLF/LF/CR 数量、混用换行、行尾空白与末尾换行缺失。 |
| `normalize_text_hygiene` | Strip or add BOM, convert line endings (`lf` or `crlf`), trim trailing whitespace, and enforce final newline with exact diff stats. / 移除或添加 BOM、统一换行符（`lf`/`crlf`）、裁剪行尾空白并补齐末尾换行。 |
| `batch_audit_buffers` | Audit multiple named text buffers in a single call and report per-file status and aggregate counts. / 批量审计多个命名文本缓冲区并输出单文件状态与汇总统计。 |
| `recommend_eol_policy` | Recommend ideal line-ending and BOM policy (`lf`/`crlf`, `bom`) for a file extension or basename. / 按文件扩展名或文件名推荐跨系统最佳换行符与 BOM 策略。 |

## CLI Usage / 命令行用法

```bash
python -m src.win_line_bom_fix --list-tools

python -m src.win_line_bom_fix --tool inspect_text_hygiene --args '{"text":"hello  \r\nworld\n","filename":"run.sh"}'

python -m src.win_line_bom_fix --tool normalize_text_hygiene --args '{"text":"\ufeffa \r\nb","target_eol":"lf","strip_bom":true}'

python -m src.win_line_bom_fix --tool batch_audit_buffers --args '{"files":{"a.py":"x = 1\n","b.sh":"echo hi\r\n"}}'

python -m src.win_line_bom_fix --tool recommend_eol_policy --args '{"filename":"deploy.ps1"}'
```
