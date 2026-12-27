# 01. 安全与权限 / Security & Permissions

Part of **[SuperAI Official Community Plugin Hub](../../README.md)** (`categories/01-security-permissions/`).

- **Official Category ID**: `security-permissions`
- **Live Plugins in This Batch**: `26` (All 6-layer Zero-Trust Audited · MIT / Permissive Open-Source)
- **Registry Index**: [superai-fan/superai-plugin-registry](https://github.com/superai-fan/superai-plugin-registry)

## Included Plugins (26)

| Plugin | Name | Mode | License | Summary |
| :--- | :--- | :--- | :--- | :--- |
| [`ai-act-risk-map`](./ai-act-risk-map/) | 欧盟 AI 法案风险分级与治理映射器 / EU AI Act Risk-Tier & Governance Mapper | `cloud_mcp` | `MIT` | 欧盟 AI 法案风险分级器（极低/有限/高风险/禁止）：生成透明度义务、合格评定核查清单并计算加权 AI 治理评分。 |
| [`api-key-policy-chk`](./api-key-policy-chk/) | API 密钥生命周期与轮换审计器 / API Key Lifecycle & Rotation Auditor | `cloud_mcp` | `MIT` | 离线 API 密钥生命周期与轮换策略审计插件，检查前缀规范、有效期与最大存活时长、权限最小化、归属责任人与长期未用密钥，并生成轮换排期与 |
| [`api-rate-abuse-qa`](./api-rate-abuse-qa/) | API 滥用与枚举防护分析器 / API Abuse & Enumeration Policy Analyzer | `cloud_mcp` | `MIT` | API 滥用、账号枚举与撞库防护策略分析器：评估接口限速规则、锁定抖动、突发阈值并对合成请求轨迹执行异常检测。 |
| [`audit-cis-bench`](./audit-cis-bench/) | CIS 基准加固审计器 / CIS Benchmark Hardening Auditor | `local_bridge` | `MIT` | 面向 Linux、容器、数据库与云配置的离线 CIS 基准加固清单与加权评分工具，支持漂移对比与修复路线图生成。 |
| [`audit-log-integrity`](./audit-log-integrity/) | 审计日志哈希链与默克尔校验器 / Audit Log Hash-Chain & Merkle Verifier | `local_bridge` | `MIT` | 离线防篡改 SHA-256 哈希链与默克尔树审计日志构建校验插件，支持规范事件追加、篡改/重排/删除精确定位、包含性证明生成校验及可验证 |
| [`ccpa-cpra-mapper`](./ccpa-cpra-mapper/) | CCPA/CPRA 隐私权利与 GPC 合规映射器 / CCPA/CPRA Privacy Rights & GPC Mapper | `cloud_mcp` | `MIT` | CCPA/CPRA 加州隐私权利映射器：核验全球隐私控制（GPC）退出信号、敏感个人信息限制、收集告知清单与合规就绪度评分。 |
| [`cert-x509-auditor`](./cert-x509-auditor/) | X.509 证书与信任链审计器 / X.509 Certificate & Chain Auditor | `local_bridge` | `MIT` | 离线 X.509/TLS 证书元数据与信任链审计插件，支持有效期校验、SAN 通配符主机名匹配、密钥强度与签名算法审计、签发链联动检查、 |
| [`cisa-kev-triage`](./cisa-kev-triage/) | CISA-KEV 与 EPSS 漏洞优先级分诊矩阵 / CISA-KEV & EPSS Vulnerability Triage Matrix | `cloud_mcp` | `MIT` | 离线 CISA-KEV 与 EPSS 风格漏洞优先级分诊矩阵：结合在野利用标志、资产关键性、暴露面与修复 SLA 期限自动排期。 |
| [`container-cap-lint`](./container-cap-lint/) | 容器权限能力与安全上下文审计器 / Container Capability & SecurityContext Linter | `local_bridge` | `MIT` | 离线容器与 Kubernetes securityContext 审计插件，检查 Linux 能力位、特权模式、提权开关、非 root  |
| [`content-type-guard`](./content-type-guard/) | 上传文件魔数与 MIME 防伪守卫 / Upload MIME & Magic-Byte Guard | `local_bridge` | `MIT` | 离线文件上传魔数与 MIME 防伪校验插件，识别 PNG/JPEG/GIF/PDF/ZIP/WAV/WebP/ELF/MZ/脚本头签名， |
| [`cosign-attest-lint`](./cosign-attest-lint/) | Cosign 与 DSSE 证明包审计器 / Cosign & DSSE Attestation Bundle Linter | `local_bridge` | `MIT` | 离线 Sigstore/Cosign/in-toto DSSE 证明包元数据审计工具，核验 predicateType、签发者与 SAN |
| [`crypto-policy-lint`](./crypto-policy-lint/) | 密码学配置合规审计器 / Cryptographic Policy Linter | `local_bridge` | `MIT` | 离线密码学配置与算法策略审计插件，检查 TLS 加密套件、哈希/KDF/对称模式与密钥长度，识别 MD5/SHA1/RC4/DES/EC |
| [`csp-cors-hardener`](./csp-cors-hardener/) | CSP 与 CORS 安全加固器 / CSP & CORS Security Hardener | `cloud_mcp` | `MIT` | 离线 HTTP 安全响应头、CSP 与 CORS 策略分析及加固插件，支持 XSS/点击劫持/MIME 风险评分、危险通配符跨域检测、多 |
| [`csrf-origin-audit`](./csrf-origin-audit/) | CSRF 防护与 Origin 策略审计器 / CSRF Defense & Origin Policy Auditor | `cloud_mcp` | `MIT` | CSRF 防护策略审计器：核验 Origin、Referer、Sec-Fetch-Site、SameSite Cookie、双提交令牌与 |
| [`cwe-top-mapper`](./cwe-top-mapper/) | CWE 弱点层级映射与去重分析器 / CWE Hierarchy Mapper & Deduplicator | `cloud_mcp` | `MIT` | 离线 CWE 弱点层级映射与静态扫描结果去重插件，按父级类别归并漏洞发现、估算修复工时、计算风险燃尽计划并导出 Markdown 汇总报 |
| [`data-class-tagger`](./data-class-tagger/) | 敏感数据分级分类标签器 / Sensitive Data Classification Tagger | `cloud_mcp` | `MIT` | 离线数据表结构与样本敏感分级插件，基于字段名与值启发式识别 public/internal/confidential/PII/PHI/P |
| [`data-mask-synth`](./data-mask-synth/) | 数据脱敏与合成测试生成器 / Data Masking & Synthetic Generator | `local_bridge` | `MIT` | 离线格式保留 PII 脱敏与确定性合成测试数据生成插件，支持邮箱、电话、证件号、Luhn 校验卡号、姓名与日期加盐替换，并提供零残留泄漏 |
| [`dep-vuln-inspector`](./dep-vuln-inspector/) | 离线依赖安全检查器 / Dependency Vulnerability Inspector | `local_bridge` | `MIT` | 离线依赖审计插件，支持 requirements.txt、pyproject.toml 与 package.json 的版本锁定检查、L |
| [`dnssec-zone-audit`](./dnssec-zone-audit/) | DNS 区域文件与 DNSSEC 审计器 / DNS Zonefile & DNSSEC Auditor | `cloud_mcp` | `MIT` | 离线 RFC 4034/4035 DNS 区域文件与 DNSSEC 审计插件，校验 SOA 序列号与计时器、TTL 范围、MX 优先级、 |
| [`dora-ict-mapper`](./dora-ict-mapper/) | 欧盟 DORA ICT 运营韧性映射器 / EU DORA ICT Resilience Mapper | `cloud_mcp` | `MIT` | 欧盟 DORA 数字运营韧性映射器：审计 ICT 风险管理、重大事件报告时限、韧性测试计划及第三方供应商集中度风险。 |
| [`ebpf-policy-lint`](./ebpf-policy-lint/) | eBPF/Cilium 网络与系统调用策略审计器 / eBPF / Cilium L3-L7 & Syscall Policy Linter | `local_bridge` | `MIT` | 容器与 Cilium 风格 L3/L4/L7 网络及系统调用策略审计器：支持演练裁决模拟、通配符风险检测与最小权限收紧建议。 |
| [`fedramp-ctrl-map`](./fedramp-ctrl-map/) | FedRAMP NIST 800-53 基线与整改映射器 / FedRAMP NIST 800-53 Baseline & POA&M Mapper | `cloud_mcp` | `MIT` | FedRAMP 低/中/高三级 NIST 800-53 基线映射器：支持 SSP 证据追踪、POA&M 逾期 SLA 监控及 ATO 授 |
| [`firewall-rule-lint`](./firewall-rule-lint/) | 防火墙与安全组规则冲突审计器 / Firewall & Security-Group Rule Linter | `local_bridge` | `MIT` | 离线云安全组与防火墙规则审计插件，检测全通规则、遮蔽/冗余/冲突条目，支持首匹配数据包模拟、规则集差异对比与最小权限收敛建议。 |
| [`gdpr-dsr-tracker`](./gdpr-dsr-tracker/) | GDPR/CCPA 数据主体请求 SLA 追踪器 / GDPR/CCPA DSR SLA Workflow Tracker | `cloud_mcp` | `MIT` | GDPR/CCPA 数据主体请求（访问、删除、可携）SLA 工作流追踪器：管理法定期限、合法延期、下游系统删除回执并输出合规评分卡。 |
| [`hash-pwd-policy`](./hash-pwd-policy/) | 密码强度与 KDF 策略审计器 / Password Strength & KDF Policy Auditor | `local_bridge` | `MIT` | 离线密码强度与 KDF 策略审计插件，估算香农熵及键盘连击/重复/序列扣分，检测常见弱口令，审计 PBKDF2/scrypt/Argon |
| [`helm-sec-auditor`](./helm-sec-auditor/) | Helm Chart 安全配置审计器 / Helm Chart Security Auditor | `local_bridge` | `MIT` | 离线 Helm values 与 Chart 安全审计插件，检测未锁定或 :latest 镜像、缺失安全上下文/非 root 运行、In |
