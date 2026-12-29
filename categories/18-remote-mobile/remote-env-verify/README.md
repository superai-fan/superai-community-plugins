# remote-env-verify

**Deployment Config Parity & Secret-Key Spec / 多环境部署配置对齐与必需键校验器**

Pure Python 3.12 stdlib plugin that audits declarative deployment configuration manifests across `dev`, `staging`, and `prod` environments against a required schema specification. Catches missing required keys, type mismatches (`int`, `bool`, `url`, `enum`), placeholder values, and unsafe debug flags enabled in `prod`, while masking sensitive values automatically.

纯 Python 3.12 标准库插件：对照必需键 Schema 审计 `dev`、`staging` 与 `prod` 多环境部署配置，检测缺键、类型不符、占位符残留与生产调试开关风险，并自动对敏感键值脱敏输出。

## Tools / 工具清单

| Tool | Description (EN / ZH) |
| --- | --- |
| `validate_env_manifest` | Validate a single environment config dict against required key types, enums, and prod safety rules. / 按必需键类型、枚举及生产安全规则校验单环境配置对象。 |
| `compare_env_parity` | Compare key coverage across `dev`/`staging`/`prod` to flag missing, extra, or drifted keys (masked). / 横向对比多环境键覆盖率，标记缺失、多余与敏感值已脱敏的差异键。 |
| `generate_env_template` | Emit a safe documented `config_template` text stub from a schema spec with zero real values. / 根据 Schema 生成带注释且不含真实值的安全配置模板文本。 |
| `audit_prod_debug_flags` | Scan a production config dict specifically for unsafe debug/verbose/permissive flags. / 专项扫描生产配置中的调试开关、过细日志等级与宽松策略风险。 |

## CLI Usage / 命令行用法

```bash
python -m src.remote_env_verify --list-tools

python -m src.remote_env_verify --tool audit_prod_debug_flags --args '{"config":{"DEBUG":"true","LOG_LEVEL":"DEBUG","CORS_ALLOW_ALL":"true"}}'
```

## Testing / 测试

```bash
python -m pytest -q
```
