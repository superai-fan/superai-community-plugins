# Collaborative Linked-Verse & Acrostic Lab (`haiku-chain-renga`)

**联句藏头诗与格律接龙创作工坊** — Zero-dependency pure Python 3.12 MCP plugin for validating collaborative Renga linked-verse chains (`5-7-5` / `7-7`), checking bilingual acrostic vertical alignment, flagging repeated imagery, and exporting formatted Markdown / zero-CDN HTML anthologies.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `validate_renga_chain` | Validate alternating 5-7-5 / 7-7 stanza meter, author turn-taking, and repeated words. | 校验连歌 5-7-5/7-7 交替音节、作者轮换与邻近重复意象。 |
| `check_acrostic_poem` | Verify whether the vertical initial letters/CJK chars of each line spell a target word. | 检查每行首字母或首汉字是否精准拼出藏头关键词。 |
| `scaffold_acrostic_prompts` | Build a line-by-line acrostic drafting scaffold for a target word or phrase. | 根据目标藏头词生成逐行起笔提示框架。 |
| `export_anthology_html` | Format a linked-verse anthology as Markdown and standalone zero-CDN HTML. | 将联句诗集导出为 Markdown 与零外部 CDN HTML。 |

## CLI Usage / 命令行用法

```bash
python -m src.haiku_chain_renga --list-tools
python -m src.haiku_chain_renga --tool check_acrostic_poem --args '{"target": "SPRING", "lines": ["Sun warms the hill", "Petals drift down", "Rivers run clear", "In gentle air", "New leaves appear", "Green fields glow"]}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
