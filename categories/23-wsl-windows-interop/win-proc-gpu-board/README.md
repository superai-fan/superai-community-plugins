# Win Proc & GPU Board / 进程与 GPU 显存看板

Pure Python 3.12 stdlib analyzer for exported process and GPU memory snapshots (JSON or CSV). Performs zero host probing and invokes no external binaries.

纯 Python 3.12 标准库插件，用于离线分析导出的进程与 GPU 显存指标快照（支持 JSON 与 CSV）。不进行任何主机探测，也不调用外部进程。

- Homepage: <https://superai.fan>
- Source: <https://github.com/superai-fan>
- License: MIT

## Tools / 工具列表

1. **`analyze_snapshot`**: Parse JSON/CSV metrics snapshots, rank top RAM and VRAM consumers, spot idle or zombie candidates, and emit threshold alerts.
2. **`render_utilization_board`**: Generate a Markdown utilization table with Unicode bars and/or a self-contained SVG horizontal bar board.
3. **`diff_snapshots`**: Compare baseline and current snapshots to report RAM/VRAM deltas, new heavy processes, and exited processes.

## CLI Usage / 命令行用法

```bash
python src/win_proc_gpu_board.py --list-tools
python src/win_proc_gpu_board.py --tool analyze_snapshot --args '{"snapshot":"[{\"pid\":1,\"name\":\"py\",\"ram_mb\":512,\"cpu_pct\":12}]"}'
```
