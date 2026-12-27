# mobile-biometric-qa

**Mobile Session Timeout & Lock-Flow Auditor / 移动端会话超时与锁屏回退流审计器**

Pure Python 3.12 stdlib plugin that audits declarative mobile authentication and lock-screen session policies: idle timeout, background grace periods, app-switcher privacy blur, biometric + PIN fallback paths, failed-attempt lockout caps, token-refresh single-flight mutexes, and offline grace windows. Also simulates state-machine event traces to detect lock bypasses and refresh races.

纯 Python 3.12 标准库插件：审计移动端会话超时与生物识别锁屏策略，覆盖空闲超时、后台宽限、切后台模糊遮罩、PIN 回退、失败锁定上限、令牌刷新单飞互斥与离线宽限期，并支持状态机事件轨迹仿真。

## Tools / 工具清单

| Tool | Description (EN / ZH) |
| --- | --- |
| `audit_session_policy` | Audit mobile session timeout, biometric fallback, blur shield, refresh mutex, and offline grace rules. / 审计移动端会话超时、生物识别回退、隐私遮罩、刷新互斥与离线宽限配置。 |
| `simulate_lock_flow` | Simulate foreground/background/idle/unlock/fail_auth/refresh event sequences against the state machine. / 模拟前后台切换、空闲、解锁、认证失败与刷新事件序列下的锁屏状态机。 |
| `check_refresh_race` | Evaluate concurrent token-refresh timing windows with/without single-flight mutex protection. / 评估有/无单飞互斥锁保护时的并发令牌刷新竞态冲突风险。 |
| `recommend_security_profile` | Emit recommended session/lock policy presets for `consumer`, `enterprise`, or `high_assurance` apps. / 为 `consumer`、`enterprise` 或 `high_assurance` 场景输出推荐会话安全模板。 |

## CLI Usage / 命令行用法

```bash
python -m src.mobile_biometric_qa --list-tools

python -m src.mobile_biometric_qa --tool recommend_security_profile --args '{"tier":"enterprise"}'
```

## Testing / 测试

```bash
python -m pytest -q
```
