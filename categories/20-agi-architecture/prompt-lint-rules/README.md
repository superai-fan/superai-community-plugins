# Prompt Clarity, Contradiction & Bloat QA (`superai-prompt-lint-rules`)

**English** | Pure Python 3.12 stdlib MCP plugin that statically lints system and task prompts for contradictory directive pairs, duplicate or near-duplicate sentences, vague filler phrases, missing output-format cues, and token bloat.

**中文** | 纯 Python 3.12 标准库 MCP 插件，对系统与任务提示词执行静态质检，识别相互冲突的指令对、重复/近似重复句、模糊形容词、缺失输出格式要求以及 Token 膨胀问题。

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `lint_prompt` | Full prompt QA returning clarity score and prioritized findings / 全量静态检查并输出清晰度得分与问题列表 |
| `detect_contradictions` | Find conflicting directives (brief vs exhaustive, JSON vs prose) / 检测简洁与详尽、JSON 与自由文本等冲突指令 |
| `find_duplicate_sentences` | Detect exact and near-duplicate sentences inflating tokens / 检测造成 Token 浪费的重复与近似重复句子 |
| `check_output_spec` | Verify explicit format, role, and constraint declarations / 检查输出格式、角色定位与约束条款完整性 |

## CLI Usage / 命令行用法

```bash
python -m src.prompt_lint_rules --list-tools
python -m src.prompt_lint_rules --tool lint_prompt --args '{"prompt":"Be extremely brief. Provide an exhaustive deep-dive."}'
```
