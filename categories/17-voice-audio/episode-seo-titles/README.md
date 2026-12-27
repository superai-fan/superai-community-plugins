# Podcast Episode Title, Hook & Chapter Lab / 播客标题钩子与章节命名优化工坊

`superai-episode-seo-titles` scores podcast episode titles for mobile truncation, keyword placement, and clarity, audits chapter naming and pacing, and compiles bilingual social promo copy using pure Python stdlib.

`superai-episode-seo-titles` 评估播客单集标题的客户端截断风险、关键词覆盖与表达清晰度，审计章节命名节奏，并生成双语社交媒体宣发文案。

## Tools / 工具列表

1. **`score_episode_title`**: Evaluate a title against mobile (45-char), Apple (60-char), and Spotify (80-char) truncation windows, keyword front-loading, clickbait spam, and clarity score (0–100).
   - 评估标题在移动端/Apple/Spotify 的截断表现、关键词前置度、标题党风险并输出 0–100 分评分。
2. **`compare_title_variants`**: Rank multiple candidate episode titles side-by-side and highlight the strongest pick with rationale.
   - 横向对比多个候选标题并推荐综合得分最高的方案。
3. **`audit_chapter_names`**: Check chapter labels for vague placeholders, duplicates, excessive length, and uneven duration spacing.
   - 审计章节标题是否存在空泛占位、重复、过长或间隔失衡问题。
4. **`build_social_promo_copy`**: Generate ready-to-post short social blurb, newsletter teaser, and hashtag set from episode metadata.
   - 基于单集元数据生成短帖文案、邮件简报导语与标签集合。

## CLI Usage / 命令行用法

```bash
python -m src.episode_seo_titles --list-tools
python -m src.episode_seo_titles --tool score_episode_title --args '{"title": "How to Normalize Podcast Audio to -16 LUFS", "target_keywords": ["podcast", "audio", "LUFS"]}'
```

## Testing / 运行测试

```bash
python -m pytest -q
```
