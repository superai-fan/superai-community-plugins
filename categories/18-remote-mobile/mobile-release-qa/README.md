# mobile-release-qa

**Mobile Binary Release Gate & Checklist** / **移动端发版清单与上架前门禁校验器**

Pure Python 3.12 stdlib plugin (`superai-mobile-release-qa`, category `远程与移动端`, mode `cloud_mcp`) for auditing declarative iOS/Android release manifests before store submission.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `evaluate_release_gate` | Validate build monotonicity, SDK floors, signing, privacy strings, binary size, and rollout caps. | 校验构建号递增、最小 SDK、签名、隐私声明、包体大小与灰度比例并给出放行结论。 |
| `compare_changelog_parity` | Audit localized release notes for missing locales, TODO markers, bullet parity, and length limits. | 检查多语言更新日志缺失、占位词、条目对齐与长度上限。 |
| `validate_version_bump` | Verify SemVer progression and monotonic build number increments. | 校验语义化版本递增与构建号单调递增规则。 |
| `render_release_checklist` | Generate a printable Markdown go/no-go release sign-off checklist. | 生成可打印的 Markdown 上架门禁签署清单。 |

## CLI Usage / 命令行用法

```bash
python -m src.mobile_release_qa --list-tools
python -m src.mobile_release_qa --tool validate_version_bump --args '{"prev_version": "1.2.0", "next_version": "1.3.0", "prev_build": 120, "next_build": 121}'
python -m src.mobile_release_qa --tool compare_changelog_parity --args '{"changelogs": {"en": "- Faster startup\n- Bug fixes", "zh": "- 启动加速\n- 修复问题"}}'
```

## Testing / 测试

```bash
python -m pytest -q
```
