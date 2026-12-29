# Event State Replay Simulator / 事件溯源状态回放模拟器

Pure-Python 3.12 stdlib event-sourced state reducer, snapshot time-travel debugger, revision differ, and invariant verifier.
纯 Python 3.12 标准库事件溯源状态归约器、快照时光回溯调试、版本差异对比与不变量校验插件。

- Homepage: <https://superai.fan/plugins/state-diff-replay>
- License: MIT

## Features / 核心功能

- **Deterministic Event Reduction**: Supports `set`, `increment`, `delete`, `append`, and `merge` domain events with monotonic version checks.
  **确定性事件归约**：支持设置、增减、删除、追加与合并操作并校验单调递增版本号。
- **Snapshot Time-Travel**: Reconstructs entity state at any historical version using nearest prior snapshot plus delta replay.
  **快照时光回溯**：利用最近前置快照叠加增量事件快速重建任意历史版本状态。
- **Revision Diff & Invariants**: Deep diffs any two revisions and checks `non_negative`, `required_keys`, and `enum` invariants.
  **版本差异与不变量校验**：深度对比两个状态版本并检验非负、必填与枚举约束。
- **Snapshot Compaction**: Compacts event streams into SHA-256 checksummed snapshots with compression metrics.
  **快照压缩**：将历史事件流折叠为带 SHA-256 校验和的紧凑快照。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `replay_events` | Apply ordered domain events with periodic snapshots and invariant checks. |
| `time_travel_at` | Reconstruct state at `target_version` from snapshots and events. |
| `diff_revisions` | Compute added, removed, and changed fields between two state snapshots. |
| `verify_event_stream` | Check monotonic versions, duplicates, gaps, and invariant compliance. |
| `compact_snapshot` | Compact events into a SHA-256 checksummed snapshot with ratio stats. |

## CLI Usage / 命令行用法

```bash
python -m src.state_diff_replay --list-tools
python -m src.state_diff_replay --tool replay_events --args '{"events": [{"version": 1, "op": "set", "key": "balance", "value": 100}, {"version": 2, "op": "increment", "key": "balance", "value": -25}]}'
```

## Python API Example / Python 调用示例

```python
from src.state_diff_replay import handle_tool

events = [
    {"version": 1, "op": "set", "key": "count", "value": 10},
    {"version": 2, "op": "increment", "key": "count", "value": 5},
]
out = handle_tool("replay_events", {"events": events})
print(out["ok"], out["result"]["state"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
