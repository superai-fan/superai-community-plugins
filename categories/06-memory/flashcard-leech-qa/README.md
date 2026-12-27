# Flashcard Leech Detector / 闪卡顽固词检测器

Pure-Python (stdlib only, zero network) spaced-repetition leech-card detector, interference-pair finder, topic failure clusterer, and remediation advisor.

纯 Python（仅标准库、零网络）间隔重复顽固卡片检测、易混淆干扰卡对发现、薄弱主题聚类与助记拆分修复建议工具。

## Features / 核心特性

- **Leech Severity Scoring**: Evaluates lapse count, failure rate, ease factor floor, and slow response latency to classify cards as `critical_leech`, `moderate_leech`, `watch`, or `healthy`.
- **Interference Pair Detection**: Uses EN + CJK token/bigram similarity to catch `prompt_collision`, `answer_collision`, and `bidirectional_swap` pairs.
- **Failed-Card Clustering**: Groups struggling cards by shared tags or lexical similarity into actionable topic clusters.
- **Tailored Remediations**: Suggests `split_cloze`, `add_contrast_hint`, `add_mnemonic_anchor`, or `suspend_and_relearn` per card.
- **Deck Health Audit**: Summarizes leech rate, ease distribution, top struggling tags, and overall learnability score.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
|------|------------------|-----------|
| `detect_leeches` | Score and classify repeatedly missed leech cards | 评分并识别反复遗忘的顽固卡片 |
| `find_interference_pairs` | Detect similar/confusing card interference pairs | 发现易混淆的题面或答案干扰卡对 |
| `cluster_failed_cards` | Cluster missed cards into systemic topic gaps | 将错题聚类为系统性薄弱主题 |
| `suggest_remediations` | Generate split, contrast-hint, or mnemonic fixes | 生成拆分、对比提示或助记修复建议 |
| `audit_deck_health` | Compute deck leech rate and learnability score | 输出牌组顽固率与可学性健康得分 |

## CLI Usage / 命令行用法

```bash
python -m src.flashcard_leech_qa --list-tools
python -m src.flashcard_leech_qa --tool detect_leeches --args '{"cards":[{"id":"c1","front":"affect","back":"to influence","lapses":8,"reviews":14,"ease_factor":1.35}]}'
```

## Python API / Python 调用示例

```python
from src import handle_tool

cards = [
    {"id": "c1", "front": "affect", "back": "to influence a result", "lapses": 7, "reviews": 12, "ease_factor": 1.4},
    {"id": "c2", "front": "effect", "back": "the result produced", "lapses": 5, "reviews": 10, "ease_factor": 1.6},
]
res = handle_tool("find_interference_pairs", {"cards": cards, "threshold": 0.25})
print(res["result"]["pairs"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
