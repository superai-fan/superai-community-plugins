---
name: doc-style-skill
description: Technical documentation style and readability skill: audit active voice, sentence length, heading hierarchy, code-block language tags, undefined acronyms, and bilingual parity; score readability and suggest edits. / 技术文档风格与可读性技能包。
---

# Tech Doc Style Skill / 技术文档风格技能包

Use this skill when reviewing READMEs, guides, runbooks, RFCs, or bilingual EN/ZH technical documentation before publication.
在发布或评审 README、开发指南、运维手册、RFC 或中英双语技术文档时使用本技能。

## Style Principles / 风格原则

1. **Direct & Active Voice / 主动且直接**: Prefer `"Run the command"` over `"The command should be run"`.
2. **Short Sentences / 控制句长**: Keep English sentences concise (target <= 28 words) so scanning stays effortless.
3. **Skip Weasel Words / 去除空泛副词**: Cut words like `"simply"`, `"just"`, `"obviously"`, `"basically"`, and `"easily"` that undermine frustrated readers.
4. **Clean Structure / 结构清晰**: Never skip heading levels (`H1` -> `H3`), keep one `H1`, and tag every fenced code block with its language.
5. **Define Acronyms & Parity / 缩写定义与双语对齐**: Expand uncommon acronyms on first use and keep EN/ZH heading and code-block counts aligned.

## Recommended Workflow / 推荐工作流

1. **Audit Markdown Structure (`audit_markdown_structure`)**: Catch skipped heading levels, multiple H1s, unclosed fences, and untagged code blocks.
2. **Audit Prose Style (`audit_prose_style`)**: Flag passive voice heuristics, long sentences, filler/weasel words, and undefined acronyms.
3. **Check Bilingual Parity (`check_bilingual_parity`)**: Compare English and Chinese versions for matching heading counts, code blocks, and links.
4. **Score Readability (`score_readability`)**: Compute a 0-100 score (`A`-`D`) across structure, prose clarity, and optional bilingual parity.
5. **Suggest Edits (`suggest_doc_edits`)**: Emit concise line-level edit recommendations ready for PR review.

## Example / 示例

```python
from src.doc_style_skill import handle_tool

res = handle_tool(
    "score_readability",
    {"markdown": "# Guide\n\nRun tests locally.\n\n```bash\npytest -q\n```\n"},
)
print(res["result"]["score"], res["result"]["grade"])
```
