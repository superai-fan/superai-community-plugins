# Git Submodule & Pinning Hygiene Auditor (`git-submodule-qa`)

Git 子模块版本锁定与结构审计器 — Pure Python stdlib MCP plugin parsing `.gitmodules`-style configs and commit-pin maps to verify HTTPS URLs, immutable SHA pinning, branch-track drift, duplicate mount paths, and nesting depth limits.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `parse_gitmodules` | Parse `.gitmodules` INI text into structured submodule entries (`name`, `path`, `url`, `branch`, `shallow`). | 将 `.gitmodules` 文本解析为结构化子模块配置条目。 |
| `audit_submodule_hygiene` | Check HTTPS URL enforcement, duplicate paths, unsafe `git://`/`http://` schemes, and branch drift. | 检查 HTTPS 协议合规、重复路径、不安全协议与分支漂移风险。 |
| `verify_commit_pins` | Verify every submodule maps to a valid 40-char hex commit SHA rather than floating branches. | 校验各子模块是否锁定到 40 位不可变提交 SHA。 |
| `render_submodule_report` | Render a Markdown hygiene report combining URL, nesting, and pinning checks. | 输出汇总协议、嵌套深度与锁定状态的 Markdown 审计报告。 |

## CLI Usage / 命令行用法

```bash
python -m src.git_submodule_qa --list-tools
python -m src.git_submodule_qa --tool parse_gitmodules --args '{"gitmodules":"[submodule \"vendor/lib\"]\n\tpath = vendor/lib\n\turl = https://git.example.test/org/lib.git\n"}'
```

## Testing / 运行测试

```bash
python -m pytest -q
```

## Zero-Trust Notes / 零信任说明

- Pure Python 3.12 standard library only (`argparse`, `json`, `re`, `typing`).
- Pure config text analysis; zero network, git subprocess, or filesystem access.
