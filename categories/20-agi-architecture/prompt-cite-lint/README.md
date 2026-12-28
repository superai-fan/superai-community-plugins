# Prompt Citation & Abstention Policy Linter (`superai-prompt-cite-lint`)

**English** | Pure Python 3.12 stdlib MCP plugin that audits RAG and QA system prompts for explicit inline citation formats, source-only grounding rules, abstention/uncertainty fallback clauses, and conflicting anti-abstention instructions.

**中文** | 纯 Python 3.12 标准库 MCP 插件，用于审计 RAG 与问答提示词是否包含明确的引用格式、仅基于来源回答约束、未知拒答兜底条款以及相互冲突的反拒答指令。

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `audit_citation_policy` | Score citation, grounding, and abstention completeness / 评估引用、溯源与拒答策略完备度 |
| `detect_citation_format` | Detect inline `[1]`, `[doc_id]`, URL, or footnote specs / 识别提示词声明的内联引用格式 |
| `check_abstention_conflicts` | Catch conflicts between abstention and forced-answer rules / 检测拒答政策与强制回答指令的冲突 |
| `suggest_grounding_clause` | Emit hardened bilingual citation+abstention prompt block / 生成双语防幻觉引用与拒答增强条款 |

## CLI Usage / 命令行用法

```bash
python -m src.prompt_cite_lint --list-tools
python -m src.prompt_cite_lint --tool audit_citation_policy --args '{"prompt":"Answer only from context and cite [id]. If unsure say unknown."}'
```
