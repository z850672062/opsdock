# 更新日志

本项目遵循 [语义化版本](https://semver.org/lang/zh-CN/)。

## [1.4.0] - 2027-01-01

### 新增

- 新增「配置备份」模块（`/config-backups`）：华为 / H3C / 思科 / 锐捷 路由器、交换机、防火墙通过只读 SSH 自动抓取当前配置；深信服 AC 等设备通过网页导出后手工上传；设备分组、批量备份、按设备查看失败原因、历史版本下载、全部备份 ZIP 导出
- 配置版本按内容去重：每台设备保留最近 30 个有变更的版本、最多 90 天，最新版永久保留；备份进度与逐台设备详情实时展示
- 从拓扑导入备份设备：拓扑编辑器新增「备份配置」入口，自动带入路由器 / 交换机 / 防火墙与深信服 AC，跳过无线 AP、自定义设备、不支持的厂商以及已存在的设备
- 拓扑节点支持双击就地重命名（Enter / 失焦保存，Esc 取消，缩放画布后保持对齐）

### 文档

- 补充配置备份使用说明、安全边界与 Windows Docker Desktop 命名卷迁移建议；清理部署文档中的本机绝对路径示例

### 验证

- 后端测试扩充到 51 项并全部通过（新增 `backend/tests/test_config_backup.py` 10 项，含基于伪 SSH 服务端的真实拉取 / 认证失败 / 密钥登录测试）；前端 `vite build` 通过

## [1.3.5] - 2026-12-30

### 改进

- 前端 `api()` 支持 `timeoutMs` 超时（AbortController）；`/auth/status` 与 `/auth/me` 增加 8 秒超时：遇到浏览器端请求被卡住/挂起时不再无限白屏，超时后按未登录处理并进入登录页（排查环境问题更容易）

## [1.3.4] - 2026-12-27

### 修复

- 修复点击「浏览…」不弹选择框、助手无响应/退出的问题：文件选择框改由**独立的 STA PowerShell 进程**（新增 `launcher/pick-dialog.ps1`）弹出，不再在后台 HTTP Job 进程里直接创建 WinForms 窗体
- 启动助手 v1.3.0：后台 HTTP 服务 Job 若异常退出，托盘侧每 5 秒检查并自动重启；新增运行日志 `%LOCALAPPDATA%\OpsDockLauncher\launcher.log`（托盘菜单「查看运行日志」）；`/pick` 结果通过临时文件回传（UTF-8，支持中文路径）
- `install-launcher.ps1` 同步复制 `pick-dialog.ps1`；前端遇到旧版助手（/pick 返回 404）会提示重新安装更新助手

## [1.3.3] - 2026-12-27

### 新增

- 本地工具编辑弹窗新增「浏览…」按钮：调用本机启动助手（`POST /pick`，助手 v1.2.0）弹出 Windows 原生文件 / 文件夹选择框，选中后自动填入完整路径；程序名为空时自动用 exe 文件名填充名称；助手未运行时提示并可手动粘贴路径
- 助手新增 `/pick` 接口（同样校验令牌；file 使用 OpenFileDialog，folder 使用 FolderBrowserDialog，置顶显示）

## [1.3.2] - 2026-12-27

### 修复

- 启动助手 HTTP 请求解析改为**按字节读取**（请求头读到 `\r\n\r\n`，请求体按 `Content-Length` 字节数读满后再按 UTF-8 解码），修复工具路径含中文等多字节字符时读取请求体超时（`调用"Read"时发生异常 ... 连接尝试失败`）的问题
- 助手版本 1.1.0；仅后端版本号升到 1.3.2（不动前端依赖清单）

## [1.3.1] - 2026-12-27

### 修复

- Windows 启动助手脚本（`launcher/*.ps1`）改为 **UTF-8 with BOM** 保存，修复 Windows PowerShell 5.1 把无 BOM 的 UTF-8 当 ANSI 读取导致中文乱码、解析报错（`意外的标记 wscript.exe` 等）的问题
- `install-launcher.ps1` 生成的 `start-hidden.vbs` 改用 UTF-16 LE（带 BOM）写入，兼容含中文的用户名路径
- 仅后端版本号升到 1.3.1（不改前端 `package.json`，避免无谓触发 `npm ci` 重新下载依赖）

## [1.3.0] - 2026-12-27

### 新增：本地工具快速启动（`/launchpad` + `Ctrl+K`）

- **本地工具卡片墙**：按分类展示常用软件（首次启动内置示例：CrystalDiskInfo、CrystalDiskMark、AIDA64 Extreme、Wireshark），一键在**当前电脑**启动；支持搜索、分类筛选、置顶、停用、启动次数 / 最近启动时间
- **网页维护工具清单**：新增 / 编辑 / 删除；字段含名称、分类、Emoji 图标、类型（程序 exe / 文件夹 / 网页链接）、路径（支持 `%ProgramFiles%` 等环境变量）、启动参数、工作目录、管理员运行（UAC）、说明、置顶、启用；空状态可「添加常用示例」
- **本机启动助手**（`launcher/`，Windows PowerShell 绿色脚本，无第三方依赖）：托盘图标常驻，只监听 `127.0.0.1:18765`，每次启动请求校验 `X-OpsDock-Token`；`/ping` 供网页检测在线；自动设置登录自启（启动文件夹快捷方式 + 隐藏启动 VBS）；`install-launcher.ps1` / `uninstall-launcher.ps1` 一键安装卸载；支持管理员运行（Start-Process -Verb RunAs）
- **本机助手设置弹窗**：在线检测、下载 zip（`GET /launchpad/agent/download`）、复制令牌、复制安装命令、重置令牌（旧令牌立即失效）
- **Ctrl+K 全局快速启动**：任意页面 Ctrl+K / 点击顶栏「搜索」弹出搜索框，同时搜索本地工具与导航台链接；↑↓ 选择、Enter 启动 / 打开、Esc 关闭；未安装助手时自动跳转到本机助手设置
- **审计与统计**：每次启动 / 失败写审计（`launchpad.launch`）；`POST /launchpad/tools/{id}/launched` 统计启动次数与最近启动时间
- **网页链接类型**工具无需助手，直接新标签打开
- 后端新增 `local_tools` 表（create_all 自动建表）与 `/api/v1/launchpad/*` 接口；新增 `tests/test_launchpad.py`，共 42 项测试通过
- Dockerfile 打包 `launcher/` 目录；README / DEPLOYMENT 新增说明章节

## [1.2.0] - 2026-12-25

### 新增（AI 助手增强，借鉴 pi-web 的会话工作区思路）

- **会话分支**：助手消息支持「分支」（从该消息创建独立新会话）；用户消息支持「编辑并分支重发」（以编辑后的内容创建分支会话并自动重新提问）
- **重新生成**：最后一条助手回答可一键重新生成（删除该回答及后续工具消息后重新请求模型）
- **引用其他会话（`#`）**：输入框键入 `#` 选择其他会话作为背景资料（最多 3 个，记录快照存在消息上并在模型上下文中截断注入；导出时也会标注）
- **上下文压缩**：把较早的消息交给模型归纳成一条「历史摘要」，保留最近几条消息继续对话；后续请求自动把摘要作为 system 上下文，界面以摘要卡片展示
- **会话搜索 / 导出**：侧栏可按标题或消息内容搜索会话；对话可导出为 Markdown / JSON
- **token 用量与上下文占用**：记录每次回答的 token 用量（优先用模型返回的 usage，否则按字符估算）；对话页头部显示当前上下文约多少 tokens 与消息数
- **消息操作**：消息支持复制；AI 回复支持分支 / 重新生成
- **轻量自动迁移**：新增 `ensure_schema()`，启动时自动为已有数据库补齐新增的可空列（`ai_messages.refs` / `ai_messages.usage`），SQLite / MySQL 通用，旧数据无需重建

### 测试

- 新增会话分支 / 搜索 / 导出、引用会话注入、重新生成、上下文压缩、自动补列等用例，共 40 项通过

## [1.1.0] - 2026-12-21

### 新增

- **MySQL 数据库支持**：新增 `PyMySQL` 驱动与引擎连接池参数（`pool_pre_ping` / `pool_recycle`）；`DATABASE_URL=mysql+pymysql://...` 即可切换（同时兼容 PostgreSQL）
- `docker-compose.mysql.yml`：可选的 MySQL 8.4 服务（utf8mb4、健康检查、命名卷 `opsdock_mysql`），与主 compose 叠加使用：`docker compose -f docker-compose.yml -f docker-compose.mysql.yml up -d --build`
- 数据迁移脚本 `backend/scripts/migrate_sqlite_to_mysql.py`（+ 服务 `app/services/db_migrate.py`）：把现有 SQLite 数据（全部表）迁移到 MySQL / PostgreSQL，带目标非空保护与 `--replace`
- 非 SQLite 模式下的数据备份：`系统设置 → 数据备份` 导出 `database_dump.json`（全部表 JSON）+ uploads
- 文档：`docs/DEPLOYMENT.md` 新增「使用 MySQL」章节与 FAQ 说明；`.env.example` 增加 MySQL 配置示例；README 中英文更新
- THIRD_PARTY_NOTICES 补齐后端依赖（paramiko / pysnmp / APScheduler / openpyxl / PyMySQL）

### 说明

- 解决 Docker Desktop（Windows）上 SQLite 文件锁在 Windows 目录挂载上不可靠、反复 `database is locked` 的问题（默认仍为 SQLite，Linux 下不受影响）
- 测试：新增 MySQL 方言 DDL/查询编译测试与 SQLite 数据迁移测试，共 36 项通过

## [1.0.1] - 2026-12-21

### 修复

- favicon 获取失败不再返回 404，改为返回 `204 No Content`（前端仍回退到首字母图标），消除导航台控制台满屏的 404 报错
- 增加 favicon 负面缓存（24 小时）：取不到图标的站点不再每次打开页面都重复请求
- 链接卡片图标 `<img>` 改为懒加载

## [1.0.0] - 2026-12-21（M6：收尾发布）

### 新增

- 文档：`docs/DEPLOYMENT.md`（部署、环境变量、备份与恢复、升级、Nginx / Caddy 反代及 SSE 配置、常见问题 FAQ）
- 文档：`docs/ACCEPTANCE.md`（V1.0 验收对照表与已知限制）
- 文档：`templates/commands/README.md`（命令模板结构、参数类型、过滤器、测试与贡献方式）
- 系统设置「关于」卡片：版本 1.0.0、GitHub 仓库 / 部署文档 / 验收对照链接；数据备份卡片补充恢复说明
- README（中 / 英文）补充文档索引，徽章更新为 v1.0.0

### 说明

- 六个核心模块（链接导航、工具箱、命令生成器、网络拓扑、一键巡检、AI 助手）全部完成，发布 v1.0.0
- 后端测试 33 项通过；前端构建通过
- 后续 P1 / P2 规划（Webhook 通知、巡检趋势、光功率、配置基线、巡检 AI 解读、MCP Server、多用户与角色、拓扑自动发现等）见 PRD

## [0.5.4] - 2026-12-21

### 改进

- AI 输出要求为 Markdown 格式：系统提示词明确要求使用标题 / 列表 / 表格 / 加粗 / 行内代码 / 代码块（不输出 HTML）
- 对话页 Markdown 渲染升级：支持 GFM 表格、无序 / 有序列表、标题层级、引用块、分割线、加粗、行内代码、链接；仍先做 HTML 转义防注入

## [0.5.3] - 2026-12-21

### 修复

- 适配 OpenCode Go 网关：对 opencode.ai 的模型服务自动附加 `x-opencode-session` 请求头（每个会话一个稳定 ID，用于路由与提示缓存；命令生成使用独立固定会话）；修复 `HTTP 400 MissingSessionID`
- 所有模型请求使用自有 User-Agent（`OpsDock/<version>`），替代 httpx 默认 UA，符合 OpenCode Go 对客户端的要求；其他服务商不受影响

## [0.5.2] - 2026-12-21

### 修复

- AI 对话：修复后端 SSE 返回的 error 事件被前端收尾逻辑清掉、页面看起来“没有任何返回”的问题；现在会在对话区显示可关闭的红色错误条并弹 toast，错误原因一目了然
- 模型请求：去掉 `tool_choice` 字段以兼容更严格的网关；支持 `reasoning_content` 推理内容；模型返回空内容时给出明确报错而不是保存空回复
- 后端日志：AI 请求失败 / 会话异常写入日志（`docker compose logs opsdock` 可查）

## [0.5.1] - 2026-12-21

### 新增 / 改进

- 模型设置：点击「测试连接」成功后会把 /models 返回的模型列表填入“模型名”下拉框（可搜索、也可直接输入自定义模型名）；编辑已有模型服务时会自动拉取一次模型列表
- docker-compose 增加 `init: true`，容器信号处理更规范，减少 Docker Desktop 停止容器卡住的情况

## [0.5.0] - 2026-12-21（M5：AI 助手）

### 新增

- 后端：`ai_providers`、`ai_conversations`、`ai_messages`、`ai_pending_actions` 四张表（启动自动建表）
- 模型服务管理：OpenAI 兼容接口多服务配置、API Key 加密、默认模型、测试连接（/models）、会话级模型切换
- Agent 引擎：流式对话（SSE）、工具调用循环（单轮最多 8 次）、18 个工具（10 只读 + 8 写）、工具结果截断 8KB
- 写操作确认流：`pending → approved / rejected / expired`，确认 / 取消后自动续跑对话；同一消息多个写操作逐个确认；10 分钟过期；防重复执行
- 审计：`ai.tool_call` 记录工具、参数、确认人、结果
- 命令兜底生成接口 `/ai/command-generate`（使用默认模型，记录到命令生成历史 source=ai）
- 前端 `/ai`：会话列表、流式对话、Markdown/代码块渲染与复制、工具调用折叠结果、确认卡片（确认执行 / 取消）、停止生成、模型设置弹窗（增删改 / 测试 / 设为默认 / OpenCode 订阅模板）
- 命令生成器与模板生成页接入「AI 兜底生成」弹窗：生成、复制、复制代码块命令、另存为自定义模板
- 测试：新增 AI 相关后端测试（模拟 OpenAI 兼容服务：流式只读工具调用、写操作确认 / 取消 / 过期 / 重复确认、审计、命令生成），共 32 项通过

## [0.4.4] - 2026-12-21

### 新增 / 修复

- 新增 / 编辑巡检目标时，关联平台链接会自动填充主机 / IP：URL 类型填完整 URL；SNMP / SSH / 端口类型从链接 URL 中提取主机名或 IP（优先内网地址）
- 修复目标弹窗中“凭据”下拉在未选择时显示 “0” 的问题，改为显示占位提示；无对应类型凭据时给出引导

## [0.4.3] - 2026-12-21

### 修复

- URL / TCP 端口巡检遇到 `localhost`、`127.0.0.1`、`::1` 且容器内连接失败时，自动改用 `host.docker.internal` 重试访问宿主机上的服务（例如本机的 IT 资产管理系统 dev server），成功时在说明中标明；非本地地址行为不变
- docker-compose 增加 `extra_hosts: host.docker.internal:host-gateway`，兼容 Linux Docker 引擎

## [0.4.2] - 2026-12-21

### 新增

- 巡检运行详情：检查项可点击展开，查看完整说明 / 报错、指标 JSON、耗时，并支持复制报错；“仅显示异常项”仍可用
- 结果中附带目标地址与关联链接：每个目标 header 显示地址，并提供“打开链接 / 打开关联平台”按钮（遵循内网 / 外网模式）
- URL 检查支持自签名 HTTPS：默认证书校验失败时回退为忽略校验完成可用性检查，并新增“SSL 证书信任”警告项；配置 `verify_ssl: false` 可直接关闭证书校验
- SSL 证书到期检查改为不校验证书链读取（基于 cryptography 解析），自签名证书也能正确显示到期天数与是否自签

## [0.4.1] - 2026-12-21

### 新增

- 巡检范围新增“导航台全部链接”（scope: links）：直接巡检首页所有平台链接的可用性并回写状态灯，无需逐个建巡检目标；支持定时任务
- 首页新增“巡检全部平台”按钮，一键巡检并跳到运行详情
- 新增 / 编辑 URL 巡检目标时，选择“关联平台链接”自动填充名称与 URL（优先内网地址）

### 修复

- 巡检目标弹窗中“高级配置”说明文字与输入框并排挤压的布局问题

## [0.4.0] - 2026-12-18（M4：一键巡检）

### 新增

- 后端：`credentials`、`inspection_targets`、`inspection_schedules`、`inspection_runs`、`inspection_results` 五张表（启动自动建表）
- 凭据加密（AES-256-GCM，主密钥来自 `OPSDOCK_SECRET_KEY` / `data/secret.key`）；凭据 CRUD、格式检查、被引用保护
- 巡检目标 CRUD 与类型校验（URL / 端口 / SSH / SNMP 凭据必须匹配类型）；单目标测试接口
- 巡检引擎：URL（状态码 / 耗时 / 证书 / 关键词）、TCP 端口、Linux 服务器（SSH：系统信息 / CPU / 内存 / 磁盘 / 服务 / NTP）、网络设备（SNMP：可达性 / 接口 / 利用率与错包采样 / 华为 H3C Cisco CPU·内存·温度；SSH：版本 / 接口摘要 / CPU / 内存）
- 后台并发执行（10 线程）、运行进度写入 `summary`、链接状态灯回写
- 报告导出：自包含 HTML 与 Excel（汇总 / 明细 / 异常项）
- 定时巡检：Cron 校验、下次运行时间计算、APScheduler 注册 / 同步 / 恢复
- 接口：`/credentials*`、`/inspection/targets*`、`/inspection/runs*`（含 `/report?format=html|xlsx`）、`/inspection/schedules*`、`/inspection/overview`
- 前端：巡检中心（概览 / 一键巡检范围选择 / 历史）、巡检目标、凭据管理、定时任务、运行详情（进度轮询 / 分组结果 / 异常筛选 / 导出报告）；拓扑状态叠加与首页状态灯接入真实巡检状态
- 测试：新增巡检相关后端测试（加密、解析器、限速计算、模拟 SNMP、凭据 / 目标 CRUD、URL 巡检与报告、定时任务），共 25 项通过

## [0.3.0] - 2026-12-18（M3：网络拓扑）

### 新增

- 后端：`topologies` 表；`/topologies` 列表 / 创建 / 详情 / 修改（version 乐观锁，冲突返回 409 VERSION_CONFLICT）/ 复制 / 删除 / JSON 导入 / 导出
- 数据校验：节点 / 连线 id 唯一、连线引用存在的节点、不能自连
- 前端 `/topology`：拓扑列表（SVG 缩略预览、园区网与数据中心示例、导入 JSON、复制 / 删除 / 导出）
- 前端 `/topology/:id` 画布编辑器：SVG 自绘（平移 / 缩放 / 拖拽节点 / 边缘圆点连线 / 平行连线错开 / 框选 / 多选 / 复制粘贴 / 删除 / 撤销重做）
- 节点与连线属性面板；自动保存 + 显式保存 + 版本冲突处理；状态叠加开关；导出 JSON / SVG
- 拓扑 → 命令生成器联动：按节点厂商筛选模板并预填管理 IP / 接口 / 描述后自动生成
- 命令生成页支持 `prefill` 查询参数预填参数
- 测试：新增拓扑后端测试（CRUD、乐观锁、复制、导入导出、校验），共 18 项通过

## [0.2.0] - 2026-12-18（M2：命令生成器）

### 新增

- 命令模板引擎：Jinja2 沙箱渲染、参数 Schema 校验、端口列表展开（`GE0/0/1-4,6`）、VLAN 列表压缩（`10 20 30 to 32` / `10,20,30-32`）、掩码换算
- 内置 36 个模板：华为 / H3C / Cisco / 锐捷 × 9 类场景（VLAN 创建与删除、Access、Trunk、接口描述与启停、VLANIF/SVI 网关、LACP 聚合、静态路由/默认路由、查看与保存）
- 模板库页面：搜索、厂商 / 分类筛选、生成历史抽屉（回填参数再生成、复制、清空）
- 生成页：Schema 驱动的参数表单、带注释讲解版 / 纯命令版切换、复制、高风险模板“我已核对”确认
- 模板管理：自定义模板 CRUD、内置模板停用 / 克隆、JSON / YAML 导入导出（导入跳过 / 覆盖）
- 接口：`/command-templates`（列表 / 详情 / 创建 / 修改 / 删除 / 克隆 / 渲染 / 导入导出）、`/command-history`
- 测试：新增 7 项后端测试（全部内置模板 examples 逐个校验渲染、参数校验、CRUD / 克隆 / 只读限制、导入导出、历史），共 17 项通过

## [0.1.0] - 2026-12-18（M1：基座与导航）

### 新增

- 项目基座：FastAPI 后端 + Vue 3 前端 + SQLite（单容器 Docker 部署）
- 首次初始化管理员口令；口令登录 / 退出 / 修改口令；登录失败限流；会话 Cookie
- 链接导航：分类（两级）管理、链接 CRUD、搜索、标签、置顶、最近访问与点击统计、内外网双地址切换、图标（favicon 自动获取 / 自定义 / 字母兜底）、状态灯位
- 浏览器书签 HTML 导入（预览、去重、按文件夹建分类）、JSON 导入导出、拖拽排序
- 系统设置：站点名称、时区、主题（亮 / 暗 / 跟随系统）；数据备份导出（zip）
- 审计日志：登录、链接 / 分类写操作、导入、设置、备份等记录与查询
- 工具箱：内置 17+ 小工具（子网 / CIDR 与 VLSM、进制、JSON、Diff、Base64/URL、时间戳、正则、Hash、JWT、UUID/随机密码、Cron、端口速查、DNS/TCP/SSL/HTTP 查询）与自定义外链工具
- 仓库工程化：Dockerfile、docker-compose、MIT LICENSE、README、THIRD_PARTY_NOTICES、CONTRIBUTING、SECURITY；`docs/PRD.md`
- 后端测试（pytest，10 项通过）

### 已知限制（按计划在后续里程碑交付）

- 命令生成器（M2）、网络拓扑（M3）、一键巡检（M4）、AI 助手（M5）目前为占位页
- 多用户 / 角色界面、Webhook 通知、PDF 导出、MCP 等列为 V1.1+
