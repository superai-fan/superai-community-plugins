# 23. WSL 与 Windows 互操作 / WSL & Windows Interop

Part of **[SuperAI Official Community Plugin Hub](../../README.md)** (`categories/23-wsl-windows-interop/`).

- **Official Category ID**: `wsl-windows-interop`
- **Live Plugins in This Category**: `50` (All 6-layer Zero-Trust Audited · MIT / Permissive Open-Source)
- **Registry Index**: [superai-fan/superai-plugin-registry](https://github.com/superai-fan/superai-plugin-registry)

## Included Plugins (50)

| Plugin | Name | Mode | License | Summary |
| :--- | :--- | :--- | :--- | :--- |
| [`archive-path-lint`](./archive-path-lint/) | 跨系统压缩包路径安全与编码审计器 / Cross-OS Zip/Tar Archive Path Safety Auditor | `local_bridge` | `MIT` | 离线审计 Zip/Tar 压缩包条目清单中的路径穿越、绝对路径、Windows 保留名、非法字符、大小写冲突、非 UTF-8 编码与解压 |
| [`cli-flag-compat`](./cli-flag-compat/) | 跨平台脚本命令参数兼容性审计器 / GNU vs BSD/Windows CLI Flag Portability Linter | `local_bridge` | `MIT` | 审计 Shell 脚本中的非可移植 GNU 专属参数（如 sed -i、date -d、grep -P、readlink -f、xarg |
| [`clip-sync-formatter`](./clip-sync-formatter/) | 剪贴板跨系统格式化器 / Clip Sync Formatter | `local_bridge` | `MIT` | 跨系统剪贴板文本规范化工具，支持 CRLF/LF 转换、去 BOM、智能引号折叠、Markdown/HTML/TSV 格式转换、敏感信息 |
| [`crlf-gitattr-gen`](./crlf-gitattr-gen/) | 跨系统 .gitattributes 与 EditorConfig 生成器 / Cross-OS .gitattributes & EditorConfig Builder | `local_bridge` | `MIT` | 根据仓库文件扩展名画像生成规范化的 .gitattributes 与 .editorconfig 配置，统一代码与脚本为 LF、Wind |
| [`cross-fs-bench-lint`](./cross-fs-bench-lint/) | 跨文件系统性能与符号链接体检器 / Cross-FS I/O & Symlink Compatibility Linter | `local_bridge` | `MIT` | 扫描目录结构中的 /mnt 跨文件系统 I/O 热点、大小写冲突、Windows 保留设备名、MAX_PATH 超长路径与符号链接兼容性 |
| [`cross-os-ci-mat`](./cross-os-ci-mat/) | 跨操作系统 CI 矩阵精简与覆盖优化器 / Windows/Linux/macOS CI Matrix Optimizer | `local_bridge` | `MIT` | 分析跨 Windows、Linux 与 macOS 运行器的操作系统 × 运行时版本 CI 测试矩阵，在保留平台与版本边界覆盖的前提下精 |
| [`cross-os-env-doc`](./cross-os-env-doc/) | 跨系统开发环境初始化清单生成器 / Cross-Platform Setup Checklist & Env Guide | `local_bridge` | `MIT` | 离线将声明式仓库工具链规范编译为同步的 Windows、WSL 与 Linux 开发环境初始化清单、校验矩阵与就绪审计报告。 |
| [`cross-os-env-lint`](./cross-os-env-lint/) | 跨平台配置模板占位符与类型规范审计器 / Cross-OS Config Placeholder & Type Linter | `local_bridge` | `MIT` | 校验跨平台环境变量配置模板规范的大写下划线命名、安全占位符标记、重复键、声明类型（int/bool/url/port/path）一致性与 |
| [`cross-os-log-diff`](./cross-os-log-diff/) | 跨平台构建测试日志归一化与差异对比器 / Cross-OS Build/Test Log Normalizer & Diff | `local_bridge` | `MIT` | 对 Windows 与 Linux/WSL 双端构建与测试日志进行归一化处理，去除 ANSI 转义、时间戳、CRLF、耗时抖动与路径分隔 |
| [`cross-os-make-gen`](./cross-os-make-gen/) | 声明式任务清单转跨平台 Makefile 生成器 / Declarative Taskfile to Makefile/SH Gen | `local_bridge` | `MIT` | 将声明式 JSON 构建/测试/检查任务依赖图编译为整洁可移植的 POSIX Makefile（含 .PHONY 声明、拓扑执行序、循环 |
| [`cross-os-newline`](./cross-os-newline/) | 仓库二进制与文本换行策略一致性审计器 / Repo Binary vs Text & EOL Policy Auditor | `local_bridge` | `MIT` | 离线审计仓库文件样本中的 LF/CRLF 混合换行、缺失末尾换行、UTF-8 BOM 陷阱及二进制与文本策略错配，并生成修复计划。 |
| [`cross-os-path-map`](./cross-os-path-map/) | 多根目录宿主机/WSL/容器路径映射器 / Multi-Root Host/WSL/Container Path Mapper | `local_bridge` | `MIT` | 在 Windows 盘符路径、WSL /mnt 挂载、原生 ext4 根目录与容器挂载目标之间转换并审计声明式多根目录映射，检测重叠冲突 |
| [`cross-os-pkg-map`](./cross-os-pkg-map/) | 跨平台系统包管理器映射与依赖对齐器 / APT / Winget / Brew Package Parity Mapper | `local_bridge` | `MIT` | 离线将声明式开发工具依赖列表映射到 APT、Winget 与 Homebrew 包名，标记缺失映射与版本注意事项并生成对齐安装清单。 |
| [`cross-os-script-qa`](./cross-os-script-qa/) | 跨平台构建脚本命令可移植性审计器 / Cross-OS Makefile/Package Script Linter | `local_bridge` | `MIT` | 审计声明式构建与包脚本映射表中的 POSIX 专属内联环境变量写法、rm -rf、export、单引号陷阱与盘符反斜杠，并给出跨平台可移 |
| [`cross-os-test-qa`](./cross-os-test-qa/) | 跨平台源码路径分隔符与系统假设 AST 审计器 / Cross-Platform Path/OS Assumption AST QA | `local_bridge` | `MIT` | 基于 Python AST 静态扫描跨平台可移植性隐患，检测硬编码斜杠分割、open/read_text/write_text 缺失 e |
| [`cross-os-zip-qa`](./cross-os-zip-qa/) | 跨系统发布压缩包结构与权限位审计器 / Release Archive Layout & Permission Audit | `local_bridge` | `MIT` | 审计 zip 与 tar 发布压缩包条目清单的单一根目录包裹、可执行权限位、隐藏垃圾文件、路径穿越、Windows 保留名及大小写冲突。 |
| [`cross-path-glob`](./cross-path-glob/) | 跨系统忽略规则与 Glob 模式审计器 / Cross-OS .gitignore & Glob Pattern Auditor | `local_bridge` | `MIT` | 审计 .gitignore 与 glob 规则中的跨系统大小写冲突、被遮蔽的反选规则、末尾空格陷阱、Windows 保留名、CRLF 换 |
| [`dev-container-qa`](./dev-container-qa/) | DevContainer 配置与跨系统挂载审计器 / DevContainer JSON & Cross-OS Mount Auditor | `local_bridge` | `MIT` | 离线审计 devcontainer.json 配置中的未锁定镜像标签、低效 /mnt 绑定挂载、forwardPorts 端口冲突、特权 |
| [`dev-port-catalog`](./dev-port-catalog/) | 本地开发服务清单与端口目录器 / Local Dev Service Registry & Port Map | `local_bridge` | `MIT` | 管理多项目在宿主机与 WSL 发行版上的 本地回环 开发端口清单，防止端口冲突并导出 Markdown 与 JSON 服务目录。 |
| [`distro-backup-plan`](./distro-backup-plan/) | WSL 发行版快照与备份轮转规划器 / WSL Distro Snapshot & Backup Rotation Planner | `local_bridge` | `MIT` | 规划 WSL 发行版快照的祖父-父-子（GFS）轮转策略，估算压缩比与磁盘配额，生成 SHA-256 恢复校验清单并离线核验备份清单。 |
| [`env-diff-bridge`](./env-diff-bridge/) | 宿主机与 WSL 环境变量差异比对器 / Host vs WSL Environment Variable Diff Tool | `local_bridge` | `MIT` | 离线比对宿主机与 WSL 的声明式环境变量快照，分类缺失、漂移与大小写冲突键，并对敏感值自动执行安全脱敏。 |
| [`env-path-bridge`](./env-path-bridge/) | 跨系统环境变量与 PATH 体检器 / Cross-OS Env & PATH Hygiene Doctor | `local_bridge` | `MIT` | 解析 Windows/POSIX PATH 与 WSLENV（/p、/l、/u、/w）配置，检测重复项、被遮蔽的可执行文件与跨系统风险项 |
| [`file-assoc-auditor`](./file-assoc-auditor/) | 跨系统文件关联与 MIME 冲突审计器 / Cross-OS File Extension & MIME Handler Auditor | `local_bridge` | `MIT` | 审计 Windows 与 WSL 间的文件扩展名、MIME 类型与打开程序关联，识别歧义或高风险脚本关联并输出规范化映射矩阵 JSON。 |
| [`font-fallback-map`](./font-fallback-map/) | 跨系统终端与编辑器字体回退映射器 / Cross-OS Terminal & Editor Font Fallback Map | `local_bridge` | `MIT` | 生成跨 Windows/WSL/macOS/Linux 协同一致的中英文等宽与 Nerd 符号字体回退栈，并导出终端、编辑器 JSON  |
| [`host-service-proxy`](./host-service-proxy/) | 跨边界本地服务 CORS 与代理配置审计器 / Cross-Boundary Local API & CORS Config Linter | `local_bridge` | `MIT` | 审计 WSL 与宿主机边界上的本地反向代理路由与 CORS 策略（仅用 本地回环 与 example.test），识别通配符凭据泄漏与路 |
| [`ipc-pipe-schema`](./ipc-pipe-schema/) | 跨系统 Stdio JSON-RPC 帧协议校验器 / Cross-OS JSON-RPC & Stdio Framing Validator | `local_bridge` | `MIT` | 校验换行分隔与 Content-Length 帧格式的 JSON-RPC 2.0 Stdio 通信日志（MCP/LSP），检测 CRLF |
| [`line-ending-doctor`](./line-ending-doctor/) | 行尾符与编码体检医生 / Line Ending Doctor | `local_bridge` | `MIT` | 跨平台文本编码与 CRLF/LF/CR/混合换行符体检工具，支持 UTF-8 BOM 检测、生成 .editorconfig/.gita |
| [`make-task-bridge`](./make-task-bridge/) | Makefile 与任务脚本跨平台兼容性审计器 / Makefile / Justfile Cross-OS Portability Linter | `local_bridge` | `MIT` | 离线审计 Makefile 与任务脚本中的空格缩进错误、遗漏 .PHONY 声明、未定义变量、非可移植命令、CRLF 换行及缺失 hel |
| [`port-proxy-planner`](./port-proxy-planner/) | WSL 与宿主机端口映射规划器 / WSL-Host Port Forwarding & Conflict Planner | `local_bridge` | `MIT` | 审计多发行版 WSL 与宿主机之间的端口映射冲突、特权端口、双栈不一致与防火墙暴露风险，并输出声明式 JSON 转发规划。 |
| [`quick-app-launcher`](./quick-app-launcher/) | 跨系统应用快捷启动清单器 / Quick App Launcher | `local_bridge` | `MIT` | 基于白名单的跨系统工作区与应用快捷方式管理器，校验 URI 与应用别名并拦截危险命令，生成安全启动清单与模糊搜索索引。 |
| [`repo-relpath-qa`](./repo-relpath-qa/) | 仓库相对路径引用与断链跨平台校验器 / Repo Relative-Path & Broken-Ref Checker | `local_bridge` | `MIT` | 基于仓库文件树快照校验配置与文档清单中的相对路径引用，检测失效断链、跨系统大小写漂移、越界穿越与反斜杠分隔符问题。 |
| [`shell-alias-port`](./shell-alias-port/) | 跨终端别名与快捷函数移植转换器 / Cross-Shell Alias & Function Portability Kit | `local_bridge` | `MIT` | 离线在 Bash、Zsh、Fish 与 Nu 风格配置之间转换声明式开发别名与快捷函数，执行引号检查、内置命令冲突审计与一致性对比。 |
| [`shell-profile-lint`](./shell-profile-lint/) | 跨终端启动脚本与配置体检器 / Cross-Shell RC & Startup Profiler Linter | `local_bridge` | `MIT` | 离线体检 .bashrc、.zshrc 与 profile 启动脚本，识别启动慢热模式、重复 PATH 追加、未加引号变量展开、CRLF |
| [`win-cron-drift`](./win-cron-drift/) | 跨系统时钟漂移与时区一致审计器 / Clock Skew, Timezone & DST Sync Auditor | `local_bridge` | `MIT` | 离线对比宿主机与 WSL 的 UTC、时区偏移与单调时钟快照，诊断时钟漂移、夏令时不一致及令牌或 TLS 有效期窗口风险。 |
| [`win-env-dotenv-qa`](./win-env-dotenv-qa/) | 跨平台环境变量模板与规范审计器 / Cross-OS Dotenv Template & Schema Auditor | `local_bridge` | `MIT` | 离线审计 env.example 与 env.template 模板文件中的重复键、CRLF 与 UTF-8 BOM 问题、引号陷阱、缺 |
| [`win-env-var-lint`](./win-env-var-lint/) | 跨平台环境变量展开语法冲突审计器 / Cross-OS Shell Variable Expansion Auditor | `local_bridge` | `MIT` | 离线审计脚本与配置中的跨平台环境变量展开陷阱（%VAR%、$VAR、${VAR}），检测混合风格、未加引号展开及缺失默认值保护。 |
| [`win-file-lock-qa`](./win-file-lock-qa/) | 跨系统构建产物锁竞争与并行安全审计器 / Cross-OS Build Artifact & Lock-Contention | `local_bridge` | `MIT` | 离线分析并行构建任务的输出路径图，检测重叠写入目标、共享锁文件竞争、大小写不敏感产物竞态，并规划无冲突并行波次。 |
| [`win-line-bom-fix`](./win-line-bom-fix/) | UTF-8 BOM 换行符与行尾空白体检修复器 / UTF-8 BOM, CRLF & Trailing-Space Doctor | `local_bridge` | `MIT` | 检测并规范化文本中的 UTF-8 BOM 头、混用 CRLF/LF/CR 换行符、行尾空白、制表符缩进与缺失末尾换行，并输出精确的变更统 |
| [`win-path-case-qa`](./win-path-case-qa/) | 大小写不敏感路径冲突与 Git 兼容审计器 / Case-Insensitive Collision & Git Path QA | `local_bridge` | `MIT` | 离线扫描仓库路径清单中的 Windows/macOS 大小写折叠冲突、末尾空格或点、非法字符、保留设备名以及文件与目录同名冲突。 |
| [`win-path-sanitize`](./win-path-sanitize/) | 跨系统文件名与路径安全清洗套件 / Cross-OS Filename & Path Sanitizer Kit | `local_bridge` | `MIT` | 面向 Windows/Linux/macOS 跨系统存储安全清洗文件名与相对路径，处理非法字符、保留设备名、末尾点或空格、NFC 归一化 |
| [`win-proc-gpu-board`](./win-proc-gpu-board/) | 进程与 GPU 显存看板 / Win Proc & GPU Board | `local_bridge` | `MIT` | 离线解析 JSON/CSV 进程与 GPU 显存快照，输出高占用排行、空闲/僵尸候选、阈值告警、快照对比以及 Markdown/SVG  |
| [`win-shortcut-plan`](./win-shortcut-plan/) | 跨系统启动器与别名配置规划器 / Cross-OS Launcher & Alias Config Planner | `local_bridge` | `MIT` | 校验声明式跨系统启动器与别名配置，并生成 POSIX Shell 别名、XDG Desktop 模板及正斜杠 Windows 快捷方式元 |
| [`win-task-cron-map`](./win-task-cron-map/) | Cron 表达式与计划任务规范双向映射器 / Cron Expression to Scheduled-Task Spec Map | `local_bridge` | `MIT` | 在 5 字段 Cron 表达式与声明式跨系统计划任务 JSON 规范之间双向转换，提供自然语言摘要与确定性下次运行时间预览。 |
| [`win-wsl-alias-qa`](./win-wsl-alias-qa/) | 终端别名冲突与内置命令遮蔽审计器 / Shell Alias Collision & Shadowing Auditor | `local_bridge` | `MIT` | 审计声明式终端别名映射表中的循环别名、核心命令遮蔽（ls、cd、git、grep）、危险破坏性参数、重复定义与 DrvFs 目标路径。 |
| [`win-wsl-git-cfg`](./win-wsl-git-cfg/) | 跨系统 Git 全局配置一致性与性能审计器 / Cross-OS Git Config Portability Auditor | `local_bridge` | `MIT` | 审计 Windows 与 WSL 环境下的声明式 INI gitconfig 快照，检查 autocrlf、filemode、symli |
| [`win-wsl-line-len`](./win-wsl-line-len/) | 超长路径与深层嵌套目录跨平台体检器 / Long-Path & Deep-Tree Repo Hygiene Audit | `local_bridge` | `MIT` | 扫描仓库文件清单中逼近或超过 Windows 260 字符 MAX_PATH 上限的路径（支持检出根路径前缀预算）、过深目录嵌套及超长文 |
| [`win-wsl-path-bridge`](./win-wsl-path-bridge/) | Win-WSL 路径桥接器 / Win-WSL Path Bridge | `local_bridge` | `MIT` | 纯 Python 双向转换 Windows、WSL 挂载路径与 UNC WSL 路径，支持 Shell 转义、批量转换与跨系统命名冲突检 |
| [`win-wsl-perf-qa`](./win-wsl-perf-qa/) | 跨系统构建与文件监听瓶颈诊断器 / Cross-OS Build & Watcher Bottleneck Audit | `local_bridge` | `MIT` | 离线分析构建与文件监听清单，识别 /mnt 高频变更目录、评估 inotify 监听耗尽风险、测算迁往原生 Linux FS 的加速收益 |
| [`win-wsl-perm-qa`](./win-wsl-perm-qa/) | 跨系统文件权限位与 DrvFs 元数据审计器 / Cross-OS File Mode & DrvFs Metadata Auditor | `local_bridge` | `MIT` | 审计八进制文件与目录权限清单及 WSL 自动挂载参数（metadata、umask、fmask、dmask），识别 0777 过宽默认权 |
| [`win-wsl-port-map`](./win-wsl-port-map/) | 多项目端口分配表与服务发现映射器 / Multi-Project Port Allocation & Env Spec | `local_bridge` | `MIT` | 为多项目与多 WSL 发行版分配确定性、无重叠的端口区间，检测端口冲突并导出整洁的 本地回环 服务发现映射表与配置片段。 |
