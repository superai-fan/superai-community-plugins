# remote-job-queue

**Async Background Job & Webhook SLA Planner / 远程异步任务队列与吞吐 SLA 规划器**

Pure Python 3.12 stdlib plugin that applies exact M/M/c Erlang-C queuing math and Little's Law (`L = λW`) to plan asynchronous job queues and webhook delivery workers. Computes utilization, queue wait `Wq`, p95 wait proxy, minimum worker counts to satisfy SLA targets, priority-lane starvation checks, and retry-amplification headroom.

纯 Python 3.12 标准库插件：运用精确 M/M/c Erlang-C 排队公式与利特尔法则（`L = λW`）规划异步任务队列与 Webhook 工作池，输出利用率、排队等待时延、SLA 最小并发数求解、优先级队列饥饿检测及重试余量评估。

## Tools / 工具清单

| Tool | Description (EN / ZH) |
| --- | --- |
| `analyze_mmc_queue` | Compute exact Erlang-C wait probability, mean wait `Wq`, system time `W`, `Lq`, and Little's Law `L`. / 计算精确 Erlang-C 排队概率、平均等待 `Wq`、总耗时 `W` 与利特尔队长 `L`。 |
| `size_worker_pool` | Find the minimum worker concurrency keeping mean queue wait and utilization within SLA targets. / 求解满足平均等待与利用率 SLA 的最小工作并发数。 |
| `check_priority_starvation` | Detect low-priority queue starvation across weighted `critical`/`default`/`bulk` lanes. / 检测多优先级队列（`critical`/`default`/`bulk`）中的低优饥饿风险。 |
| `evaluate_retry_headroom` | Assess queue saturation and remaining headroom when transient job retries amplify arrival rate. / 评估任务失败重试放大到达率后的队列饱和度与安全余量。 |

## CLI Usage / 命令行用法

```bash
python -m src.remote_job_queue --list-tools

python -m src.remote_job_queue --tool analyze_mmc_queue --args '{"arrival_rate_per_sec":8.0,"avg_service_ms":250.0,"workers":4}'
```

## Testing / 测试

```bash
python -m pytest -q
```
