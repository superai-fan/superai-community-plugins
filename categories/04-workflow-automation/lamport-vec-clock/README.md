# Lamport & Vector Clock Analyzer (`superai-lamport-vec-clock`)

Pure-stdlib analyzer for distributed Lamport scalar clocks, Vector Clocks, happens-before DAGs, and concurrent conflict detection.

纯标准库分布式 Lamport 标量时钟、向量时钟、happens-before 因果图与并发冲突检测工具。

## Features / 功能特性

- **Lamport Clock Replay / Lamport 时钟回放**: Assigns scalar logical timestamps across local, send, and receive events with deterministic tie-breaking.
- **Vector Clock Replay / 向量时钟回放**: Computes exact vector timestamps per event and constructs the happens-before DAG.
- **Pairwise Vector Compare / 向量时间戳比较**: Classifies pairs as `before`, `after`, `equal`, or `concurrent` (conflict).
- **Concurrency & Conflict Detection / 并发冲突检测**: Lists all concurrent event pairs across distinct nodes sharing keys or resources.
- **Causal Gap Check / 因果缺口检测**: Detects receive events referencing missing send IDs or vector entries ahead of observed sends.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `assign_lamport_clocks` | Compute Lamport timestamps for distributed events | 为分布式事件计算 Lamport 逻辑时间戳 |
| `assign_vector_clocks` | Compute Vector Clocks and happens-before edges | 计算向量时钟与 happens-before 因果边 |
| `compare_vector_clocks` | Classify two vectors as before/after/concurrent | 判定两个向量时钟的先后或并发关系 |
| `find_concurrent_pairs` | Detect concurrent pairs and shared-key conflicts | 检测并发事件对及共享键冲突 |
| `check_causal_gaps` | Identify dangling receives and vector clock gaps | 识别悬空接收事件与因果缺口 |

## CLI Usage / 命令行用法

```text
python -m src.lamport_vec_clock --list-tools
python -m src.lamport_vec_clock --tool compare_vector_clocks --args '{"left":{"n1":2,"n2":1},"right":{"n1":1,"n2":2}}'
```

## Python API Example / Python 调用示例

```python
from lamport_vec_clock import handle_tool

events = [
    {"id": "e1", "node": "n1", "type": "send"},
    {"id": "e2", "node": "n2", "type": "local"},
    {"id": "e3", "node": "n2", "type": "recv", "from_event": "e1"},
]
print(handle_tool("assign_vector_clocks", {"events": events})["result"]["events"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
