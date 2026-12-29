# WSL2 Memory, Swap & CPU Resource Calculator (`wsl-memory-tuner`)

WSL2 内存交换区与核数配额计算器 — pure Python 3.12 stdlib MCP plugin for WSL2 resource planning.

## Overview / 简介

`wsl-memory-tuner` computes balanced `wslconfig` memory, swap, and processor allocations based on host hardware and workload profiles (`general`, `compile`, `containers`, `ml_dev`, `lightweight`). It also audits existing `wslconfig` INI text for host-starvation risks, invalid size units, CRLF endings, and unknown flags, checks OOM headroom for multi-service stacks, and renders clean LF config templates.

本插件纯离线运行（零系统调用、零文件写入），根据宿主机硬件与工作负载画像计算均衡的 `wslconfig` 内存、交换区与处理器配额，支持审计现有 `wslconfig` 文本、评估多服务栈 OOM 余量，并输出规范化 LF 配置模板。

## MCP Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `recommend_wslconfig` | Compute safe memory, swap, and CPU quotas from host RAM, logical CPUs, and workload profile. | 根据宿主机内存、逻辑核数与工作负载画像推荐安全的内存、交换区与 CPU 配额。 |
| `audit_wslconfig` | Parse and audit `wslconfig` INI text for over-allocation, invalid sizes, CRLF, and unrecognized keys. | 解析并审计 `wslconfig` 文本中的超额分配、非法单位、CRLF 与未知字段。 |
| `check_oom_headroom` | Estimate peak RAM demand across planned WSL services and report OOM margin against memory + swap. | 估算计划内 WSL 服务的峰值内存需求，并报告相对内存与交换区的 OOM 余量。 |
| `render_wslconfig` | Generate a validated LF-normalized `[wsl2]` INI configuration snippet. | 生成经校验的 LF 规范化 `[wsl2]` INI 配置片段。 |

## CLI Usage / 命令行用法

```bash
python -m src.wsl_memory_tuner --list-tools

python -m src.wsl_memory_tuner --tool recommend_wslconfig --args '{"host_ram_gb": 32, "host_cpus": 16, "profile": "compile"}'

python -m src.wsl_memory_tuner --tool audit_wslconfig --args '{"content": "[wsl2]\nmemory=28GB\nprocessors=16\nswap=2GB\n", "host_ram_gb": 32, "host_cpus": 16}'

python -m src.wsl_memory_tuner --tool check_oom_headroom --args '{"memory_gb": 16, "swap_gb": 4, "services": [{"name": "build", "peak_gb": 10}, {"name": "db", "peak_gb": 4}]}'

python -m src.wsl_memory_tuner --tool render_wslconfig --args '{"memory_gb": 16, "swap_gb": 4, "processors": 10, "auto_memory_reclaim": "gradual"}'
```
