# Item Difficulty, Discrimination & Quiz QA (`quiz-irt-scorer`)

**题库难度区分度与试卷信度分析器** — Zero-dependency pure Python 3.12 MCP plugin computing Classical Test Theory item difficulty (`p`), upper/lower 27% discrimination index (`D`), point-biserial correlation (`r_pbis`), **Cronbach's alpha** reliability, and MCQ distractor diagnostics.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `analyze_exam_matrix` | Compute per-item difficulty `p`, discrimination `D`, point-biserial `r_pbis`, and exam Cronbach's alpha. | 计算每题难度 p、区分度 D、点双列相关及整卷克朗巴哈 α 信度。 |
| `compute_cronbach_alpha` | Compute Cronbach's alpha internal consistency coefficient and interpretation band. | 计算克朗巴哈 α 内部一致性信度系数与等级评定。 |
| `audit_mcq_distractors` | Inspect MCQ response counts to flag non-functioning or negative-discriminating distractors. | 分析选择题各选项分布并标记低效或反向干扰项。 |
| `render_quiz_qa_markdown` | Render an exam analytics report as a clean Markdown QA scorecard. | 将试卷质量分析结果导出为简洁的 Markdown 评分卡。 |

## CLI Usage / 命令行用法

```bash
python -m src.quiz_irt_scorer --list-tools
python -m src.quiz_irt_scorer --tool compute_cronbach_alpha --args '{"matrix": [[1,1,1],[1,1,0],[0,1,0],[0,0,0]]}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
