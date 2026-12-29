# Thread Poll Tally / 会话投票计票器

Pure-Python 3.12 stdlib conversation poll extractor and multi-method social-choice tally engine (plurality, approval, Borda, IRV).
纯 Python 3.12 标准库会话投票提取与多规则计票插件（简单多数、赞成票、波达计数、IRV 即时决胜）。

- Homepage: <https://superai.fan/plugins/thread-poll-tally>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Poll & Ballot Extraction**: Parses structured poll options (`A) ...`, `B) ...`) and voter lines (`Alice: A > B`, `Bob: +1 A, C`, `Carol: vote B`) with latest-ballot deduplication per voter.
  **投票与选票提取**：解析选项列表及单选、多选、排序选票，按投票人自动以最新选票为准。
- **Four Tally Methods**: Supports `plurality`, `approval`, `borda`, and `irv` (Instant-Runoff Voting) with full round-by-round elimination trace.
  **四种社会选择规则**：支持简单多数、赞成票、波达计数与即时决胜投票，并保留 IRV 淘汰轮次。
- **Tie Detection & Consensus**: Reports explicit tie flags, winning margin, participation counts, and consensus index.
  **平票检测与共识指标**：准确标记平票、胜出差额与共识度。
- **Cross-Method Comparison & Export**: Compares all four methods side-by-side and renders Markdown or JSON tally summaries.
  **规则对比与导出**：横向对比四种计票结果并输出 Markdown 或 JSON 汇总。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `parse_poll_messages` | Extract poll question, options, and deduplicated ballots from transcript text. |
| `tally_plurality_approval` | Compute plurality or approval winners, scores, tie status, and consensus ratio. |
| `tally_borda_count` | Compute ranked Borda count totals and winner/tie outcome. |
| `tally_instant_runoff` | Run Instant-Runoff Voting (IRV) elimination rounds and report winner or tie. |
| `compare_voting_methods` | Run all four tally rules on the same ballots and render Markdown or JSON report. |

## CLI Usage / 命令行用法

```bash
python -m src.thread_poll_tally --list-tools
python -m src.thread_poll_tally --tool tally_borda_count --args '{"options": ["A", "B", "C"], "ballots": [{"voter": "u1", "ranking": ["A", "B", "C"]}, {"voter": "u2", "ranking": ["B", "A", "C"]}]}'
```

## Python API Example / Python 调用示例

```python
from src.thread_poll_tally import handle_tool

out = handle_tool(
    "tally_instant_runoff",
    {
        "options": ["A", "B", "C"],
        "ballots": [
            {"voter": "u1", "ranking": ["A", "B", "C"]},
            {"voter": "u2", "ranking": ["C", "B", "A"]},
            {"voter": "u3", "ranking": ["B", "A", "C"]},
        ],
    },
)
print(out["ok"], out["result"]["winner"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
