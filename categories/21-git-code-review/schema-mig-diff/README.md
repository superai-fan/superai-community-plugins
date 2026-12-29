# JSON-Schema & OpenAPI Breaking-Change Gate (`schema-mig-diff`)

JSON Schema 与接口契约破坏性变更门禁 — Pure Python stdlib MCP plugin recursively comparing two JSON Schema contract objects to detect breaking changes (removed properties, narrowed types, newly required fields, removed enum values, tightened numeric/length bounds) versus backward-compatible additions.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `diff_json_schemas` | Recursively diff old vs new JSON Schema objects classifying breaking vs compatible changes. | 递归对比前后两版 JSON Schema，区分破坏性与兼容变更。 |
| `evaluate_contract_gate` | Emit a pass/block compatibility gate decision and recommended SemVer bump. | 输出通过/阻塞契约门禁判定与推荐 SemVer 版本升级级别。 |
| `check_enum_and_bounds` | Focused check for removed enum literals and tightened min/max/length constraints. | 专注检测枚举值移除与数值/长度边界收缩风险。 |
| `render_schema_diff_md` | Render a Markdown contract-diff report highlighting breaking paths. | 生成高亮破坏性路径的 Markdown 契约差异报告。 |

## CLI Usage / 命令行用法

```bash
python -m src.schema_mig_diff --list-tools
python -m src.schema_mig_diff --tool evaluate_contract_gate --args '{"old_schema":{"type":"object","properties":{"a":{"type":"string"}}},"new_schema":{"type":"object","required":["a"],"properties":{"a":{"type":"string"}}}}'
```

## Testing / 运行测试

```bash
python -m pytest -q
```

## Zero-Trust Notes / 零信任说明

- Pure Python 3.12 standard library only (`argparse`, `json`, `typing`).
- Pure JSON Schema comparison; zero network or subprocess access.
