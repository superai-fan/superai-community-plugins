# Dependency Constraint & Lockfile Drift Auditor (`semver-compat-chk`)

依赖版本范围与锁文件漂移审计器 — Pure Python stdlib MCP plugin for parsing SemVer/PEP 440 version ranges (`^`, `~`, `>=`, `<`, `==`, `!=`), checking constraint compatibility, detecting unpinned/prerelease specs, and auditing manifest-vs-lockfile drift.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `check_version_satisfies` | Check whether a concrete version satisfies a SemVer or PEP 440 constraint expression. | 检查指定版本号是否满足给定的 SemVer 或 PEP 440 约束表达式。 |
| `detect_constraint_conflicts` | Compare multiple package constraints to find conflicting bounds or empty intersections. | 对比同一依赖的多条版本约束，识别冲突或无交集的范围。 |
| `audit_lockfile_drift` | Verify lockfile pinned versions match declared manifest constraints and flag missing/extra entries. | 校验锁文件锁定版本是否满足清单约束，并标记缺失/漂移/预发布条目。 |
| `lint_dependency_specs` | Audit declared specs for unpinned wildcards, missing upper bounds, and prerelease leaks. | 审计依赖声明中的未锁定通配符、缺少上界与预发布泄漏风险。 |

## CLI Usage / 命令行用法

```bash
python -m src.semver_compat_chk --list-tools
python -m src.semver_compat_chk --tool check_version_satisfies --args '{"version":"2.3.1","constraint":"^2.1.0"}'
```

## Testing / 运行测试

```bash
python -m pytest -q
```

## Zero-Trust Notes / 零信任说明

- Pure Python 3.12 standard library only (`argparse`, `json`, `re`, `typing`).
- Pure constraint arithmetic; zero network, filesystem, or subprocess access.
