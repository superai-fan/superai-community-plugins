# mobile-bw-budget

**Mobile Network Payload & Latency Budgeter / 移动端弱网载荷与时延预算器**

Pure Python 3.12 stdlib plugin that models mobile network load times (DNS/TCP/TLS handshakes, RTT penalties, and transfer throughput) across `3g_slow`, `3g_fast`, `4g_slow`, `4g_fast`, and `5g_mid` profiles, audits resource manifests against byte/time budgets, and recommends compression and chunking plans.

纯 Python 3.12 标准库插件：针对 `3g_slow`、`3g_fast`、`4g_slow`、`4g_fast` 与 `5g_mid` 网络画像建立 DNS/TCP/TLS 握手、RTT 与吞吐传输时延模型，审计资源清单是否超出字节或时间预算，并输出压缩与分片优化建议。

## Tools / 工具清单

| Tool | Description (EN / ZH) |
| --- | --- |
| `evaluate_asset_budget` | Audit a list of web/mobile assets against per-type byte limits and target load-time budget. / 审计移动端资源清单是否超出分类型字节预算及目标加载时长。 |
| `estimate_network_waterfall` | Simulate connection handshakes, RTT, and transfer time across 3G/4G/5G profiles with comparison table. / 模拟 3G/4G/5G 网络画像下的握手、RTT 与传输耗时并输出对比表。 |
| `recommend_optimizations` | Generate prioritized compression (Brotli/gzip), image transcoding, and JS chunking recommendations. / 给出按收益排序的 Brotli/gzip 压缩、图片转码及 JS 分片优化建议。 |
| `plan_payload_chunks` | Compute optimal request chunk sizes and parallel wave count for large uploads/downloads on constrained links. / 计算弱网大载荷的最优分片大小、分片数量与并发波次估算。 |

## CLI Usage / 命令行用法

```bash
python -m src.mobile_bw_budget --list-tools

python -m src.mobile_bw_budget --tool evaluate_asset_budget --args '{"network":"4g_slow","budget_ms":2500,"assets":[{"name":"app.js","type":"js","bytes":420000,"compressed":false},{"name":"hero.png","type":"image","bytes":380000}]}'
```

## Testing / 测试

```bash
python -m pytest -q
```
