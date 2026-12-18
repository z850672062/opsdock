# OpsDock（运维码头）产品需求文档（PRD）

| 项目 | 内容 |
| --- | --- |
| 文档版本 | v1.0（初稿） |
| 日期 | 2026-12-18 |
| 产品名称 | OpsDock（中文名：运维码头） |
| 仓库名 | `opsdock` |
| 开源许可证 | MIT |
| 界面语言 | 简体中文（V1 仅 zh-CN） |
| 文档状态 | 待评审 |

**修订记录**

| 版本 | 日期 | 说明 |
| --- | --- | --- |
| v1.0 | 2026-12-18 | 首版，基于需求沟通结论编写 |

---

## 1. 背景与问题

运维工作覆盖面很广：网络运维、桌面运维、系统与服务器、云原生 CI/CD、云平台、数据库、监控（Zabbix / Prometheus）、网络与信息安全…… 日常工作中存在几个反复出现的痛点：

1. **入口分散**：运维平台众多（监控、CI/CD、云平台、堡垒机、工单、文档……），链接散落在浏览器书签里，找起来费时。
2. **工具零散**：子网划分、格式转换、证书查看等小工具散落在各个网站，有的还要联网搜索。
3. **经验难沉淀**：交换机 / 路由器配置命令依赖记忆和翻笔记；新同事上手慢，模板难共享。
4. **拓扑靠画图软件**：网络拓扑用 Visio / draw.io 手工维护，和实际状态、管理入口、配置生成脱节。
5. **巡检靠手工**：逐台登录设备、逐个点开链接看状态，过程重复、结果难留档、报告靠手写。
6. **AI 与工具割裂**：大模型很强，但接不到自己的系统数据上，也不能安全地替人执行操作。

OpsDock 的思路：**把散落的运维平台、工具和设备停靠到一个工作台**——一个可自托管、可 Docker 一键部署、开源（MIT）的运维统一工作台。

---

## 2. 产品定位、目标与非目标

### 2.1 一句话定位

> OpsDock（运维码头）：面向个人与小型团队的**开源自托管运维统一工作台**，把平台入口、小工具、AI 助手、网络拓扑、设备命令生成和一键巡检收拢到一个界面里。

### 2.2 目标

| 编号 | 目标 | 说明 |
| --- | --- | --- |
| G1 | 一个入口找得到 | 所有运维平台链接集中管理，支持分类、搜索、标签、置顶、最近访问，快速跳转。 |
| G2 | 常用小工具随手用 | 内置一批离线可用的网络 / 编码 / 运维速查小工具，并支持收藏自定义外链工具。 |
| G3 | 对话即操作 | 接入 OpenCode 订阅等 OpenAI 兼容大模型，AI 能调用系统接口查询数据；写操作经用户确认后执行并留审计。 |
| G4 | 拓扑画得出、用得上 | 拖拽绘制网络拓扑，节点联动巡检状态与管理入口，并能基于拓扑生成设备配置。 |
| G5 | 命令查得到、填得出 | 搜索场景 → 选模板 → 填参数 → 生成带注释的配置；模板库没有的场景由 AI 兜底生成。 |
| G6 | 巡检一键出报告 | 对导航链接、服务器、网络设备做可用性与健康巡检，支持定时与一键触发，导出 HTML / Excel 报告。 |
| G7 | 好部署、可开源 | 个人 / 小团队内网 Docker 一键部署；MIT 许可，具备开源协作所需的结构与文档。 |

### 2.3 非目标（V1 明确不做）

- 不做桌面运维、IT 资产管理、数据库备份 / 数据库管理、CI/CD 管理、云平台资源管理等功能模块。
- 不做设备配置下发 / 自动变更：命令生成器只负责生成与复制，巡检只做只读采集，AI 不直接连接设备写配置。
- 不做 SNMP（LLDP / CDP）拓扑自动发现（列入 V1.5+ 路线图）。
- 不做监控平台替代品：不存储时序指标，不替代 Zabbix / Prometheus；V1 仅做导航链接跳转与状态巡检。
- 不做复杂多租户、RBAC 管理界面、SSO / LDAP（V1 预留用户与角色数据模型）。
- 不做移动 App；移动端仅保证基础浏览可用。
- 不做 AI 模型训练 / 微调；不做文档 RAG 知识库（P1）。

### 2.4 成功标准（可度量）

| 指标 | 目标值 |
| --- | --- |
| 部署到可用 | 新用户按 README 执行 `docker compose up` 后 10 分钟内完成登录、导入链接并跑通首次巡检 |
| 找平台 | 首页搜索或 ≤ 2 次点击直达目标平台 |
| 出命令 | 从搜索到复制一条 VLAN 配置 ≤ 1 分钟 |
| 巡检报告 | 50 个目标一键巡检 ≤ 90 秒完成（默认并发 10，视网络环境）；报告一键导出 |
| 审计完整性 | AI 触发的写操作 100% 经过确认并产生审计记录（0 例外） |

---

## 3. 用户与使用场景

### 3.1 目标用户

| 角色 | 说明 | 关注点 |
| --- | --- | --- |
| 个人运维工程师（主要用户） | 在自己电脑、小主机或 NAS 上 Docker 部署，浏览器访问 | 快速找入口、快速出命令、一键巡检、AI 提效、零运维成本 |
| 小型团队（2–10 人） | 部署在内网服务器，成员共用链接库、模板库、巡检任务与报告 | 共享沉淀、结果可导出、操作可追溯 |

**V1 账号模型**：单一口令（管理员身份），满足个人与小团队共享；系统提前预留 `users` 表与角色枚举（admin / operator / viewer），多用户界面在 V1.1 提供。

### 3.2 典型场景

1. **早上开工**：打开 OpsDock 首页 → 搜索“zabbix” → 新标签页打开监控；首页状态条显示昨晚定时巡检有 2 项失败 → 点开看详情。
2. **新增平台入口**：拖一个书签进分类，或一次性导入浏览器书签文件（Chrome / Edge 导出 HTML），预览勾选后入库；“内网 / 外网”一键切换链接地址。
3. **临时查个计算**：切到工具箱 → 子网计算器 → 输入 `192.168.10.0/24` 并填 3 个子网需求 → 得到 VLSM 划分方案；或做 JSON 格式化、时间戳转换、Cron 表达式解析。
4. **上架新交换机配 VLAN**：命令生成器搜“vlan 划分” → 选华为 / H3C / Cisco / 锐捷对应模板 → 填 VLAN ID `10`、名称 `office`、端口 `GE0/0/1-4` → 生成“带注释讲解版 + 纯命令版” → 一键复制。
5. **新业务场景没模板**：AI 兜底生成 → 填厂商和需求 → 得到配置与说明（带“请人工核对”提示）→ 可另存为模板复用。
6. **拓扑梳理与联动**：在拓扑画布拖出“核心交换机—接入交换机—防火墙—服务器” → 保存；打开“巡检状态”叠加后，故障节点变红；选中接入交换机 → 直接按模板生成它的配置。
7. **和 AI 对话办事**：
   - “上周巡检有哪些失败项？”→ AI 调只读工具查巡检记录并汇总。
   - “新建一个叫 Grafana 的链接，放监控分类，http://10.0.0.10:3000”→ AI 给出确认卡 → 用户点“确认执行”→ 写入成功 → 审计日志留痕。
8. **定时巡检**：设置每周一 08:30 巡检全部目标 → 结束后在历史里查看 / 导出 HTML、Excel 报告给主管。

### 3.3 关键假设与约束

- 系统部署在**内网**：能访问内网平台、服务器与网络设备；个人电脑需连通部署主机（或本机 Docker）。
- 巡检使用**只读凭据**（建议为巡检单独建低权限账号）。
- 大模型通过 **OpenAI 兼容接口**接入（OpenCode 订阅等），需要用户自行提供 base_url / api_key / 模型名；系统不内置任何厂商密钥。
- 浏览器：近两年 Chrome / Edge / Firefox / Safari 桌面版为主；PC 优先（≥ 1366×768），移动端只保证基础查看。
- 一切数据本地存储（SQLite 文件 + 本地目录），不引入外部 SaaS；除“用户主动配置的 AI 服务”和“用户触发的网络探测”外，系统不向外发请求。

---

## 4. 产品总体设计

### 4.1 模块总览

| 模块 | 说明 | 对应页面 |
| --- | --- | --- |
| 链接导航 | 平台链接 + 外链工具的统一入口，分类 / 搜索 / 标签 / 置顶 / 图标 / 内外网双地址 / 状态灯 / 书签导入导出 | `/` 导航台 |
| 小工具 | 内置离线小工具（子网计算、编码、转换、速查等）+ 自定义外链工具 | `/tools` 工具箱 |
| AI 助手 | OpenAI 兼容模型配置、对话、工具调用、写操作确认、审计、命令兜底生成 | 全局右侧抽屉 + `/ai` 完整页 |
| 网络拓扑 | 拖拽拓扑画布、节点 / 连线属性、多拓扑、JSON 导入导出、巡检状态叠加、拓扑生成配置 | `/topology`、`/topology/:id` |
| 命令生成器 | 厂商 × 场景模板库、搜索、参数表单、带注释配置生成、复制、历史、自定义模板、AI 兜底 | `/commands` |
| 一键巡检 | 目标与凭据管理、URL / 端口 / SSH / SNMP 巡检、一键与定时任务、结果、报告导出、状态回写 | `/inspection` 等 |
| 系统与审计 | 口令登录、设置、审计日志、备份导出、用户体系预留 | `/settings`、`/audit` |

### 4.2 优先级定义

| 优先级 | 含义 |
| --- | --- |
| P0 | V1.0 必须交付，验收必查 |
| P1 | V1.x 增强（V1.1 / V1.5） |
| P2 | 远期路线（V2+） |

### 4.3 信息架构与页面清单

| 路由 | 页面 | 说明 |
| --- | --- | --- |
| `/login` | 登录 | 口令登录；首次访问进入初始化设置口令 |
| `/` | 导航台（首页） | 顶部分类筛选 + 全局搜索；分类链接卡片 / 列表；最近访问；上次巡检状态条；AI 助手悬浮入口 |
| `/tools` | 工具箱 | 内置工具分类 + 自定义外链工具 |
| `/commands` | 命令生成器 | 搜索、厂商 / 分类筛选、模板列表、AI 兜底入口、生成历史 |
| `/commands/templates/:id` | 模板生成页 | 参数表单 + 预览（带注释版 / 纯命令版）+ 复制 |
| `/commands/manage` | 模板管理 | 自定义模板 CRUD、克隆内置模板、导入导出 |
| `/topology` | 拓扑列表 | 多拓扑管理：新建 / 复制 / 删除 / 导入 |
| `/topology/:id` | 拓扑编辑器 | 画布、节点 / 边属性面板、状态叠加、生成配置 |
| `/inspection` | 巡检中心 | 概览、一键巡检、最近运行、状态统计 |
| `/inspection/targets` | 巡检目标 | 目标 CRUD、分组、关联链接、单项测试 |
| `/inspection/credentials` | 凭据管理 | SSH / SNMP 凭据 CRUD（掩码显示） |
| `/inspection/schedules` | 定时任务 | Cron 定时巡检任务 CRUD |
| `/inspection/runs` | 巡检历史 | 运行列表、筛选 |
| `/inspection/runs/:id` | 巡检详情 | 结果明细（按目标 / 按检查项）、导出 HTML / Excel |
| `/ai` | AI 助手 | 全屏对话页（与全局抽屉同一后端会话） |
| `/audit` | 审计日志 | 写操作、AI 工具调用、登录等记录查询 |
| `/settings` | 系统设置 | 基础设置、AI 服务配置、备份、用户（预留） |

### 4.4 关键设计原则

1. **自托管、本地优先**：数据都在自己机器上；不设遥测；外发请求仅限用户配置的 AI 服务与用户触发的探测。
2. **人在回路**：AI 的写操作必须经用户确认；提示“AI 生成，请人工核对”；不自动下发设备配置。
3. **只读巡检、复制使用**：巡检不改设备；命令生成器只输出文本供复制。
4. **模板可扩展**：命令模板用 YAML 维护，仓库内置模板 + 用户自定义模板双轨，方便社区贡献。
5. **预留演进**：用户 / 角色、MCP、自动发现拓扑等已在数据模型与接口层面预留位置。
6. **中文优先、清晰克制**：中文界面，PC 优先，信息密度适中，深浅色主题。

---

## 5. 功能需求

> 编号规则：`FR-<模块>-<序号>`。MUST / SHOULD 对应 P0 / P1。

### 5.1 链接导航（FR-LINK）

**概述**：可自定义的运维平台入口导航，支持分类、搜索、标签、内外网双地址、图标、状态灯、书签导入与 JSON 导入导出。

| 编号 | 功能 | 说明 | 优先级 |
| --- | --- | --- | --- |
| FR-LINK-01 | 分类管理 | 分类新增、重命名、删除、排序、折叠；支持多级（建议最多 2 级）；删除非空分类需确认，其下链接移入“未分类” | P0 |
| FR-LINK-02 | 链接 CRUD | 字段：名称、URL、描述、分类、标签、图标、排序、备注；名称 / URL 必填并校验 URL 格式 | P0 |
| FR-LINK-03 | 图标 | 自动获取 favicon（失败时用首字母色块兜底）；支持自定义图标 URL 或上传图片（限制大小 / 类型） | P0 |
| FR-LINK-04 | 搜索 | 按名称、URL、描述、标签模糊搜索；支持拼音首字母匹配（如 `zbx` → Zabbix） | P0（拼音 P1） |
| FR-LINK-05 | 标签 | 链接可打多个标签；支持按标签筛选 | P0 |
| FR-LINK-06 | 置顶与排序 | 拖拽排序；置顶（收藏）区单独展示 | P0 |
| FR-LINK-07 | 最近访问与点击统计 | 记录访问时间与次数；首页展示“最近访问”；支持按热度排序 | P0 |
| FR-LINK-08 | 内外网双地址 | 每条链接可配置内网 URL、外网 URL；顶部有“内网 / 外网”模式切换（记忆在本机）；未配置某侧地址时自动回退；自动探测内网可达性放 P1 | P0 |
| FR-LINK-09 | 状态灯 | 若链接关联了巡检目标，卡片显示最近一次巡检状态（通过 / 警告 / 失败 / 未知）及时间，悬停出详情 | P0 |
| FR-LINK-10 | 浏览器书签导入 | 上传 Chrome / Edge / Firefox 导出的 HTML 书签文件，解析名称 / URL / 文件夹（映射为分类），可预览、勾选、去重后导入 | P0 |
| FR-LINK-11 | JSON 导入导出 | 全量链接与分类导出 JSON；导入支持“合并 / 覆盖”模式；导出文件带版本号 | P0 |
| FR-LINK-12 | 打开与快捷操作 | 默认新标签页打开；卡片右键 / 悬浮菜单：复制链接、编辑、删除 | P0 |
| FR-LINK-13 | 批量操作 | 多选后移动分类、打标签、删除 | P1 |
| FR-LINK-14 | 首页视图 | 分类区块 + 卡片 / 列表两种视图切换；空状态引导（导入书签 / 新建链接） | P0 |

**业务规则**

- 内网 / 外网模式存在浏览器本地（localStorage），切换后立即作用于全部链接显示与跳转。
- 链接删除需二次确认；被巡检目标关联的链接删除时解除关联（不删巡检目标）。
- 书签导入只接受 Netscape Bookmark HTML 格式与 OpsDock JSON 格式；解析失败给出可读错误。

### 5.2 小工具（FR-TOOL）

**概述**：内置离线可用的运维小工具 + 支持自定义外链工具。

| 编号 | 功能 | 说明 | 优先级 |
| --- | --- | --- | --- |
| FR-TOOL-01 | 工具箱页面 | 分类 Tab（网络计算 / 网络查询 / 编解码 / 运维速查…）+ 搜索；常用工具置顶 | P0 |
| FR-TOOL-02 | 子网计算器 | 输入 IP / CIDR 或 IP + 掩码 → 输出网络地址、广播地址、可用范围、主机数、通配符掩码、二进制；支持 VLSM 划分（输入大网段 + 若干子网需求 → 自动分配方案） | P0 |
| FR-TOOL-03 | 内置工具集 | 首内置 ≥ 15 个 P0 工具，清单见附录 B | P0 |
| FR-TOOL-04 | 自定义外链工具 | 新增 / 编辑 / 删除 / 排序 / 分类 / 搜索；字段与链接类似（名称、URL、描述、图标） | P0 |
| FR-TOOL-05 | 收藏与最近使用 | 工具收藏、最近使用记录 | P1 |
| FR-TOOL-06 | 本地优先与隐私 | 纯计算类工具（子网、JSON、Base64 等）在浏览器本地完成，输入内容不上传服务器 | P0 |

**说明**

- 内置工具分两类：“本地计算”（前端完成，离线可用）与“网络查询”（由后端发起：DNS、TCP 端口、SSL 证书、HTTP 头等，见附录 B）。
- 网络查询类工具在后端执行，记录审计日志；参数需做输入校验，避免命令注入。

### 5.3 AI 助手（FR-AI）

**概述**：配置 OpenAI 兼容的大模型服务（如 OpenCode 订阅），通过工具调用（function calling）连接系统能力；只读查询直接执行，写操作必须“AI 给方案 → 用户点确认 → 执行 → 记审计”。

| 编号 | 功能 | 说明 | 优先级 |
| --- | --- | --- | --- |
| FR-AI-01 | 模型服务管理 | 支持配置多个 OpenAI 兼容服务：名称、base_url、api_key、模型名、超时、额外请求头、是否默认；api_key 加密存储，界面只显示掩码；提供“测试连接” | P0 |
| FR-AI-02 | OpenCode 订阅预置 | 配置页提供“OpenCode 订阅（OpenAI 兼容）”预置项，引导填写 base_url / api_key / 模型名 | P0 |
| FR-AI-03 | 对话界面 | 会话新建 / 重命名 / 删除；流式输出；Markdown 与代码块渲染、代码块一键复制；“停止生成” | P0 |
| FR-AI-04 | 工具调用 | 把系统能力注册为工具（见 8.3）；只读工具直接执行；写工具返回待确认卡片；单轮工具调用最多 8 次，防止死循环 | P0 |
| FR-AI-05 | 写操作确认 | 确认卡片展示：工具名、参数摘要、影响范围、风险等级（低 / 中 / 高）；按钮“确认执行 / 取消”；确认后服务端执行并写审计；取消则把“用户已取消”作为工具结果返回给模型；待确认 10 分钟过期作废；每个待确认动作不可重复执行 | P0 |
| FR-AI-06 | 审计 | 记录：会话 ID、消息 ID、工具名、参数、结果摘要、确认人、确认时间；审计页可检索 | P0 |
| FR-AI-07 | 命令兜底生成 | 入口一：命令生成器“AI 生成”按钮；入口二：对话中描述需求。输入：厂商 / 平台、任务描述、参数（可选设备型号）；输出：配置命令 + 逐段说明 + 风险提示 + 显著“AI 生成，请人工核对”标识；可复制；可“另存为模板”（进入模板编辑器确认后保存） | P0 |
| FR-AI-08 | 上下文与安全 | 系统提示词包含模块说明与工具 schema；只注入必要数据；**绝不**把凭据、密钥、Cookie、Authorization 头放进提示词或工具返回；工具返回内容截断（默认 8KB）并视作“数据”而非指令（防提示注入） | P0 |
| FR-AI-09 | 会话持久化 | 会话与消息本地入库；数据不出本机，除所选 AI 服务外不向第三方发送 | P0 |
| FR-AI-10 | 模型能力适配 | 不支持工具调用的模型给出明确提示“该模型不支持工具调用，仅可纯对话”；工具调用协议按 OpenAI 兼容格式实现 | P0 |
| FR-AI-11 | MCP Server | 以 MCP（Streamable HTTP / stdio）暴露同一套工具，供 OpenCode / Claude 等外部 Agent 接入，使用独立 Token 认证 | P1 |
| FR-AI-12 | 巡检 AI 解读 | 对一次巡检运行结果生成摘要、关注点与建议 | P1 |
| FR-AI-13 | 生成参数与用量 | temperature、max_tokens 可选；展示 token 用量（若服务返回 usage） | P1 |
| FR-AI-14 | 无工具调用降级 | 对不支持 function calling 的端点，可选“提示词约束 JSON 输出”的降级模式 | P1 |

**业务规则**

- 任何写操作（新增 / 修改 / 删除链接与分类、触发巡检、保存模板等）都必须经确认卡片；只读操作不得产生数据变更。
- AI 永远不能读取凭据明文（`get_credentials` 类工具不存在）；查询类工具返回值里遇到敏感字段必须脱敏。
- 确认与执行必须由已登录用户发起；确认接口校验待确认动作属于该会话且状态为 pending。
- 模型服务返回错误 / 超时要有可读提示，会话不丢。

### 5.4 网络拓扑（FR-TOPO）

**概述**：参考开源项目 `bobhe2016/net-topo-cmd-generator-web` 的形态（拖拽绘制拓扑 → 生成厂商命令 → JSON 导入导出），在 OpsDock 内重新实现并增强（持久化、状态联动、与命令生成器打通）。

| 编号 | 功能 | 说明 | 优先级 |
| --- | --- | --- | --- |
| FR-TOPO-01 | 多拓扑管理 | 拓扑列表：名称、描述、节点数、更新时间；新建（空白 / 示例模板）、复制、重命名、删除、导出 | P0 |
| FR-TOPO-02 | 画布编辑 | 拖拽放置 / 移动节点；缩放、平移、适应画布；框选、多选、删除、复制粘贴；撤销 / 重做（≥ 20 步）；快捷键 | P0 |
| FR-TOPO-03 | 节点 | 类型：路由器 / 交换机 / 防火墙 / 服务器 / 终端 / 云 / 自定义；图标库选择；属性：名称、厂商、型号、管理 IP、关联平台链接（link）、位置、标签、备注 | P0 |
| FR-TOPO-04 | 连线 | 从节点锚点拖拽连线；边属性：本端接口、对端接口、带宽、描述、样式（实线 / 虚线、颜色、粗细）、聚合组；支持同一对节点的多条连线（聚合链路）与连线标签 | P0 |
| FR-TOPO-05 | 自动保存与持久化 | 编辑防抖自动保存 + 显式保存；显示保存状态；带版本号（乐观锁），并发覆盖时提示 | P0 |
| FR-TOPO-06 | 导入 / 导出 | 自有拓扑 JSON 格式导出 / 导入；导出 PNG / SVG 图片 | P0（PNG P1） |
| FR-TOPO-07 | 巡检状态叠加 | 打开“巡检状态”开关：节点按最近一次巡检结果着色（正常绿 / 警告黄 / 失败红 / 未知灰）；悬停显示详情 | P0 |
| FR-TOPO-08 | 节点快捷操作 | 节点属性面板提供：打开关联平台链接、按管理 IP 复制、发起该目标的巡检（若存在对应目标） | P0 |
| FR-TOPO-09 | 拓扑生成配置 | 选中设备节点或链路 → 选择命令模板 → 用节点 / 边属性预填参数（厂商、端口、IP 等）→ 跳到生成结果页 | P0 |
| FR-TOPO-10 | 示例拓扑 | 内置 1–2 个示例（如小型园区网），首次使用可一键创建 | P1 |
| FR-TOPO-11 | 区域与分层 | 区域框（机柜 / 楼层 / 机房）、VLAN 逻辑图层 | P2 |
| FR-TOPO-12 | 兼容参考项目 JSON | 调研参考项目 JSON 结构后提供导入兼容 | P1（待调研） |
| FR-TOPO-13 | SNMP 自动发现拓扑 | 通过 LLDP / CDP 邻居表自动发现并生成 / 合并拓扑 | P1（V1.5） |

**拓扑数据模型（JSON 文档内结构）**

```json
{
  "version": 1,
  "nodes": [
    {
      "id": "n_1",
      "type": "switch",
      "name": "Core-SW-01",
      "vendor": "huawei",
      "model": "S5735",
      "mgmt_ip": "10.0.0.1",
      "link_id": 12,
      "tags": ["核心层"],
      "notes": "",
      "x": 320,
      "y": 180
    }
  ],
  "edges": [
    {
      "id": "e_1",
      "source": "n_1",
      "target": "n_2",
      "source_port": "GE0/0/1",
      "target_port": "GE0/0/24",
      "bandwidth": "1G",
      "description": "上联",
      "agg_group": null,
      "style": { "color": "#5b8ff9", "dashed": false }
    }
  ]
}
```

### 5.5 命令生成器（FR-CMD）

**概述**：面向 Cisco、华为、H3C、锐捷等网络设备的命令模板库；选模板 → 填参数 → 生成带注释的配置 → 复制；支持自定义模板与 AI 兜底。

| 编号 | 功能 | 说明 | 优先级 |
| --- | --- | --- | --- |
| FR-CMD-01 | 模板浏览 | 按厂商（华为 / H3C / Cisco / 锐捷）、分类筛选；列表展示名称、厂商、场景、简介、关键词 | P0 |
| FR-CMD-02 | 搜索 | 中英文关键词与别名匹配（如“vlan 划分”“trunk”“链路聚合”）；无结果时展示“AI 兜底生成”入口 | P0 |
| FR-CMD-03 | 参数化表单 | 由模板参数 Schema 自动生成表单（文本 / 数字 / 下拉 / 端口列表 / 开关）；带示例提示；校验（VLAN 1–4094、IP 格式、端口名格式、必填） | P0 |
| FR-CMD-04 | 端口列表辅助 | 支持逗号与范围写法（如 `GE0/0/1-4,6`），按厂商格式校验并展开为多行 | P0 |
| FR-CMD-05 | 结果展示与复制 | “带注释讲解版”（逐段说明 + 命令行内注释）与“纯命令版”切换；代码高亮；一键复制两种版本；复制成功提示 | P0 |
| FR-CMD-06 | 生成历史 | 最近生成记录（模板、参数、时间）；一键回填参数重新生成；可清理 | P0 |
| FR-CMD-07 | 模板管理 | 内置模板 + 自定义模板 CRUD；可克隆内置模板后修改；模板启用 / 禁用；JSON / YAML 导入导出 | P0 |
| FR-CMD-08 | 首批内置模板 | 覆盖华为 VRP、H3C Comware、Cisco IOS / IOS-XE、锐捷 RGOS 常用场景（见附录 A）；V1 目标 ≥ 24 个模板 | P0 |
| FR-CMD-09 | AI 兜底生成 | 见 FR-AI-07；生成结果可“另存为模板”（填充到模板编辑器，由用户确认保存） | P0 |
| FR-CMD-10 | 风险提示 | 模板带风险等级与说明（如删除 VLAN、改动管理口）；破坏性操作在结果页顶部醒目提示；复制前需勾选“我已核对” | P0 |
| FR-CMD-11 | 不下发设备 | 全流程只生成与复制，不提供远程执行按钮 | P0 |
| FR-CMD-12 | 模板贡献 | 仓库内 `templates/commands/*.yaml` 为模板源；应用内可导出模板分享；贡献指南 P1 | P1 |

**模板结构（Schema 概要）**

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `slug` | string | 唯一标识，如 `huawei-vlan-create` |
| `name` | string | 模板名称，如“创建 VLAN（批量）” |
| `vendor` | enum | `huawei` / `h3c` / `cisco` / `ruijie` |
| `platform` | string | 适用平台，如 `VRP`、`Comware V7`、`IOS-XE`、`RGOS` |
| `category` | string | `vlan` / `interface` / `aggregation` / `routing` / `security` / `show` 等 |
| `keywords` | string[] | 中文 / 英文 / 别名搜索词 |
| `description` | string | 场景说明 |
| `params` | object[] | 参数定义：key、label、type（text / number / select / port_list / switch）、default、required、placeholder、options、pattern、min、max、help |
| `body` | string | Jinja2 模板（沙箱渲染），含厂商命令与注释占位 |
| `clean_body` | string | 可选：纯命令模板（不带注释）；缺省由 `body` 去注释生成 |
| `risk_level` | enum | `low` / `medium` / `high` |
| `risk_note` | string | 风险说明 |
| `examples` | object[] | 示例参数与预期输出，用于文档与测试 |
| `version` / `author` / `source` | string | 版本、作者、来源（builtin / custom） |

**关键规则**

- 渲染在服务端沙箱（Jinja2 SandboxedEnvironment）完成，禁止任意代码执行。
- “带注释讲解版”用于阅读学习；“纯命令版”用于粘贴到设备——因为部分设备 CLI 不识别注释行，两版必须分开，复制默认提供“纯命令版”按钮（并注明）。
- 模板不可用时（渲染错误 / 校验失败）要显示可读错误，不输出半截配置。

### 5.6 一键巡检（FR-INSP）

**概述**：对导航外链（URL）、TCP 端口、Linux 服务器（SSH）、网络设备（SNMP / SSH）做只读巡检；支持一键与定时触发，产出可导出的报告。

| 编号 | 功能 | 说明 | 优先级 |
| --- | --- | --- | --- |
| FR-INSP-00 | 目标类型 | `url`、`port`、`server_ssh`、`netdev_snmp`、`netdev_ssh` 五类；统一目标模型 | P0 |
| FR-INSP-01 | 目标管理 | CRUD：名称、类型、地址 / 端口、分组 / 标签、关联链接（用于状态灯）、凭据、启用开关、超时、阈值覆盖、检查项开关 | P0 |
| FR-INSP-02 | 凭据管理 | CRUD：SSH（用户名 + 密码 / 私钥 + 口令）、SNMP v1 / v2c（community）、SNMPv3（用户 / 认证 / 加密）；加密存储、掩码显示；被引用中不可删除；“测试连接” | P0 |
| FR-INSP-03 | 检查项与阈值 | 每类目标有默认检查项与阈值，可按目标覆盖（如磁盘 80% 警告 / 90% 失败） | P0 |
| FR-INSP-04 | 一键巡检 | 选择范围（全部启用目标 / 分组 / 勾选）→ 创建运行 → 并发执行 → 实时进度 → 结果汇总 | P0 |
| FR-INSP-05 | URL 检查 | HTTP 状态码、响应耗时、重定向次数 / 最终 URL、SSL 证书剩余天数、可选关键词断言（存在 / 不存在） | P0 |
| FR-INSP-06 | TCP 端口检查 | 连接是否成功、连接耗时 | P0 |
| FR-INSP-07 | 服务器（SSH）检查 | 登录可达、主机名、OS / 内核、运行时长、负载、CPU 使用率（采样）、内存、磁盘各挂载点使用率、关键服务 / 进程名单、时间同步状态 | P0 |
| FR-INSP-08 | 网络设备（SNMP）检查 | 可达性、sysUpTime、系统名 / 描述、接口 up / down 列表、接口错包 / 丢包增量、接口带宽利用率（短采样）、CPU / 内存 / 温度 / 风扇 / 电源（首批 Cisco / 华为 / H3C 厂商 MIB）；光功率与资产序列号 | P0（基础项）；P1（光功率 / 资产） |
| FR-INSP-09 | 网络设备（SSH）检查 | 登录可达、版本、运行时长、接口摘要、CPU / 内存（按厂商命令解析）；配置变更检测（基线 hash 对比） | P0（基础项）；P1（配置变更） |
| FR-INSP-10 | 巡检结果 | 运行列表（时间、触发方式、通过 / 警告 / 失败 / 错误数、耗时、操作人）；详情两种视图（按目标 / 按检查项）；状态徽标、指标值、阈值、错误信息；失败项筛选 | P0 |
| FR-INSP-11 | 报告导出 | 单次运行导出：HTML（自包含、可离线打开、可浏览器打印为 PDF）与 Excel（汇总 / 明细 / 异常项 3 个 sheet）；文件名带时间；报告不含任何凭据明文 | P0 |
| FR-INSP-12 | 定时巡检 | 定时任务 CRUD：名称、Cron 表达式（带常用示例）、范围、启用 / 禁用、上次 / 下次运行时间；任务持久化到数据库 | P0 |
| FR-INSP-13 | 通知 | Webhook 通知（支持企业微信 / 钉钉 / 飞书机器人 JSON 格式），可配置“全部通知 / 仅异常时通知” | P1 |
| FR-INSP-14 | 历史与趋势 | 运行历史按目标筛选；单目标指标趋势图（CPU / 磁盘 / 延迟等） | P1 |
| FR-INSP-15 | 状态回写 | 关联了链接的目标完成巡检后，更新链接的状态灯与时间 | P0 |
| FR-INSP-16 | 巡检 AI 解读 | 见 FR-AI-12 | P1 |
| FR-INSP-17 | 连接测试 | 目标 / 凭据提供“测试”按钮，返回连通性与基础回显（脱敏） | P0 |

**默认阈值（可按目标覆盖，详见附录 C）**

- URL：2xx / 3xx 通过；4xx 警告；5xx / 超时 / 连接失败 失败；耗时 > 2000ms 警告、> 5000ms 失败；证书剩余 < 30 天警告、< 7 天失败。
- 服务器：CPU / 内存 / 磁盘使用率 > 80% 警告、> 90% 失败；关键服务未运行 失败；时间偏差 > 5s 警告。
- 网络设备：不可达 失败；CPU / 内存 > 80% / 90%；温度 > 65℃ 警告、> 75℃ 失败；风扇 / 电源异常 警告 / 失败；接口利用率 > 80% / 95%；错包增量 > 100 警告。

**并发与超时**：默认并发 10（可配），单目标超时 10s（可配），单次运行总超时 10 分钟；单个目标失败不影响其他目标，状态记为 ERROR 并保留错误信息。

### 5.7 系统、账号与审计（FR-SYS）

| 编号 | 功能 | 说明 | 优先级 |
| --- | --- | --- | --- |
| FR-SYS-01 | 首次初始化 | 首次访问设置管理员口令（或通过环境变量 `OPSDOCK_ADMIN_PASSCODE` 指定）；之后可在设置中修改口令 | P0 |
| FR-SYS-02 | 登录与会话 | 口令登录（Argon2id 哈希）；HttpOnly + SameSite=Lax Cookie 会话（默认 7 天）；连续失败限流（5 次锁 5 分钟）；除 `/api/v1/health` 与登录接口外全部需认证 | P0 |
| FR-SYS-03 | 用户体系预留 | `users` 表与角色枚举（admin / operator / viewer）；V1 仅有单一 admin 身份；V1.1 提供多用户管理界面与权限矩阵 | P0（数据层）/ P1（界面） |
| FR-SYS-04 | 审计日志 | 记录：登录、所有写操作（含 AI 确认执行）、AI 工具调用、凭据变更、报告导出、设置变更；字段：时间、操作人、动作、资源类型 / ID、摘要、来源（web / ai / schedule）、结果；审计页筛选、分页、导出 CSV | P0 |
| FR-SYS-05 | 系统设置 | 站点名称、时区（默认 Asia/Shanghai）、默认主题（亮 / 暗 / 跟随系统）；系统版本号显示 | P0 |
| FR-SYS-06 | 数据备份 | 一键导出备份包（SQLite 数据库 + 上传文件）下载；恢复功能 | P0（导出）/ P1（导入恢复） |
| FR-SYS-07 | 健康检查 | `GET /api/v1/health` 返回状态与版本；Docker HEALTHCHECK 使用 | P0 |
| FR-SYS-08 | 全局搜索 | `Ctrl+K` 快速跳转：链接、工具、命令模板、页面 | P1 |
| FR-SYS-09 | 界面主题 | 亮色 / 暗色 / 跟随系统 | P0 |

---

## 6. 核心流程

### 6.1 AI 写操作确认流程

```
用户消息
  → 后端携带系统提示词 + 工具 schema 调用模型
  → 模型返回 tool_calls（写工具，如 create_link）
  → 后端【不执行】，创建 pending action，向前端推送确认卡片事件
  → 用户点击「确认执行」或「取消」
       ├─ 取消 / 10 分钟超时 → 以 "cancelled_by_user" 作为工具结果回给模型 → 模型继续回复
       └─ 确认 → 校验登录态 + action 状态为 pending + 未过期
               → 事务内执行工具 → 写审计日志 → 工具结果回给模型 → 模型继续回复
```

**状态机**：`pending → approved → executed` / `pending → rejected` / `pending → expired`；任一 pending action 只能被决策一次（幂等）。

**规则**

- 一次模型回复里包含多个写工具调用时，逐个生成确认卡片；只读工具调用直接执行。
- 确认卡片内容由后端生成（不信任模型输出）：工具名、参数 JSON、人类可读摘要（如“新增链接：Grafana → http://10.0.0.10:3000，分类：监控”）、影响范围、风险等级。
- 工具执行失败时：写入审计（结果 failed）、把错误信息返回模型，由模型向用户解释。
- 前端断线重连后，可通过会话接口拉取未决的 pending actions。

### 6.2 AI 兜底生成命令

1. 用户在命令生成器搜索无结果（或点“AI 生成”），填写：厂商 / 平台（必选）、任务描述（必填）、参数（可选）、设备型号（可选）。
2. 后端组装提示词（包含厂商命令规范提示 + 输出格式要求：配置 + 分段说明 + 风险提示），调用当前默认模型。
3. 前端展示结果，顶部固定提示条：“以下内容由 AI 生成，未经模板校验，请逐行核对后再使用”。
4. 用户可：复制纯命令 / 复制说明 / 重新生成 / 另存为模板。
5. “另存为模板”打开模板编辑器：AI 结果作为 `body` 草稿、从描述中提取参数建议，用户确认保存后才进入个人模板库（来源标记 custom）。
6. 本次生成记录写入生成历史与审计日志（动作：ai_command_generate）。

### 6.3 一键巡检

1. 用户在巡检中心 / 首页点“一键巡检” → 选择范围（全部启用目标 / 按分组 / 勾选）→ 确认。
2. 后端创建 `inspection_run`（状态 running），按目标类型分发到对应执行器（URL / 端口 / SSH / SNMP），受并发池（默认 10）与超时控制。
3. 执行器采集数据 → 应用检查项与阈值 → 每条检查产出结果（OK / WARN / FAIL / ERROR，指标值，阈值，耗时，错误信息）→ 汇总到 run。
4. 前端通过轮询（或 SSE）显示进度与实时结果；完成后展示汇总卡片与失败项清单。
5. 关联了链接的目标回写状态灯；用户可导出 HTML / Excel 报告进入历史。
6. 定时任务到点以同样流程创建 run（trigger_type = schedule，操作人记为“系统 / 计划任务”），可配置 Webhook 通知（P1）。

### 6.4 拓扑 → 生成配置

1. 在拓扑编辑器选中设备节点（或一条链路）→ 点“生成配置”。
2. 弹出模板选择（按节点厂商过滤，如节点 vendor=huawei → 展示华为模板）。
3. 进入模板生成页：预填参数（节点名称 / 管理 IP / 连线接口名等，能映射多少填多少，其余用户补填）。
4. 生成带注释配置 → 复制。若没有合适模板 → 进入 AI 兜底生成，并把节点属性（厂商、型号、接口名）作为上下文。

### 6.5 书签导入

1. 上传浏览器导出的 HTML 书签文件（或 OpsDock JSON 导出文件）。
2. 后端解析书签树 → 返回预览（文件夹 → 分类，书签 → 链接；URL 去重，已存在的标灰）。
3. 用户勾选要导入的条目，选择“新建分类 / 合并到已有分类”。
4. 确认导入 → 批量写入 → 展示导入结果（成功数、跳过数、失败项）。

---

## 7. 数据模型概览

> 采用 SQLAlchemy + Alembic 管理；V1 默认 SQLite（WAL），可通过 `DATABASE_URL` 切换 PostgreSQL。以下为逻辑模型，不是最终 DDL。

| 表 | 用途 | 关键字段 |
| --- | --- | --- |
| `users` | 用户（V1 仅一条 admin） | id, username, password_hash, display_name, role, is_active, created_at |
| `settings` | 系统设置 KV | key, value, updated_at |
| `categories` | 链接 / 工具分类 | id, scope(link/tool), name, parent_id, sort_order |
| `links` | 导航链接与外链工具 | id, kind(portal/tool), category_id, name, url, url_internal, url_external, description, tags(JSON), icon_url, icon_type, sort_order, is_pinned, click_count, last_accessed_at, created_at, updated_at |
| `credentials` | 巡检凭据 | id, name, type(ssh_password/ssh_key/snmp_v2c/snmp_v3), username, secret_enc, passphrase_enc, extra(JSON), created_at, updated_at |
| `inspection_targets` | 巡检目标 | id, name, type, host, port, link_id(nullable), tags(JSON), config(JSON: path/断言/超时/阈值覆盖等), credential_id(nullable), enabled, created_at, updated_at |
| `inspection_schedules` | 定时巡检任务 | id, name, cron, scope(JSON), enabled, last_run_at, next_run_at, created_at |
| `inspection_runs` | 一次巡检运行 | id, trigger_type(manual/schedule/ai/api), trigger_ref, scope(JSON), status, started_at, finished_at, summary(JSON), operator_id |
| `inspection_results` | 每条检查结果 | id, run_id, target_id, check_key, status(OK/WARN/FAIL/ERROR), value(JSON), message, duration_ms |
| `topologies` | 拓扑文档 | id, name, description, data(JSON: nodes/edges), version, created_at, updated_at, updated_by |
| `command_templates` | 命令模板 | id, slug, name, vendor, platform, category, keywords(JSON), description, params_schema(JSON), body, clean_body, risk_level, risk_note, is_builtin, enabled, version, created_at, updated_at |
| `command_history` | 命令生成历史 | id, template_id(nullable), vendor, params(JSON), output, source(template/ai), created_at |
| `ai_providers` | 模型服务配置 | id, name, base_url, api_key_enc, model, is_default, timeout, extra(JSON), created_at, updated_at |
| `ai_conversations` | 会话 | id, title, provider_id, model, created_at, updated_at |
| `ai_messages` | 消息 | id, conversation_id, role(system/user/assistant/tool), content, tool_calls(JSON), tool_call_id, created_at |
| `ai_pending_actions` | 待确认写操作 | id, conversation_id, message_id, tool_name, args(JSON), summary, risk, status(pending/approved/rejected/expired), created_at, decided_at, decided_by, result(JSON) |
| `audit_logs` | 审计日志 | id, ts, user_id, source(web/ai/schedule/system), action, resource_type, resource_id, summary, detail(JSON), result(success/failed) |

**敏感数据规则**

- `credentials.secret_enc`、`passphrase_enc`、`ai_providers.api_key_enc` 使用 AES-256-GCM 加密；主密钥来自环境变量 `OPSDOCK_SECRET_KEY`（或 `/data/secret.key`，首次启动自动生成并提示用户备份）。主密钥不写入数据库。
- 任何 API 响应、日志、报告、工具返回值不得包含明文凭据或 api_key；界面只显示掩码（如 `••••abcd`）。
- 备份包中凭据为密文；文档明确提示“主密钥丢失则凭据不可恢复”。

---

## 8. 接口设计概览

### 8.1 约定

- 基础路径：`/api/v1`；请求 / 响应 JSON；认证用 HttpOnly Cookie（`opsdock_session`）。
- 错误格式：`{ "error": { "code": "LINK_NOT_FOUND", "message": "可读信息", "details": {} } }`。
- 分页：`page` / `page_size`（默认 20，最大 100）+ `total`。
- 时间：ISO 8601（UTC 存储，前端按设置时区展示）。
- SSE：AI 对话流与巡检进度使用 Server-Sent Events（`text/event-stream`）。

### 8.2 主要资源端点（节选）

| 模块 | 方法与路径 | 说明 |
| --- | --- | --- |
| 认证 | `POST /auth/login`、`POST /auth/logout`、`GET /auth/me`、`POST /auth/change-passcode` | 口令登录 / 会话 |
| 链接 | `GET/POST /categories`、`PATCH/DELETE /categories/{id}` | 分类（scope=link/tool） |
| 链接 | `GET/POST /links`、`GET/PATCH/DELETE /links/{id}`、`POST /links/{id}/click` | 链接 CRUD 与点击计数 |
| 链接 | `POST /links/import`、`GET /links/export` | 书签 / JSON 导入导出 |
| 命令 | `GET /command-templates?q=&vendor=&category=`、`GET /command-templates/{id}` | 模板查询 |
| 命令 | `POST /command-templates/{id}/render` | 参数渲染 → 带注释 / 纯命令 |
| 命令 | `POST/PATCH/DELETE /command-templates`、`POST /command-templates/import`、`GET /command-templates/export` | 自定义模板管理 |
| 命令 | `GET /command-history` | 生成历史 |
| 拓扑 | `GET/POST /topologies`、`GET/PATCH/DELETE /topologies/{id}` | 拓扑 CRUD（PATCH 带 version 乐观锁） |
| 拓扑 | `POST /topologies/{id}/export`、`POST /topologies/import` | JSON / PNG 导出、导入 |
| 巡检 | `GET/POST /inspection/targets`、`GET/PATCH/DELETE /inspection/targets/{id}`、`POST /inspection/targets/{id}/test` | 目标管理 |
| 巡检 | `GET/POST /credentials`、`PATCH/DELETE /credentials/{id}`、`POST /credentials/{id}/test` | 凭据管理（响应脱敏） |
| 巡检 | `POST /inspection/runs`、`GET /inspection/runs`、`GET /inspection/runs/{id}`、`GET /inspection/runs/{id}/events` | 发起 / 查询 / 进度 |
| 巡检 | `GET /inspection/runs/{id}/report?format=html\|xlsx` | 报告导出 |
| 巡检 | `GET/POST /inspection/schedules`、`PATCH/DELETE /inspection/schedules/{id}` | 定时任务 |
| AI | `GET/POST /ai/providers`、`PATCH/DELETE /ai/providers/{id}`、`POST /ai/providers/{id}/test` | 模型服务（api_key 掩码） |
| AI | `GET/POST /ai/conversations`、`DELETE /ai/conversations/{id}`、`GET /ai/conversations/{id}/messages` | 会话 |
| AI | `POST /ai/conversations/{id}/chat`（SSE） | 对话流（含 tool 事件、确认卡片事件） |
| AI | `POST /ai/actions/{id}/approve`、`POST /ai/actions/{id}/reject` | 确认 / 拒绝写操作 |
| AI | `POST /ai/command-generate` | 命令兜底生成 |
| 审计 | `GET /audit-logs?action=&from=&to=&page=` | 审计查询 |
| 设置 | `GET/PATCH /settings`、`GET /system/backup`、`GET /health` | 设置、备份、健康检查 |

### 8.3 AI 工具注册表（V1）

| 工具名 | 类型 | 确认 | 说明 |
| --- | --- | --- | --- |
| `search_links` | 只读 | 否 | 按关键词 / 分类 / 标签查询链接，返回精简字段 |
| `get_link` | 只读 | 否 | 查看单个链接详情 |
| `list_tool_links` | 只读 | 否 | 列出外链工具 |
| `list_topologies` | 只读 | 否 | 拓扑列表（id、名称、节点数、更新时间） |
| `get_topology` | 只读 | 否 | 拓扑详情（节点 / 边） |
| `search_command_templates` | 只读 | 否 | 搜索命令模板（厂商 / 关键词），返回元数据 |
| `render_command_template` | 只读 | 否 | 按模板 id + 参数渲染配置（纯函数，不落库） |
| `list_inspection_targets` | 只读 | 否 | 巡检目标列表（不含凭据） |
| `list_inspection_runs` | 只读 | 否 | 巡检运行历史（按时间 / 状态筛选） |
| `get_inspection_report` | 只读 | 否 | 某次运行的汇总与失败项（脱敏） |
| `create_link` | 写 | **是** | 新增链接 |
| `update_link` | 写 | **是** | 修改链接（返回修改前后摘要） |
| `delete_link` | 写 | **是** | 删除链接 |
| `create_category` / `update_category` / `delete_category` | 写 | **是** | 分类管理 |
| `trigger_inspection` | 写 | **是** | 按范围触发一次巡检，返回 run_id |
| `save_command_template` | 写 | **是** | 把 AI 生成的配置保存为自定义模板 |

**规则**

- 工具入参用 JSON Schema 严格校验；新增写工具必须声明 `requires_confirmation=true` 并走同一确认流程。
- V1 不提供任何“读取凭据”“连接设备执行命令 / 修改配置”“修改 AI 服务配置”的工具。
- 工具实现与 REST API 共用 service 层（不重复业务逻辑）。
- P1：通过 MCP Server（`/mcp`，Token 认证）暴露同一套工具；MCP 写工具同样返回确认需求（由 MCP 客户端侧确认）。

---

## 9. 技术架构与部署

### 9.1 总体架构

```
┌──────────────────────────────── 浏览器 ────────────────────────────────┐
│  Vue 3 SPA（导航台 / 工具箱 / 拓扑画布 / 命令生成器 / 巡检 / AI 对话）    │
└───────────────────────────────┬────────────────────────────────────────┘
                                │ HTTPS / JSON / SSE（Cookie 会话）
┌───────────────────────────────▼────────────────────────────────────────┐
│                         FastAPI 应用（单容器）                          │
│  API 层：auth / links / commands / topology / inspection / ai / audit  │
│  Service 层：业务逻辑 + AI 工具注册表（REST 与 AI 工具共用）            │
│  Inspectors：url / tcp / ssh(paramiko, netmiko) / snmp(pysnmp)         │
│  Scheduler：APScheduler（Cron 定时巡检，任务持久化在 DB）               │
│  AI Client：httpx → OpenAI 兼容接口（OpenCode 订阅等）                  │
│  模板引擎：Jinja2 Sandbox（命令模板 / 报告模板）                        │
└──────────────┬──────────────────────────────────────┬──────────────────┘
               │                                      │
        ┌──────▼──────┐                        ┌──────▼─────────────────┐
        │ SQLite(WAL) │                        │ /data 目录              │
        │ 可切 PG     │                        │ uploads / reports / key │
        └─────────────┘                        └────────────────────────┘
               │ 只读探测（HTTP/TCP/SSH/SNMP）
        ┌──────▼────────────────────────────────────────────┐
        │ 运维平台链接 / 服务器 / Cisco·华为·H3C 等网络设备   │
        └───────────────────────────────────────────────────┘
```

### 9.2 技术选型

| 层 | 选型 | 说明 |
| --- | --- | --- |
| 前端 | Vue 3 + TypeScript + Vite + Pinia + Vue Router | 约定的技术栈 |
| UI 组件 | Naive UI（MIT）或 Element Plus（MIT） | 二选一，开发前定；中文生态好 |
| 拓扑画布 | Vue Flow（MIT）或 AntV X6（MIT） | 优先评估 Vue Flow（Vue 原生）；需支持自定义节点、边标签、撤销重做 |
| 代码高亮 | Shiki（MIT） | 命令结果与对话代码块 |
| 后端 | Python 3.12 + FastAPI + Uvicorn + SQLAlchemy 2 + Alembic + Pydantic v2 | 约定的技术栈 |
| 调度 | APScheduler | 进程内调度，单实例部署；任务存 DB |
| HTTP 客户端 | httpx | 模型调用、URL 巡检 |
| SSH | paramiko（LGPL）+ netmiko（MIT） | 作为依赖库使用，不修改源码；依赖许可证登记到 THIRD_PARTY_NOTICES |
| SNMP | pysnmp（BSD） | 只读采集 |
| 模板 | Jinja2 Sandbox | 命令模板渲染、HTML 报告模板 |
| 报告 | openpyxl（MIT） | Excel 导出；HTML 模板自研 |
| 加密 | cryptography（Apache-2.0 / BSD） | AES-256-GCM；口令 Argon2id（argon2-cffi） |
| 数据库 | SQLite（默认，WAL）+ PostgreSQL 可选 | 小团队够用；`DATABASE_URL` 切换 |
| 部署 | Docker 多阶段构建，单镜像；docker-compose | 前端构建产物由 FastAPI 静态托管 |
| 测试 | pytest + Vitest；ruff + ESLint | CI 运行 |

> 以上依赖许可证以实际版本 SBOM 核对为准（见第 12 节）。

### 9.3 仓库目录结构（建议）

```
opsdock/
├── backend/
│   ├── app/
│   │   ├── api/            # 路由（auth/links/commands/topology/inspection/ai/audit）
│   │   ├── core/           # 配置、安全、加密、日志
│   │   ├── models/         # SQLAlchemy 模型
│   │   ├── schemas/        # Pydantic
│   │   ├── services/       # 业务逻辑（REST 与 AI 工具共用）
│   │   ├── inspectors/     # url / tcp / ssh / snmp 执行器（按厂商适配）
│   │   ├── ai/             # provider 客户端、工具注册表、确认流
│   │   └── scheduler/      # APScheduler 任务
│   ├── alembic/
│   └── tests/
├── frontend/
│   └── src/ (views / components / stores / api / graph / tools)
├── templates/
│   └── commands/           # 内置命令模板 YAML（huawei-*.yaml 等）
├── docs/                   # PRD、架构、使用文档、截图
├── deploy/                 # docker-compose.yml、Dockerfile、.env.example
├── LICENSE                 # MIT
├── THIRD_PARTY_NOTICES.md
├── CONTRIBUTING.md
├── SECURITY.md
└── README.md
```

### 9.4 部署

- 单镜像：多阶段构建（Node 构建前端 → Python 运行时）；暴露 `8080`，同时提供 UI 与 `/api`。
- 数据卷：`/data`（`opsdock.db`、`uploads/`、`reports/`、`secret.key`）。
- 提供 `deploy/docker-compose.yml`：

```yaml
services:
  opsdock:
    image: opsdock/opsdock:latest   # 或本地构建 build: .
    ports:
      - "8080:8080"
    volumes:
      - ./data:/data
    environment:
      - OPSDOCK_SECRET_KEY=请替换为随机长字符串   # 凭据加密主密钥，务必妥善备份
      - OPSDOCK_TZ=Asia/Shanghai
      # - OPSDOCK_ADMIN_PASSCODE=可选；不设则首次访问页面设置
    restart: unless-stopped
```

| 环境变量 | 默认 | 说明 |
| --- | --- | --- |
| `OPSDOCK_DATA_DIR` | `/data` | 数据目录 |
| `OPSDOCK_SECRET_KEY` | 自动生成到 `/data/secret.key` | 凭据加密主密钥（环境变量优先） |
| `OPSDOCK_ADMIN_PASSCODE` | 空 | 首次启动管理员口令（可选） |
| `OPSDOCK_TZ` | `Asia/Shanghai` | 时区（影响展示与定时任务） |
| `OPSDOCK_PORT` | `8080` | 监听端口 |
| `OPSDOCK_LOG_LEVEL` | `INFO` | 日志级别 |
| `DATABASE_URL` | 空（SQLite） | 可选 PostgreSQL DSN |

- 升级：拉新镜像重启；启动时自动执行 Alembic 迁移。
- 架构：发布 `linux/amd64`，可选 `linux/arm64`（NAS / Mac mini 场景）。
- 资源建议：最低 1 核 1 GB 内存；巡检并发 10 时建议 1 核 2 GB。
- **单实例前提**：APScheduler 在进程内，同一数据库只运行一个 OpsDock 实例（文档写明；多副本留待后续）。

### 9.5 数据与备份

- 卷 `/data` 整体备份即完整备份（数据库 + 上传文件 + 报告）。
- 应用内“导出备份”生成 zip 下载（P0）；导入恢复 P1。
- `OPSDOCK_SECRET_KEY` / `secret.key` 丢失会导致已存凭据和 api_key 无法解密——README 与设置页明确提示单独保存。
- 数据库启用 WAL 与定期 `VACUUM`（可选）；建议保留最近 200 次巡检运行，可配置清理策略（P1）。

---

## 10. 非功能需求

### 10.1 安全与隐私

| 项 | 要求 |
| --- | --- |
| 认证 | 口令 Argon2id 哈希；会话 Cookie：HttpOnly + SameSite=Lax + Secure（HTTPS 时）；登录失败限流；口令修改后使旧会话失效 |
| 凭据保护 | AES-256-GCM 加密存储；接口只回掩码；日志 / 审计 / 报告 / AI 上下文一律脱敏；建议巡检使用只读账号（文档与界面提示） |
| 审计 | 所有写操作、AI 确认执行、凭据变更、导出、登录均留痕；审计不可在应用内修改 / 删除 |
| 输入校验 | 所有 API 用 Pydantic 校验；命令模板沙箱渲染；网络查询类工具禁止 shell 拼接（用参数化调用 / 库 API） |
| 注入防护 | AI：工具返回内容视作数据（明确分隔 + 提示词声明），写操作必确认；SQL：ORM 参数化；XSS：富文本仅允许白名单 |
| 网络暴露 | 默认监听容器内 8080，由用户决定映射与反代；不内置 TLS 终止，README 给出反代（Nginx / Caddy）示例 |
| 隐私 | 无遥测、无外部统计；除用户配置的 AI 服务与用户触发的探测外无出站请求 |
| 依赖安全 | CI 运行依赖漏洞与许可证扫描；发布 SBOM |

### 10.2 性能与容量

| 项 | 目标 |
| --- | --- |
| 数据规模 | ≥ 500 条链接；≥ 200 条命令模板；≥ 100 个巡检目标 |
| 拓扑画布 | 单拓扑 200 节点 / 300 条边下缩放拖拽流畅（60fps 目标；最低可用 30fps） |
| 接口响应 | 一般 CRUD 接口 P95 < 300ms（本地 SQLite，不含网络探测） |
| 巡检 | 默认并发 10；50 个混合目标常规网络下 ≤ 90 秒；支持“全量巡检”异步执行不阻塞页面 |
| AI | 流式输出首字延迟取决于所选模型服务；工具调用单轮上限 8 次；超时默认 60s 可配 |
| 前端首屏 | 内网环境首屏可交互 < 2 秒 |

### 10.3 可靠性

- 单个巡检目标失败 / 超时不影响整次运行；结果计入 ERROR 并保留原因。
- 巡检任务进程重启后：进行中的 run 标记为 aborted；定时任务按 `misfire_grace_time` 策略补跑（文档说明）。
- 自动保存拓扑防抖 1.5s；保存失败提示并保留本地草稿。
- 数据库每日自动备份副本到 `/data/backups/`（保留 7 份，P1）。
- 应用启动自检：数据目录可写、数据库可连、加密密钥有效。

### 10.4 兼容性

- 浏览器：Chrome / Edge / Firefox / Safari 最近两个大版本；不支持 IE。
- 分辨率：PC 优先，最小 1366×768 可用；≥ 1440 宽体验最佳；移动端（≤ 768px）保证导航台、工具箱、巡检结果、AI 对话可浏览（拓扑编辑不要求移动端可用）。
- 设备厂商：命令模板覆盖华为 VRP、H3C Comware、Cisco IOS/IOS-XE、锐捷 RGOS；巡检 SNMP 首批适配 Cisco / 华为 / H3C（其余按通用 MIB-2 项尽力而为）。

### 10.5 可维护性与可观测性

- 结构化日志（JSON / 文本可切），按级别输出；请求 ID 贯穿；巡检执行日志按 run 归档。
- 后端分层清晰（api / services / inspectors / ai）；执行器按“厂商适配器”隔离，便于社区补厂商。
- 测试：核心 service 单测；模板渲染（每个内置模板的 examples 作为测试用例）；巡检解析器样例测试；关键流程集成测试；前端组件与工具函数单测。
- CI：lint、type check、测试、镜像构建；发布自动化（tag → 镜像 / release note）。

### 10.6 可访问性与体验

- 中文文案一致、按钮有明确动词；危险操作（删除、覆盖导入、恢复）二次确认。
- 键盘可达基础（表单、对话框、Esc 关闭）；色彩对比基本达标；状态不仅靠颜色（图标 + 文字）。
- 空状态、加载态、错误态都有明确提示与下一步引导。

---

## 11. 版本规划与里程碑

### 11.1 版本路线

| 版本 | 范围 |
| --- | --- |
| **V1.0** | 全部 P0：链接导航、工具箱（P0 内置工具 + 自定义外链）、命令生成器（首批模板 + AI 兜底）、拓扑（拖拽编辑 + 状态叠加 + 拓扑生成配置）、一键巡检（URL / 端口 / SSH 服务器 / SNMP + SSH 网络设备、定时、HTML/Excel 报告）、AI 助手（Provider、对话、工具调用、确认 + 审计）、口令登录、设置、审计 |
| **V1.1** | P1 第一批：Webhook 通知（企微 / 钉钉 / 飞书格式）、PDF 导出（或确认浏览器打印够用）、全局搜索 Ctrl+K、AI 巡检解读、拓扑 PNG 导出、工具收藏、拼音搜索、批量操作、MCP Server、多用户与角色界面、Zabbix / Prometheus 只读巡检源（可选） |
| **V1.5** | SNMP（LLDP / CDP）拓扑自动发现与合并、网络设备配置基线 / 变更检测、光功率与资产类 SNMP 指标、巡检趋势图、兼容参考项目 JSON（视调研）、模板社区贡献机制完善 |
| **V2** | 角色权限细化与审批流、受控配置下发（实验性，默认关闭）、文档知识库 RAG、移动端优化、多实例 / 高可用（PostgreSQL + 外置调度） |

> 版本内容会随 V1 使用反馈调整；P1 / P2 不代表承诺日期。

### 11.2 V1.0 里程碑

| 里程碑 | 内容 | 退出标准 |
| --- | --- | --- |
| M1 基座与导航 | 项目骨架、Docker、登录 / 初始化、设置、审计框架；分类 / 链接 CRUD、图标、搜索、标签、置顶、最近访问、内外网切换、状态灯位；书签导入、JSON 导入导出；工具箱框架 + P0 内置工具 + 自定义外链工具 | 能登录，能完成“导入书签 → 分类浏览 → 搜索跳转”；P0 工具可用 |
| M2 命令生成器 | 模板 Schema 与沙箱渲染引擎；内置 P0 模板；搜索 / 筛选；参数表单与校验；端口列表辅助；带注释版 / 纯命令版与复制；历史；模板管理；AI 兜底入口（未配置 AI 时引导去配置） | 4 厂商 P0 场景模板通过 examples 测试；可搜到、填得出、复制走 |
| M3 拓扑 | 拓扑列表；画布编辑（节点、边、属性、撤销重做、缩放平移）；自动保存与版本；JSON 导入导出；巡检状态叠加；节点快捷操作；拓扑 → 生成配置联动；示例拓扑 | 画出 20 节点拓扑并保存、导出、再导入；联动生成配置可用 |
| M4 巡检 | 凭据 / 目标 / 定时任务管理；url / tcp / server_ssh / netdev_snmp / netdev_ssh 执行器；一键运行与进度；结果详情；HTML / Excel 报告；状态回写；连接测试 | 三类以上真实目标跑通；报告可导出；定时任务按时触发 |
| M5 AI 助手 | Provider 配置与测试；会话与流式对话；工具注册表（只读 + 写）；确认卡与待确认动作；审计；命令兜底生成；AI 上下文与脱敏 | 对话能调只读工具；写工具取消 / 确认 / 过期三条路径全部正确并有审计 |
| M6 收尾发布 | 备份导出、健康检查；空 / 错状态打磨；V1 验收清单走查；README / docs / LICENSE / THIRD_PARTY_NOTICES / CONTRIBUTING / SECURITY；示例数据；CI 通过；打 `v1.0.0` | 第 11.3 节验收清单全部通过 |

**依赖说明**：M5 依赖 M1–M4 的 service 层（工具调用直接复用）；M3 的“生成配置”依赖 M2 模板引擎；M4 的状态回写依赖 M1 链接状态灯位。建议顺序 M1 → M2 → M3 → M4 → M5 → M6，其中 M2 与 M4 可由不同人并行推进。

### 11.3 V1.0 验收清单

- [ ] `docker compose up` 后打开页面完成首次口令设置并登录；错误口令连续 5 次触发限流
- [ ] 新建两级分类、添加 10 条链接：图标、描述、标签、置顶、排序、最近访问正常；搜索能命中；内外网切换后跳转 URL 正确
- [ ] 导入 Chrome / Edge 书签 HTML：预览、去重、批量入库；导出 JSON 后再导入可还原
- [ ] 子网计算器对 `192.168.10.0/26` 计算正确；VLSM 划分正确；≥ 15 个 P0 内置工具可用；本地计算类断开网络仍可用
- [ ] 可新增自定义外链工具并在工具箱展示、点击跳转
- [ ] 命令生成器搜索“vlan”能出模板；华为 VLAN 模板填 `10 / office / GE0/0/1-4` 输出与示例一致且带注释；“纯命令版”无注释；可一键复制
- [ ] 非法参数（VLAN 5000、IP 格式错误）被表单校验拦截；端口范围写法能正确展开
- [ ] 模板管理可新建 / 编辑自定义模板并导入导出；生成历史可回填参数再次生成
- [ ] 拓扑：新建、5 节点 4 条边、改属性、撤销 / 重做、刷新后仍在；JSON 导出再导入一致
- [ ] 拓扑状态叠加：关联巡检目标后节点按最新结果着色
- [ ] 拓扑选中华为设备节点“生成配置”能带入厂商与端口预填
- [ ] 新建 URL 目标并一键巡检：状态码、耗时、证书天数正确；HTML 与 Excel 报告可打开且不含凭据
- [ ] 新建 SSH 凭据与服务器目标（测试连接成功）→ 巡检得到 CPU / 内存 / 磁盘等结果；API 响应中凭据为掩码
- [ ] 新建 SNMP 目标 → 接口状态、CPU 等结果正确；异常项呈 WARN / FAIL
- [ ] 定时任务按 Cron 触发；巡检历史可查、可筛选
- [ ] 配置 AI Provider（测试连接通过）→ 对话流式输出；“上周巡检有哪些失败项”能调只读工具并正确回答
- [ ] 对 AI 说“新建一个链接…”出现确认卡片：点取消不生效；点确认后生效并写入 `/audit`；待确认动作不可重放、10 分钟过期
- [ ] 命令生成器无结果时用 AI 兜底：结果带水印提示，可另存为模板
- [ ] 审计页可按动作 / 时间筛选并分页；重启容器后所有数据仍在
- [ ] 仓库含 LICENSE、THIRD_PARTY_NOTICES、README 快速开始；CI（lint / test / build）通过

---

## 12. 开源与许可证

### 12.1 项目基本信息

- 名称：**OpsDock**（运维码头）；仓库名：`opsdock`；许可证：**MIT**。
- `LICENSE` 文件使用 MIT 标准文本，版权人写项目作者署名（GitHub 用户名 / 姓名）。
- 定位为社区可参与的开源项目：模板（YAML）是最容易贡献的部分。

### 12.2 第三方依赖与合规

- 运行时依赖只选宽松许可（MIT / BSD / Apache-2.0）；LGPL（如 paramiko）仅作为未修改的独立依赖库安装使用，不做源码拷贝或改造。
- 不把 GPL / AGPL 项目（如 Grafana、Zabbix、Ansible 等）的代码并入仓库；需要时仅作为独立服务部署，通过链接跳转或 API 对接，并在文档注明。
- 每个版本在 CI 中执行依赖许可证扫描（如 pip-licenses、license-checker），维护 `THIRD_PARTY_NOTICES.md` 与 SBOM。
- PR 模板中增加“新增依赖许可证”检查项。

### 12.3 关于参考项目与“拿来主义”红线

- 参考项目 `bobhe2016/net-topo-cmd-generator-web`：GitHub 仓库未包含 LICENSE 文件（API 返回 license: null），尽管 README 中写有 MIT 字样。V1 **不复制其任何代码 / 资源文件**，仅借鉴“拖拽拓扑 → 生成厂商命令 → JSON 导入导出”的产品形态，由 OpsDock 重新实现。
- 如后续确需复用某个第三方项目的代码：先确认仓库存在明确的 LICENSE 文件，再按第 12.4 节 / 附录 E 判断能否并入 MIT 项目；无 LICENSE 的则联系作者补许可，否则只参考思路。
- 学习思路、功能设计、命令习惯不构成侵权；复制代码、文档、图片、模板内容则需遵守对方许可。

### 12.4 常见许可证速查

| 许可证 | 能否并入 MIT 项目 | 主要义务 |
| --- | --- | --- |
| MIT / BSD-2 / BSD-3 | 可以 | 保留版权声明与许可证文本 |
| Apache-2.0 | 可以 | 保留 LICENSE 与 NOTICE，注明修改处 |
| LGPL-2.1 / 3.0 | 可作为未修改的依赖库使用 | 修改库代码需回馈同许可；保证可替换该库 |
| MPL-2.0 | 可结合使用 | 修改过的 MPL 文件需以 MPL 开源 |
| GPL-2.0 / 3.0 | 不可直接并入 | 衍生作品需整体以 GPL 发布 |
| AGPL-3.0 | 不可并入 | 即使仅提供网络服务也触发源码提供义务 |
| 无 LICENSE 文件 | 不可 | 默认“保留所有权利” |
| BSL / SSPL / Elastic License | 逐个看条款 | 通常不是 OSI 开源，不可直接并入 |

> 本表为工程参考，不构成法律意见；正式发布或商用前请法务确认。

### 12.5 仓库必备文件与社区

- `README.md`（项目定位、截图、功能特性、Quick Start、配置说明、路线图）、`LICENSE`、`THIRD_PARTY_NOTICES.md`、`CONTRIBUTING.md`、`SECURITY.md`、`CHANGELOG.md`、`.env.example`、Issue / PR 模板、`docs/`（PRD、架构、模板编写指南、部署与反代示例）。
- 示例数据只用文档地址（`example.com`、RFC 5737 地址段如 `192.0.2.0/24`），不含任何真实内网地址、账号、密钥。
- 版本号遵循 SemVer；首个版本 `v1.0.0`；Release 附镜像（GHCR / Docker Hub）、更新日志与截图。
- 中文为主；英文 README 摘要、更多语言可后续由社区补充。

---

## 13. 风险与应对

| 风险 | 影响 | 应对 |
| --- | --- | --- |
| 网络设备厂商 / 型号 / 系统版本差异大，SSH / SNMP 解析易错 | 巡检误报或解析失败 | 按厂商适配器隔离解析逻辑；保留原始回显供查看；解析失败记为 ERROR 不影响其他项；首批聚焦 Cisco / 华为 / H3C，社区补充 |
| OpenAI 兼容接口能力不齐（部分服务不支持 tools / 流式） | AI 功能不可用或体验差 | Provider“测试连接”时探测能力；不支持 tools 时提示仅可对话；文档列已验证服务；协议层预留降级模式 |
| OpenCode 订阅实际接口细节与预期不同 | 联调返工 | 开发 M5 前用真实订阅验证 base_url / 模型名 / tools / 流式；协议层只依赖 OpenAI 兼容标准 |
| 凭据泄露 | 严重安全事故 | AES-256-GCM 加密；主密钥与数据库分离；API / 日志 / 报告 / AI 全链路脱敏；建议只读账号；导出备份不含明文 |
| AI 提示注入（工具返回或链接内容中含恶意指令） | 越权操作 | 工具结果按“数据”处理并截断；写操作必须人工确认；不提供凭据类工具；审计留痕 |
| 参考项目无明确 LICENSE | 合规风险 | 不复制其代码；自研实现；需要时先解决许可问题 |
| SQLite 并发写入（多人 + 巡检并发） | 锁等待、偶发失败 | WAL 模式 + 短事务 + 写队列；重试；提供 `DATABASE_URL` 切 PostgreSQL；文档说明 |
| 单进程定时任务重启漏跑 | 巡检缺失 | 任务与下次运行时间持久化；`misfire_grace_time` 补跑；运行记录可见 |
| 巡检依赖外网（URL 目标）或内网网络抖动 | 结果波动、误报 | 超时与重试可配；连续失败才判失败（P1）；报告中注明执行环境与时间 |
| 范围膨胀（想加的功能太多） | V1 延期 | 严格执行 P0 / P1 / P2 划分；P1 进入 V1.1 之后；新需求先记录再评估 |

---

## 14. 待确认事项

| 编号 | 事项 | 影响 | 当前默认 |
| --- | --- | --- | --- |
| Q1 | OpenCode 订阅实际的 base_url、模型名、是否支持 tools / 流式 | AI 联调 | 按 OpenAI 兼容标准实现，全部可配置；M5 前用真实 key 验证 |
| Q2 | 首批要重点覆盖的网络设备型号（华为 S / CE、Cisco Catalyst、H3C、锐捷等） | SNMP OID 与 SSH 解析清单 | 先做通用 MIB-2 + 华为 / Cisco / H3C 常用项 |
| Q3 | 光功率、资产序列号等厂商专属 SNMP 指标是否进 V1 | 工作量 | 放 P1 |
| Q4 | 是否需要直接导出 PDF 文件 | 报告导出 | HTML 支持浏览器打印为 PDF；PDF 文件导出放 P1 |
| Q5 | 是否需要兼容参考项目的拓扑 JSON 格式 | 导入功能 | P1 调研其格式后再定 |
| Q6 | 通知渠道（企业微信 / 钉钉 / 飞书 / 通用 Webhook）优先级 | V1.1 范围 | 通用 Webhook + 三种预置消息格式 |
| Q7 | 多用户与角色何时上线 | 权限 | V1 单口令；V1.1 多用户 |
| Q8 | 是否随仓库附带示例数据 / 示例巡检目标 | 首次体验 | 附示例拓扑与示例模板；不预置真实目标 |

---

## 附录 A：首批命令模板清单（V1 建议）

> 每个场景默认按 4 厂商（华为 VRP、H3C Comware、Cisco IOS/IOS-XE、锐捷 RGOS）分别成模板；如某厂商语法有差异，以实际模板为准。首批 P0 场景 ≈ 10 类 × 4 厂商 ≈ 40 个模板（含同类合并，目标 ≥ 24 个）。

| 分类 | 模板场景 | 关键参数 | 目标厂商 | 优先级 |
| --- | --- | --- | --- | --- |
| VLAN | 批量创建 VLAN | VLAN ID 列表 / 范围、名称 / 描述 | 4 厂商 | P0 |
| VLAN | 删除 VLAN | VLAN ID | 4 厂商 | P0 |
| 接口 | Access 端口划分 | 端口列表、VLAN ID | 4 厂商 | P0 |
| 接口 | Trunk 端口配置 | 端口列表、允许 VLAN 列表、PVID / native VLAN | 4 厂商 | P0 |
| 接口 | Hybrid 端口配置 | 端口列表、VLAN、tag / untag | 华为、H3C | P1 |
| 接口 | 接口描述与启停 | 端口列表、描述、up / down | 4 厂商 | P0 |
| 接口 | VLANIF / SVI 网关 | VLAN ID、IP、掩码、描述 | 4 厂商 | P0 |
| 聚合 | LACP 链路聚合 | 聚合组号、成员端口列表、模式（静态 / LACP） | 4 厂商 | P0 |
| 路由 | 静态路由 / 默认路由 | 目的网段、掩码、下一跳 | 4 厂商 | P0 |
| 路由 | OSPF 基础 | 进程号、Router-ID、Area、网段 | 4 厂商 | P1 |
| 运维 | 查看与保存类（版本、接口摘要、VLAN、路由表、保存配置） | 端口 / 无 | 4 厂商 | P0 |
| 安全 | 端口安全 | 端口、最大 MAC、违规动作 | 4 厂商 | P1 |
| 安全 | 端口隔离 | 端口列表、隔离组 | 华为、H3C | P1 |
| 诊断 | 端口镜像 | 源端口、目的端口、方向 | 4 厂商 | P1 |
| 基础 | NTP 配置 | NTP 服务器地址 | 4 厂商 | P1 |
| 基础 | SNMP 配置 | 版本、community 或 v3 参数 | 4 厂商 | P1 |
| 基础 | DHCP 地址池 | 地址池名、网段、网关、DNS、租期 | 4 厂商 | P1 |

> 说明：“4 厂商”= 华为、H3C、Cisco、锐捷。V1 先把 P0 做全；P1 随版本补齐。每条模板都需附带 `examples`（作为自动化测试用例）。

## 附录 B：内置小工具清单

| 分类 | 工具 | 说明 | 运行位置 | 优先级 |
| --- | --- | --- | --- | --- |
| 网络计算 | 子网 / CIDR 计算器 | IP + 掩码 → 网络地址、广播、可用范围、主机数、通配符、二进制 | 前端（本地） | P0 |
| 网络计算 | VLSM 子网划分 | 大网段 + 子网需求列表 → 自动分配方案 | 前端（本地） | P0 |
| 网络计算 | 进制转换 | 二 / 十 / 十六互转；掩码长度与点分互转 | 前端（本地） | P0 |
| 网络计算 | IPv6 子网计算 | 前缀拆分、压缩 / 展开 | 前端（本地） | P1 |
| 网络计算 | IP 段汇总 | 多网段合并、反掩码计算 | 前端（本地） | P1 |
| 网络查询 | DNS 查询 | A / AAAA / CNAME / MX / TXT / NS | 后端 | P0 |
| 网络查询 | TCP 端口检测 | host:port 连通性与耗时 | 后端 | P0 |
| 网络查询 | SSL 证书查看 | 主体、颁发者、有效期、SAN | 后端 | P0 |
| 网络查询 | HTTP 头检查 | 状态码、响应头、重定向链 | 后端 | P0 |
| 网络查询 | Ping / Traceroute | 后端执行（需容器相应权限） | 后端 | P1 |
| 网络查询 | MAC 厂商查询 | 离线 OUI 库 | 前端（本地） | P1 |
| 网络查询 | Whois | 后端（可能受外网限制） | 后端 | P1 |
| 编解码 | JSON 格式化 / 校验 / 压缩 | — | 前端（本地） | P0 |
| 编解码 | 文本 Diff | 两段文本差异对比 | 前端（本地） | P0 |
| 编解码 | Base64 / URL 编解码 | — | 前端（本地） | P0 |
| 编解码 | 时间戳转换 | Unix ↔ UTC / 本地时间 | 前端（本地） | P0 |
| 编解码 | 正则测试 | 匹配与替换预览 | 前端（本地） | P0 |
| 编解码 | Hash 计算 | MD5 / SHA-1 / SHA-256 | 前端（本地） | P0 |
| 编解码 | JWT 解析 | Header / Payload / 过期时间（不验签） | 前端（本地） | P0 |
| 编解码 | UUID / 随机密码 | 可配长度与字符集 | 前端（本地） | P0 |
| 运维速查 | Cron 表达式解析 / 生成 | 常用示例 + 下次执行时间 | 前端（本地） | P0 |
| 运维速查 | 常用端口速查 | 可搜索 | 前端（本地） | P0 |
| 运维速查 | 网线线序 | T568A / T568B | 前端（本地） | P1 |
| 运维速查 | 光模块 / 速率对照 | 1G / 10G / 25G / 40G / 100G | 前端（本地） | P1 |
| 运维速查 | 单位换算 | 带宽、存储 | 前端（本地） | P1 |

## 附录 C：巡检项与默认阈值

> 所有阈值均可按目标覆盖。未列出的信息类指标只展示、不参与判定。

| 目标类型 | 检查项 | 规则 | 警告 | 失败 | 优先级 |
| --- | --- | --- | --- | --- | --- |
| `url` | HTTP 状态码 | 2xx / 3xx 通过；4xx 警告 | 4xx | 5xx、超时、连接失败 | P0 |
| `url` | 响应耗时 | — | > 2000 ms | > 5000 ms | P0 |
| `url` | SSL 证书剩余天数 | 仅 https | < 30 天 | < 7 天 | P0 |
| `url` | 关键词断言 | 包含 / 不包含（可选配置） | — | 不满足 | P0 |
| `url` | 重定向 | 记录次数与最终 URL | 信息 | — | P0 |
| `port` | TCP 连通 | 连接成功 / 耗时 | > 1000 ms | 连接失败 | P0 |
| `server_ssh` | 登录可达 | 认证与命令执行成功 | — | 失败 | P0 |
| `server_ssh` | CPU 使用率 | 采样 | > 80% | > 90% | P0 |
| `server_ssh` | 内存使用率 | — | > 80% | > 90% | P0 |
| `server_ssh` | 磁盘使用率 | 每个挂载点 | > 80% | > 90% | P0 |
| `server_ssh` | 负载 | 1 / 5 / 15 分钟（信息项，可选阈值） | — | — | P1 |
| `server_ssh` | 关键服务 / 进程 | 用户配置名单 | — | 未运行 | P0 |
| `server_ssh` | 时间同步 | 偏差 | > 5 s | — | P0 |
| `server_ssh` | 运行时长 | 信息 | — | — | P0 |
| `netdev_snmp` | 可达性与 sysUpTime | — | — | 不可达 | P0 |
| `netdev_snmp` | 接口状态 | admin up 且 oper down 的接口列出 | 有 down 接口 | — | P0 |
| `netdev_snmp` | 接口错包 / 丢包增量 | 采样区间增量 | > 100 | — | P0 |
| `netdev_snmp` | 接口带宽利用率 | 采样 | > 80% | > 95% | P0 |
| `netdev_snmp` | CPU / 内存 | 厂商 MIB | > 80% | > 90% | P0 |
| `netdev_snmp` | 温度 | 厂商 MIB | > 65℃ | > 75℃ | P0 |
| `netdev_snmp` | 风扇 / 电源状态 | 厂商 MIB | 异常（WARN） | 严重异常（FAIL） | P0 |
| `netdev_snmp` | 光模块收发光功率 | 厂商 MIB | 超出厂商范围 | — | P1 |
| `netdev_snmp` | 资产信息（序列号 / 型号） | 信息 | — | — | P1 |
| `netdev_ssh` | 登录可达 | — | — | 失败 | P0 |
| `netdev_ssh` | 版本 / 运行时长 | 信息 | — | — | P0 |
| `netdev_ssh` | 接口摘要 | 列出 down 接口 | 有异常 down | — | P0 |
| `netdev_ssh` | CPU / 内存 | 按厂商命令解析 | > 80% | > 90% | P0 |
| `netdev_ssh` | 配置变更 | 基线哈希比对 | 发生变化 | — | P1 |

## 附录 D：参考项目与资料

| 名称 | 用途 | 备注 |
| --- | --- | --- |
| [bobhe2016/net-topo-cmd-generator-web](https://github.com/bobhe2016/net-topo-cmd-generator-web) | 拓扑 + 命令生成的产品形态参考 | 仓库无 LICENSE 文件（GitHub license: null，README 自称 MIT）；不复制代码，只借鉴思路自研；如需复用先取得明确许可 |
| NetBox | 设备 / 拓扑数据模型思路参考 | 不复制代码；如接入按独立服务对接 |
| Oxidized | 配置备份 / 变更检测思路参考（V1.5） | 同上 |
| Netmiko / Napalm | 厂商命令与设备交互思路参考 | 可作为依赖库使用，保留其许可证 |
| Zabbix / Prometheus | 监控告警数据源（P1 只读对接） | 不把其代码并入本项目 |
| OpenAI Chat Completions 兼容接口（tools / function calling） | AI 助手的模型调用协议 | Provider 可配置 base_url / api_key / model |
| MCP（Model Context Protocol） | 对外暴露工具接口（P1） | Streamable HTTP / stdio + Token 认证 |

---

*（文档完）*
