# win-wsl-utf8-qa — Cross-OS Encoding, UTF-8 & Locale Auditor / 跨系统文件编码 UTF-8 与区域设置审计器

Clean-room, zero-dependency Python 3.12 MCP plugin that inspects declarative locale/encoding manifests (`LANG`, `LC_ALL`, `PYTHONUTF8`, `PYTHONIOENCODING`) and hex byte samples for non-UTF-8 sequences and BOM hazards across Windows and WSL.

无外部依赖的纯 Python 3.12 MCP 插件，用于检查跨 Windows 与 WSL 的 `LANG`、`LC_ALL`、`PYTHONUTF8`、`PYTHONIOENCODING` 区域设置清单，并对十六进制字节样本执行 UTF-8 有效性及 BOM 检测。

## Tools / 工具列表

| Tool | Description (EN / ZH) |
|------|----------------------|
| `audit_locale_env` | Audit `LANG`, `LC_ALL`, `LC_CTYPE`, `PYTHONUTF8`, and `PYTHONIOENCODING` settings for UTF-8 safety across host and WSL. / 审计区域设置与 Python 编码环境变量的跨系统 UTF-8 安全性。 |
| `inspect_byte_sample` | Analyze a hex byte sample string to detect UTF-8/UTF-16/UTF-32 BOM headers, NUL bytes, and UTF-8 decode validity. / 分析十六进制字节样本中的 BOM 头、NUL 字节与 UTF-8 解码有效性。 |
| `audit_encoding_manifest` | Audit a `{path: {encoding, bom, hex_sample}}` manifest for legacy encodings (`cp1252`, `gbk`, `latin-1`) and BOM hazards. / 审计多文件编码清单中的遗留编码与 BOM 隐患。 |
| `recommend_utf8_env` | Emit recommended UTF-8 environment exports for `wsl` or `windows` runtimes. / 输出面向 `wsl` 或 `windows` 的推荐 UTF-8 环境变量配置。 |

## CLI Usage / 命令行用法

```bash
python -m src.win_wsl_utf8_qa --list-tools

python -m src.win_wsl_utf8_qa --tool audit_locale_env --args '{"env":{"LANG":"C","PYTHONUTF8":"0"},"runtime_os":"wsl"}'

python -m src.win_wsl_utf8_qa --tool inspect_byte_sample --args '{"hex_bytes":"efbbbf68656c6c6f"}'

python -m src.win_wsl_utf8_qa --tool audit_encoding_manifest --args '{"files":{"run.sh":{"encoding":"utf-8-sig"},"legacy.txt":{"encoding":"cp1252"}}}'

python -m src.win_wsl_utf8_qa --tool recommend_utf8_env --args '{"runtime_os":"wsl"}'
```
