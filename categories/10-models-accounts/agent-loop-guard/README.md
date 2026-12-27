# Agent Loop & Thrash Guard / 智能体循环与震荡熔断器

Pure-Python 3.12 stdlib detector for agent action loops and thrashing: identifies exact repeats, alternating oscillations, error-retry storms, and zero-progress stagnation with structured stop/replan interventions.
纯 Python 3.12 标准库智能体循环与震荡熔断检测器，识别完全重复、往复震荡、连续报错风暴及零进展状态停滞并给出干预指令。

- Homepage: <https://superai.fan/plugins/agent-loop-guard>
- License: MIT

## Features / 核心功能

- **Exact & Parameterized Repeat Detection**: Fingerprints `(action, args)` tuples to catch identical consecutive or sliding-window repeat loops.
  **精确重复检测**：对 `(action, args)` 进行指纹计算，识别连续或滑动窗口内重复动作。
- **Oscillation Cycle Detection**: Detects alternating `A->B->A->B` and short periodic cycles (`k <= 4`) across action histories.
  **周期震荡检测**：识别 `A->B->A->B` 等短周期往复震荡模式。
- **Error-Retry Storm Guard**: Flags bursts of consecutive failed steps or repeated identical error signatures.
  **错误重试风暴防护**：监测连续失败或相同错误特征爆发。
- **State Stagnation & Progress Score**: Tracks unique state/observation hashes to measure progress ratio and emit `continue`, `replan`, or `stop` interventions.
  **零进展停滞评估**：追踪唯一状态哈希比例，输出 `continue`、`replan` 或 `stop` 动作建议。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `check_agent_loop` | Run exact repeat, oscillation, error-storm, and stagnation checks with intervention verdict. |
| `detect_oscillation` | Scan an action trace specifically for periodic `A->B->A->B` or length-k cycles. |
| `measure_progress` | Compute unique action/state ratio and longest zero-progress streak. |
| `evaluate_next_action` | Decide whether a proposed next action should `allow`, `warn`, or `block` given history. |

## CLI Usage / 命令行用法

```bash
python -m src.agent_loop_guard --list-tools
python -m src.agent_loop_guard --tool check_agent_loop --args '{"steps": [{"action": "search", "args": {"q": "x"}}, {"action": "search", "args": {"q": "x"}}, {"action": "search", "args": {"q": "x"}}]}'
```

## Python API Example / Python 调用示例

```python
from src.agent_loop_guard import handle_tool

steps = [{"action": "read", "args": {"p": "a"}}, {"action": "write", "args": {"p": "a"}}] * 2
out = handle_tool("check_agent_loop", {"steps": steps})
print(out["ok"], out["result"]["intervention"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
