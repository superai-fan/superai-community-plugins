# remote-env-matrix

**Multi-Host Fleet Inventory & Drift Auditor / 多主机配置清单与漂移审计器**

Pure Python 3.12 stdlib plugin that compares declarative host/container inventory snapshots across environments. Detects package version drift, environment key/value divergence, unexpected open ports, runtime version mismatches, builds comparison matrices, and generates ordered remediation plans with secret-safe masking.

纯 Python 3.12 标准库插件：比对跨环境声明式主机与容器清单快照，检测软件包版本、环境变量、开放端口及运行时版本漂移，输出矩阵视图与按优先级排序的收敛修复计划（自动脱敏敏感键值）。

## Tools / 工具清单

| Tool | Description (EN / ZH) |
| --- | --- |
| `detect_fleet_drift` | Compare host snapshots against an explicit baseline or fleet majority consensus to report all drift items. / 相对显式基线或集群多数派共识对比快照，输出完整漂移清单与一致性得分。 |
| `build_env_matrix` | Build a tabular matrix comparing runtimes, packages, env keys, and ports across every host in the fleet. / 构建跨主机矩阵视图，横向对照运行时、软件包、环境变量与监听端口。 |
| `build_remediation_plan` | Convert drift findings into an ordered, wave-grouped remediation plan with rollback verification hints. / 将漂移项转化为分批次、按优先级排序的修复计划与核验提示。 |
| `audit_port_exposure` | Flag unexpected or duplicate exposed ports against an optional allow-listed service port policy. / 根据端口白名单策略审计非预期暴露端口及高危管理端口。 |

## CLI Usage / 命令行用法

```bash
python -m src.remote_env_matrix --list-tools

python -m src.remote_env_matrix --tool detect_fleet_drift --args '{"hosts":[{"hostname":"node-a.example.test","env_name":"prod","runtime":"python 3.12.4","packages":{"openssl":"3.0.14"},"env":{"LOG_LEVEL":"INFO"},"ports":[443]},{"hostname":"node-b.example.test","env_name":"prod","runtime":"python 3.11.9","packages":{"openssl":"3.0.12"},"env":{"LOG_LEVEL":"DEBUG"},"ports":[443,8080]}]}'
```

## Testing / 测试

```bash
python -m pytest -q
```
