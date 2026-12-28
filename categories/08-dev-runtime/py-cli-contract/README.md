# Python Argparse CLI Contract QA (`py-cli-contract`)

Pure-Python AST `argparse` CLI contract auditor and Markdown usage table generator, zero network calls, zero third-party dependencies.

纯 Python AST `argparse` 命令行契约审计与 Markdown 用法表生成工具，零网络调用，零第三方依赖。

## Features / 功能特性

- **AC001 Missing `help=` Text**: Flags `add_argument()` options omitting user-facing help documentation.
- **AC002 Inconsistent Flag Casing**: Flags `--snake_case` options or mixed casing (`--dryRun`) instead of standard `--kebab-case`.
- **AC003 Duplicate Option Flag**: Detects identical flags registered more than once on the parser.
- **AC004 Missing `type=` on Value Option**: Advises explicit `type=` when neither `action=` nor `choices=` is provided.
- **AC005 Required Option With Default**: Flags nonsensical `required=True, default=...` definitions.
- **AC006 Missing Parser Description**: Flags `ArgumentParser()` calls without a `description=` string.
- **Markdown Usage Table Generator**: Emits a crisp table of flags, types, defaults, required status, and help strings.

## Tools / 工具列表

| Tool | Description / 说明 |
|------|--------------------|
| `audit_cli_contract` | Run AC001–AC006 AST checks on an `argparse` CLI module and return score. |
| `extract_cli_options` | Extract structured flag definitions, defaults, choices, types, and help strings. |
| `generate_usage_table` | Render a Markdown CLI reference table directly from AST-parsed options. |
| `check_flag_consistency` | Audit flag naming style (`kebab-case` vs `snake_case`) and duplicate flags. |
| `audit_cli_batch` | Scan multiple `{path, source}` CLI modules and rank contract scores. |

## CLI Usage / 命令行用法

```bash
python -m src.py_cli_contract --list-tools
python -m src.py_cli_contract --tool generate_usage_table --args '{"source": "import argparse\np = argparse.ArgumentParser(description=\"Demo\")\np.add_argument(\"--max-items\", type=int, default=10, help=\"Item limit\")\n"}'
```

## Python API Example / Python API 示例

```python
from src import PLUGIN_ID, handle_tool

code = """
import argparse

parser = argparse.ArgumentParser()
parser.add_argument("--dry_run", action="store_true")
parser.add_argument("--count")
"""

res = handle_tool("audit_cli_contract", {"source": code})
assert res["ok"] is True
print(PLUGIN_ID, res["result"]["score"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
