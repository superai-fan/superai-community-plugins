# cross-os-test-qa — Cross-Platform Path/OS Assumption AST QA / 跨平台源码路径分隔符与系统假设 AST 审计器

Clean-room, zero-dependency Python 3.12 MCP plugin using stdlib `ast` to audit Python source snippets for cross-platform portability risks across Windows and WSL Linux.

无外部依赖的纯 Python 3.12 MCP 插件，使用标准库 `ast` 扫描 Python 源码中的跨平台可移植性风险，覆盖硬编码斜杠分割、缺失 `encoding="utf-8"`、硬编码 `/tmp` 路径、大小写假设与 POSIX 专属调用。

## Tools / 工具列表

| Tool | Description (EN / ZH) |
|------|----------------------|
| `audit_python_portability` | Run AST portability checks on a single Python module source string. / 对单个 Python 模块源码执行跨平台 AST 可移植性审计。 |
| `audit_encoding_calls` | Specifically inspect `open()`, `read_text()`, `write_text()`, and `TextIOWrapper()` calls for explicit `encoding=`. / 专项审计文件读写调用是否显式指定了 `encoding=` 参数。 |
| `batch_audit_sources` | Audit multiple named Python modules and aggregate findings, scores, and failing modules. / 批量审计多个命名 Python 模块并汇总告警、评分与失败列表。 |
| `explain_portability_rule` | Return bilingual explanation and safe replacement advice for a rule code or all rules. / 返回指定规则或全部规则的双语说明与可移植替换建议。 |

## CLI Usage / 命令行用法

```bash
python -m src.cross_os_test_qa --list-tools

python -m src.cross_os_test_qa --tool audit_python_portability --args '{"source":"data = open(\"a.txt\").read()\nparts = p.split(\"/\")\n","filename":"demo.py"}'

python -m src.cross_os_test_qa --tool audit_encoding_calls --args '{"source":"from pathlib import Path\ntxt = Path(\"f\").read_text()\n"}'

python -m src.cross_os_test_qa --tool batch_audit_sources --args '{"files":{"ok.py":"txt = open(\"a\", encoding=\"utf-8\").read()\n","bad.py":"p = \"/tmp/out.txt\"\n"}}'

python -m src.cross_os_test_qa --tool explain_portability_rule --args '{"code":"MISSING_ENCODING"}'
```
