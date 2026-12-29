# remote-health-qa

**Healthcheck & Readiness Probe Config QA / 服务存活探针与就绪阈值配置审计器**

Pure Python 3.12 stdlib plugin that audits declarative container and remote-service `liveness`, `readiness`, and `startup` probe configurations. Flags `timeout >= period`, flapping restart risks, premature-kill windows shorter than boot time, slow traffic draining, and external-dependency checks accidentally placed inside liveness probes.

纯 Python 3.12 标准库插件：审计容器与远程服务的 `liveness`、`readiness` 与 `startup` 探针配置，检测超时大于等于周期、抖动误杀、启动时间超过容忍窗口、摘流过慢及存活探针误检外部依赖等风险。

## Tools / 工具清单

| Tool | Description (EN / ZH) |
| --- | --- |
| `audit_probe_config` | Validate liveness, readiness, and startup probe timings, thresholds, and dependency isolation. / 校验三类探针周期、超时、失败阈值与外部依赖隔离策略。 |
| `compute_probe_timelines` | Compute exact worst-case boot allowance, failure detection time, and recovery drain time. / 计算最大启动容忍时间、故障摘流时间、强杀时间与恢复时间。 |
| `simulate_probe_sequence` | Simulate probe health outcomes (`ok`/`fail`) to verify transition steps and flapping counts. / 模拟连续探针结果序列下的状态切换轨迹与抖动次数。 |
| `recommend_probe_preset` | Emit recommended probe presets for `fast_api`, `jvm_service`, or `batch_worker` workloads. / 为 `fast_api`、`jvm_service` 或 `batch_worker` 服务类型生成推荐探针模板。 |

## CLI Usage / 命令行用法

```bash
python -m src.remote_health_qa --list-tools

python -m src.remote_health_qa --tool recommend_probe_preset --args '{"workload":"fast_api","expected_boot_sec":8}'
```

## Testing / 测试

```bash
python -m pytest -q
```
