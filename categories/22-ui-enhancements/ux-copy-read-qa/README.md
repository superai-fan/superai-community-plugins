# UI Microcopy Clarity, Jargon & Tone Linter (`superai-ux-copy-read-qa`)

## English

Pure Python 3.12 standard-library MCP plugin for auditing UI microcopy clarity, passive voice, technical jargon, ambiguous button labels, sibling capitalization consistency, and Flesch readability grades.

### Tools

- `audit_ui_strings`: Lint lists of UI strings (`button`, `heading`, `body`, `helper`, `tooltip`, `error`) for passive voice, jargon, vague buttons, and tone slips.
- `check_casing_consistency`: Detect mixed `Sentence case`, `Title Case`, and `ALL CAPS` capitalization among sibling UI labels.
- `compute_readability_grade`: Compute Flesch Reading Ease, Flesch-Kincaid Grade Level, and CJK sentence length statistics.
- `suggest_plain_language`: Replace stiff corporate/technical jargon with clear plain-language UI equivalents.

### CLI Usage

```bash
python -m src.ux_copy_read_qa --list-tools
python -m src.ux_copy_read_qa --tool audit_ui_strings --args '{"items":[{"id":"b1","text":"Click here","kind":"button"},{"id":"h1","text":"Your files were uploaded by the system.","kind":"body"}]}'
python -m src.ux_copy_read_qa --tool check_casing_consistency --args '{"labels":["Create project","Delete Item","Archive item"]}'
python -m src.ux_copy_read_qa --tool compute_readability_grade --args '{"text":"Save your work often. Keep drafts clear and short."}'
python -m src.ux_copy_read_qa --tool suggest_plain_language --args '{"text":"Please utilize this dialog to authenticate and subsequently terminate the job."}'
```

---

## 中文说明

纯 Python 3.12 标准库实现的界面微文案清晰度、术语与语气审计器，零外部依赖、零网络请求。

### 工具列表

- `audit_ui_strings`：检测被动语态、晦涩术语、含糊按钮（`Click here`/`OK`/`确定`）与感叹号滥用。
- `check_casing_consistency`：检测同级标签中混用的句首大写、标题大写与全大写风格。
- `compute_readability_grade`：计算英文 Flesch 易读度、年级难度及中文句长统计。
- `suggest_plain_language`：将生硬专业术语替换为更清晰直观的平实界面表达。

### 命令行用法

```bash
python -m src.ux_copy_read_qa --list-tools
python -m src.ux_copy_read_qa --tool suggest_plain_language --args '{"text":"Utilize this button to authenticate."}'
```

### License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
