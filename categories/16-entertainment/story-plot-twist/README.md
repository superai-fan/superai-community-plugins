# Plot-Twist & Foreshadowing Audit Forge / 剧情反转设计与伏笔回收审计工坊

Pure Python 3.12 standard-library MCP plugin (`superai-story-plot-twist`) for fiction writers, game narrators, and screenwriters: deterministic plot-twist blueprints across eight classic archetypes and five genres, foreshadowing clue-to-payoff verification, and zero-CDN writer's room planning cards.

纯 Python 3.12 标准库实现的剧情反转与伏笔审计 MCP 插件，涵盖八大经典反转母题与五类题材蓝图生成、伏笔—回收配对与节奏校验以及零 CDN 编剧室设定卡导出。

## Tools / 工具列表

- `list_twist_archetypes`: Browse all eight built-in twist archetypes with setup requirements, fairness tips, and dramatic payoffs.
- `generate_twist_blueprint`: Generate a reproducible multi-act twist blueprint (Act 1 setup, Act 2 clues & red herring, Act 3 reveal & aftermath) tailored to genre and cast.
- `audit_foreshadowing`: Check clue/payoff records for unearned reveals (<2 planted clues), dangling orphan clues, too-late clues, and dramatic-irony balance score.
- `export_twist_card`: Output a standalone zero-CDN HTML card and Markdown block ready for story bibles or GM prep notes.

## CLI Usage / 命令行用法

```bash
python -m src.story_plot_twist --list-tools
python -m src.story_plot_twist --tool list_twist_archetypes --args '{}'
python -m src.story_plot_twist --tool generate_twist_blueprint --args '{"genre": "mystery", "archetype": "betrayal", "seed": 42}'
python -m src.story_plot_twist --tool export_twist_card --args '{"genre": "scifi", "seed": 17}'
```

## License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
