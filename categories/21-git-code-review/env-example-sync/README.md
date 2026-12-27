# Code Config Keys vs Env-Template Sync QA (`env-example-sync`)

代码配置键与环境变量模板对齐质检器 — Pure Python stdlib MCP plugin scanning Python and JS/TS source code for environment variable reads and reconciling them against `env.example` templates to catch missing keys, unused template entries, and placeholder/comment hygiene gaps.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `extract_code_env_keys` | Extract referenced config keys from Python and JS/TS source files (`getenv`, `environ`, JS runtime env lookups). | 从 Python 与 JS/TS 源码中提取读取的环境变量键与位置信息。 |
| `parse_env_template` | Parse `env.example` template text capturing keys, defaults, inline comments, and duplicate keys. | 解析 `env.example` 模板中的键名、默认值、注释说明与重复定义。 |
| `audit_env_sync` | Reconcile code references against `env.example` to find missing, stale, and undocumented keys. | 比对代码引用与 `env.example` 模板，识别缺失、冗余与缺注释配置键。 |
| `generate_missing_template_block` | Render starter `env.example` entries for keys referenced in code but missing from template. | 为代码中引用但模板缺失的变量生成可直接追加的 `env.example` 片段。 |

## CLI Usage / 命令行用法

```bash
python -m src.env_example_sync --list-tools
python -m src.env_example_sync --tool audit_env_sync --args '{"sources":{"app.py":"import os\nx = os.getenv(\"APP_PORT\", \"8080\")\n"},"env_template":"APP_MODE=dev\n"}'
```

## Testing / 运行测试

```bash
python -m pytest -q
```

## Zero-Trust Notes / 零信任说明

- Pure Python 3.12 standard library only (`argparse`, `json`, `re`, `typing`).
- Pure text analysis; zero access to real runtime environment variables, filesystem, or network.
