# Quiz & Trivia Host / 双语趣味问答主持

Pure Python 3.12 stdlib plugin for hosting interactive bilingual trivia sessions with category/difficulty filtering, seeded shuffling, progressive hints, streak-based scoring, and summary reports.

纯 Python 3.12 标准库插件，用于主持中英双语趣味问答与知识竞赛，支持分类难度筛选、固定种子洗牌、阶梯提示、连对奖励计分与复盘总结。

## Features / 核心特性

- **Built-in Bilingual Bank**: Ready-to-play science, tech, history, and geography questions in English and Chinese (plus custom question import).
- **Seeded Fair Play**: Deterministic shuffling by seed; public question payloads omit answer keys.
- **Hint Progression**: Multi-level hints with transparent point-penalty tracking.
- **Streak & Summary Report**: Calculates accuracy, max streak, rank badge, category breakdown, and missed-question review.

## Tool Specs (MCP / SuperAI)

| Tool Name | Description |
| --- | --- |
| `create_quiz_session` | Filter, shuffle, and initialize a quiz session (returns masked questions + session state). |
| `get_hint` | Reveal the next progressive hint for a question and track hint usage. |
| `submit_answer` | Grade an answer, apply streak bonuses/hint penalties, and return explanation. |
| `summarize_quiz` | Generate the final score, accuracy, rank, category breakdown, and missed items. |

## CLI Usage / 命令行用法

```bash
python -m src.quiz_trivia_host --list-tools
python -m src.quiz_trivia_host --tool create_quiz_session --args '{"limit":3,"seed":42}'
```

## Links & License

- Homepage: https://superai.fan/plugins/quiz-trivia-host
- Community: https://github.com/superai-fan
- License: MIT
