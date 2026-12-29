# remote-env-schema

**Typed Deployment Config Schema Validator** / **部署环境配置强类型契约校验器**

Pure Python 3.12 stdlib plugin (`superai-remote-env-schema`, category `远程与移动端`, mode `local_bridge`) for validating deployment key-value configurations against typed schemas with redaction-safe errors and environment diffs.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `validate_env_config` | Validate config mappings against typed rules without echoing secret values. | 按强类型契约校验配置项，错误信息永不回显敏感值。 |
| `parse_kv_lines` | Parse in-memory `KEY=VALUE` lines with duplicate and syntax detection. | 解析内存中的 `KEY=VALUE` 文本并识别重复键与语法异常。 |
| `diff_env_configs` | Compare two config snapshots while redacting secret-marked keys. | 对比两份配置快照并对敏感字段执行脱敏标记。 |
| `generate_schema_docs_md` | Emit a Markdown contract reference table from a typed schema. | 从类型契约生成 Markdown 配置项参考文档。 |

## CLI Usage / 命令行用法

```bash
python -m src.remote_env_schema --list-tools
python -m src.remote_env_schema --tool validate_env_config --args '{"schema": {"PORT": {"type": "int", "min": 1, "max": 65535, "required": true}}, "config": {"PORT": "8080"}}'
```

## Testing / 测试

```bash
python -m pytest -q
```
