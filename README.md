# OpsDock（运维码头）

**简体中文** | [English](README.en.md)

> 把散落的运维平台、工具和设备，停靠到一个工作台。

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
![Status](https://img.shields.io/badge/v1.3.0-brightgreen)
![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![Vue](https://img.shields.io/badge/Vue-3-42b883?logo=vue.js&logoColor=white)

仓库地址：<https://github.com/z850672062/opsdock>

OpsDock 是一个面向个人与小型团队的**开源自托管运维统一工作台**：一个界面搞定平台入口导航、常用小工具、网络拓扑、设备命令生成、一键巡检，能通过工具调用操作系统的 AI 助手，以及一键启动常用本地软件的「本地工具 / Ctrl+K 快速启动」。

- 中文界面 · Docker 一键部署 · 数据全部保存在自己的机器上 · MIT 开源
- 产品需求文档见 [`docs/PRD.md`](docs/PRD.md)；部署 / 备份恢复 / 反代 / FAQ 见 [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md)；V1 验收对照见 [`docs/ACCEPTANCE.md`](docs/ACCEPTANCE.md)

## 当前进度

| 里程碑 | 内容 | 状态 |
| --- | --- | --- |
| M1 基座与导航 | 登录 / 设置 / 审计、链接导航、书签导入导出、工具箱（内置小工具 + 自定义外链） | ✅ 已完成（v0.1.0） |
| M2 命令生成器 | 模板库、参数表单、带注释配置、AI 兜底生成 | ✅ 已完成（v0.2.0，AI 兜底待 M5 接入） |
| M3 网络拓扑 | 拖拽画布、状态叠加、拓扑 → 生成配置 | ✅ 已完成（v0.3.0） |
| M4 一键巡检 | URL / 端口 / SSH / SNMP 巡检、定时任务、HTML/Excel 报告 | ✅ 已完成（v0.4.0，Webhook 通知等 P1 项后续补） |
| M5 AI 助手 | OpenAI 兼容模型、工具调用、写操作确认 + 审计 | ✅ 已完成（v0.5.0；MCP、巡检 AI 解读等 P1 项后续补） |
| M6 收尾发布 | 备份、验收对照、部署文档、v1.0.0 | ✅ 已完成（v1.0.0） |
| 本地工具 / 快速启动 | 本地软件卡片墙、工具管理、本机启动助手（Windows）、Ctrl+K 全局快速启动 | ✅ 已完成（v1.3.0） |

## 快速开始（Docker）

```bash
git clone https://github.com/z850672062/opsdock.git
cd opsdock

# 1. 准备数据目录（首次启动页面会引导设置管理员口令）
cp .env.example .env        # 可选：修改时区、端口、主密钥等

# 2. 构建并启动（首次构建需要几分钟）
docker compose up -d --build

# 3. 浏览器打开
#    http://localhost:8080
#    如果 8080 被占用：在 .env 里加 OPSDOCK_HOST_PORT=18080 后执行 docker compose up -d，
#    然后访问 http://localhost:18080
```

- 首次打开会提示**初始化管理员口令**（至少 6 位）。
- 数据保存在 `./data`（SQLite 数据库、上传的图标、缓存与备份）。
- 如需更改配置：编辑 `.env` 后 `docker compose up -d`；所有变量见 [`.env.example`](.env.example)。

### 拉镜像 / 装依赖网络不畅时（国内网络常见）

- 先检查 Docker Desktop → Settings → Resources → Proxies：若设置了不可用的代理，改为 Off 或可用的本地代理；或在 Docker Engine 配置里加 `registry-mirrors`。
- 也可以把镜像和包源换成国内镜像：复制 `.env.example` 为 `.env`，取消文件末尾“构建镜像时的网络选项”几行的注释后再 `docker compose up -d --build`。
- 若 `docker pull hello-world` 正常，但 `docker compose up --build` 报 `failed to fetch anonymous token ... auth.docker.io`（BuildKit 没走代理）：先手动拉好基础镜像 `docker pull node:22-alpine` 与 `docker pull python:3.12-slim`，再在 `.env` 里配置国内 npm / pip 源，然后重新构建即可。

> 正式部署建议显式设置随机长字符串 `OPSDOCK_SECRET_KEY` 并单独备份；若留空，系统会自动生成 `data/secret.key`。主密钥丢失将导致后续加密凭据不可恢复。
> 本项目定位为内网 / 自托管工具，如需跨网访问请通过 Nginx / Caddy 反代并启用 HTTPS。

### 不用 Docker 的开发模式

```bash
# 后端（Python 3.10+，推荐 3.12）
cd backend
pip install -r requirements-dev.txt
uvicorn app.main:app --reload --port 8080

# 前端（另开终端，Node 20+）
cd frontend
npm install
npm run dev        # http://localhost:5173 ，/api 代理到 8080
```

## M1 已实现功能

### 链接导航（导航台 `/`）
- 分类（两级）管理：新增 / 重命名 / 排序 / 删除（链接自动移入“未分类”）
- 链接 CRUD：名称、URL、内网 / 外网双地址、描述、标签、分类、置顶、图标（自动获取 favicon / 自定义 URL / 上传 / 字母兜底）
- 搜索（名称 / URL / 描述 / 标签；按 `/` 聚焦），按分类 / 标签筛选
- 最近访问与点击统计、置顶区
- 状态灯位（显示链接最近一次巡检状态，巡检接入见 M4）
- 拖拽排序、跨分类拖动
- 浏览器书签 HTML 导入（预览、去重、按书签文件夹建分类）、JSON 导入 / 导出
- 顶部“内网 / 外网”模式切换（本机记忆）

### 工具箱（`/tools`）
内置 17+ 小工具（本地计算类不上传数据）：

- 网络计算：子网 / CIDR 计算器、VLSM 子网划分、进制转换、掩码 / 前缀互转
- 网络查询（后端发起）：DNS 查询、TCP 端口检测、SSL 证书查看、HTTP 响应头检查
- 编解码 / 格式：JSON 格式化与校验、文本 Diff、Base64 / URL 编解码、时间戳转换、正则测试、Hash（MD5 / SHA-1 / SHA-256）、JWT 解析、UUID / 随机密码
- 运维速查：Cron 表达式解析与下次执行时间、常用端口速查表
- 自定义外链工具：新增 / 编辑 / 删除 / 点击跳转

### 系统
- 首次初始化管理员口令；口令登录、退出、修改口令；登录失败限流（5 次 / 5 分钟）
- 系统设置：站点名称、时区、默认主题（亮 / 暗 / 跟随系统）；数据备份下载（zip）
- 审计日志：登录、链接 / 分类写操作、导入、设置变更、备份等记录，可按动作筛选分页
- 健康检查接口：`GET /api/v1/health`

> 六个核心模块（链接导航、工具箱、命令生成器、网络拓扑、一键巡检、AI 助手）均已可用；MCP Server、Webhook 通知、巡检 AI 解读等 P1 项按计划在后续版本补充。

## M2 已实现功能（命令生成器 `/commands`）

- 内置 36 个模板：华为 VRP、H3C Comware V7、Cisco IOS/IOS-XE、锐捷 RGOS × 9 类常用场景（创建 / 删除 VLAN、Access、Trunk、接口描述与启停、VLANIF / SVI 网关、LACP 链路聚合、静态路由 / 默认路由、查看与保存命令）
- 模板库：关键词搜索（如 vlan 划分、trunk、聚合、静态路由、save）、按厂商 / 分类筛选
- 参数化表单：文本 / 数字 / 下拉 / 开关 / 端口列表 / VLAN 列表 / IPv4，服务端按 Schema 校验（VLAN 1–4094、IP 格式、正则、范围等）
- 端口列表辅助：`GE0/0/1-4,6` 范围写法自动展开；VLAN 列表压缩成厂商语法（`10 20 30 to 32` / `10,20,30-32`）
- 生成结果：带注释讲解版 / 纯命令版切换（纯命令版自动去掉 `#` 注释行），一键复制
- 风险提示：中 / 高风险横幅提示，高风险模板复制前需勾选“我已核对”
- 生成历史：自动记录模板 / 参数 / 输出，支持回填参数再次生成、清空
- 模板管理：自定义模板新建 / 编辑 / 删除，内置模板可停用 / 克隆后修改；JSON / YAML 导入导出
- 只生成文本，不连接、不下发到任何设备；AI 兜底生成入口已预留（M5 接入）
- 模板源文件位于 `templates/commands/*.yaml`，欢迎社区贡献（模板需带 `examples`，测试会逐个校验渲染结果）

## M3 已实现功能（网络拓扑 `/topology`）

- 多拓扑管理：拓扑列表（SVG 缩略预览、节点 / 连线数、版本与更新时间），新建空白 / 园区网示例 / 数据中心示例，复制、删除、JSON 导入导出
- 画布编辑器（自绘 SVG，无额外前端图形库依赖）：
  - 添加节点（13 种类型：路由器 / 交换机 / 防火墙 / 服务器 / 存储 NAS / 终端 / 无线 AP / IP 电话 / 摄像头 / 打印机 / UPS 电源 / 云 / 自定义，线框图标 + 画布左下角图例），拖动移动（支持多选一起移动）
  - 从节点四个边缘圆点拖出连线；同一对节点可多条连线（自动错开）
  - 滚轮缩放、空白处拖动平移、适应画布
  - Shift + 拖动框选、Shift + 点击多选、Ctrl+C / Ctrl+V 复制粘贴、Delete 删除、Ctrl+Z / Ctrl+Y 撤销重做（40 步）
- 节点属性：名称、类型、厂商、型号、管理 IP、关联平台链接、标签、备注；快捷操作：打开关联链接、复制 IP、生成配置
- 连线属性：本端 / 对端接口、带宽、聚合组、连线标签、描述、颜色、粗细、虚线
- 自动保存（防抖 1.2 秒）+ 显式保存 + 保存状态提示；版本号乐观锁，发生冲突时提示“重新加载 / 覆盖远端保存”
- 状态叠加开关：节点右上角圆点按关联链接的巡检状态着色（巡检模块 M4 接入前为“未巡检”）
- 拓扑 → 生成配置联动：选中节点 → 按厂商筛选命令模板 → 把管理 IP、从连线收集的接口、节点名称预填到命令生成页并自动生成（可继续修改参数）
- 导出：拓扑 JSON 文件、SVG 图片

## M4 已实现功能（一键巡检 `/inspection`）

- 巡检目标 5 类：URL 站点、TCP 端口、服务器（SSH）、网络设备（SNMP）、网络设备（SSH）；支持标签、关联平台链接（巡检后回写链接状态灯）、启停、高级配置 JSON（阈值 / 关键词 / 服务名单 / 采样秒数等按目标覆盖）
- 凭据管理：SSH 用户名+密码 / 私钥、SNMP v1 / v2c、SNMPv3（SHA/MD5 + AES/DES）；AES-256-GCM 加密存储、界面不显示明文、被目标引用时不可删除；“格式检查”
- 一键巡检：导航台全部链接 / 全部启用目标 / 按标签 / 勾选目标；后台线程池并发执行（默认 10 并发），结果页自动轮询进度；每个目标可单独“测试”
- 导航台一键巡检：首页“巡检全部平台”按钮直接巡检所有平台链接并回写状态灯；新增 / 编辑巡检目标时选择关联平台链接会自动填充名称与主机 / IP（SNMP / SSH 等类型从链接 URL 中提取）
- 巡检项：
  - URL：HTTP 状态码（2xx/3xx 通过、4xx 警告、5xx 失败）、响应耗时、重定向、SSL 证书剩余天数、关键词断言（包含 / 不包含）
  - TCP 端口：连通性与耗时
  - 服务器（SSH）：登录、系统信息、CPU（/proc/stat 采样）、内存、磁盘各挂载点、关键服务、NTP 同步
  - 网络设备（SNMP v1/v2c/v3）：可达性、接口 up/down、接口带宽利用率与错包 / 丢包增量采样、华为 / H3C / Cisco 的 CPU / 内存 / 温度（私有 MIB）
  - 网络设备（SSH）：版本 / 运行时长、接口摘要、CPU / 内存（按厂商命令解析，厂商自动识别）
- 结果详情：按目标分组、状态徽标、说明、耗时；“仅显示异常项”；运行中自动刷新
- 结果可点开：点击任意检查项展开完整报错 / 指标 JSON；目标 header 显示地址并提供“打开链接”按钮直接跳转确认状态
- 宿主机本地服务：巡检地址是 `localhost` / `127.0.0.1` 且容器内连不上时，会自动改用 `host.docker.internal` 重试（Docker Desktop 访问宿主机服务）；浏览器“打开链接”仍用原地址
- URL 检查对自签名 HTTPS 友好：证书校验失败时自动忽略校验完成可用性检查，并单列“SSL 证书信任”警告；SSL 证书到期天数对自签名证书同样生效
- 报告导出：HTML（自包含、可浏览器打印为 PDF）与 Excel（汇总 / 明细 / 异常项 3 个工作表），报告不含凭据明文
- 定时巡检：Cron（5 字段：分 时 日 月 周）、范围、启停、上次 / 下次运行时间；APScheduler 进程内调度，启动时自动恢复启用的任务
- 状态回写：关联链接的目标完成后更新链接状态灯（正常 / 警告 / 失败）与检查时间，首页导航台与拓扑“状态叠加”随之生效

> 已知限制：Webhook 通知、趋势图、光功率 / 资产序列号、配置基线变更检测、巡检 AI 解读按 PRD 属 P1 及后续；SSH / SNMP 解析按厂商通用输出编写，尚未真机验证，可在实际设备上试用后反馈修正。

## M5 已实现功能（AI 助手 `/ai`）

- 模型服务（OpenAI 兼容接口）：可添加多个服务（base_url / API Key / 模型名 / 超时 / 是否默认），带「OpenCode 订阅」预置模板；API Key 加密存储、界面只显示“已设置”；支持「测试连接」（读取 /models 列出可用模型）；会话级可切换模型
- 对话界面：多会话（新建 / 重命名 / 删除）、流式输出、Markdown 与代码块渲染（代码块一键复制）、停止生成、本地持久化
- 工具调用（18 个工具，10 个只读 + 8 个写操作）：
  - 只读（直接执行）：搜索 / 查看链接、外链工具、命令模板搜索与按模板渲染、拓扑与节点查询、巡检目标 / 历史 / 异常项查询
  - 写操作（必须确认）：新增 / 修改 / 删除链接，新增 / 重命名 / 删除分类，触发巡检，保存命令模板
- 写操作确认：AI 给方案 → 确认卡片（工具名、参数、后端生成的中文摘要、风险等级）→ 用户「确认执行 / 取消」→ 执行并继续对话；取消会把“用户已取消”返回给模型；确认 10 分钟过期作废；同一动作不可重复执行；同一回复含多个写操作时逐个确认
- 审计：每次确认 / 取消都写入审计日志（`ai.tool_call`：工具、参数、确认人、时间、结果）
- 安全：凭据与 API Key 永不进入模型上下文；工具返回截断 8KB 并视作数据而非指令（防提示注入）；系统提示词约束“只调用工具查真实数据、写操作需确认、不声称已下发设备”
- 命令兜底生成：命令生成器 / 模板生成页的「AI 兜底生成」入口——选厂商、填需求 → 生成带注释配置（显著“AI 生成，请人工核对”提示）→ 可复制代码块命令，或「另存为模板」直接存为自定义模板（可再去模板管理编辑参数）；结果记入命令生成历史（source=ai）
- 模型不支持工具调用（Function Calling）时会返回明确提示
- v1.2.0 会话工作区增强（借鉴 [pi-web](https://github.com/agegr/pi-web)）：
  - 会话搜索（按标题 / 消息内容）、重命名、导出 Markdown / JSON
  - 分支：助手消息「分支」创建独立会话；用户消息「编辑并分支重发」以修改后的内容新建分支并重新提问
  - 重新生成：最后一条回答可一键重新生成
  - `#` 引用其他会话：输入 `#` 选择会话（最多 3 个）作为背景资料注入模型上下文（截断、标注为参考资料）
  - 压缩上下文：把较早消息交给模型归纳为一条「历史摘要」卡片，保留最近消息继续对话
  - token 用量：记录每次回答的 token 用量（优先模型返回的 usage，否则估算）；对话头部显示当前上下文占用与消息数

## 本地工具与快速启动（`/launchpad`、`Ctrl+K`）

- **本地工具卡片墙 `/launchpad`**：按分类分组展示常用软件（首次启动内置示例：CrystalDiskInfo、CrystalDiskMark、AIDA64 Extreme、Wireshark），点一下就在**当前这台电脑**上启动；支持搜索、分类筛选、置顶、停用、启动次数与最近启动时间
- **工具管理（网页维护）**：名称 / 分类 / Emoji 图标 / 类型（程序 exe、文件夹、网页链接）/ 路径（支持 `%ProgramFiles%` 等环境变量）/ 启动参数 / 工作目录 / 管理员运行（每次弹 UAC）/ 说明；可随时「添加常用示例」
- **本机启动助手（Windows PowerShell，绿色脚本，免安装依赖）**：浏览器不能直接运行 exe，助手让网页可以安全调用本机程序——只监听 `127.0.0.1:18765`、每次请求校验令牌、只启动配置里的路径；托盘图标常驻、自动设置登录自启、可一键卸载；`本地工具 → 本机助手设置` 提供 zip 下载、令牌复制、安装命令复制与令牌重置
- **每位同事在自己电脑装一次**：团队成员各自的电脑装助手后，同一个 OpsDock 里点卡片，就在点击者自己的电脑上打开对应软件
- **Ctrl+K 全局快速启动**：任意页面按 `Ctrl+K`（或点顶栏「搜索」）弹出搜索框，同时搜索本地工具和导航台链接，↑↓ 选择、Enter 启动 / 打开、Esc 关闭
- **网页链接类型无需助手**：类型选「网页链接」的工具直接在浏览器新标签打开（比如在线子网计算器、内部小工具网页）
- **审计**：每次启动 / 启动失败写入审计日志（`launchpad.launch`，含工具、路径、结果）

## 技术栈

- 前端：Vue 3 + TypeScript + Vite + Pinia + Vue Router + Naive UI
- 后端：Python 3.12 + FastAPI + SQLAlchemy 2 + Pydantic v2 + SQLite（WAL，默认）；`DATABASE_URL` 可切 MySQL / PostgreSQL（Docker Desktop / Windows 推荐 MySQL，见部署文档）
- 部署：Docker 多阶段构建，单容器同时提供前端静态页面与 `/api`

## 目录结构

```
opsdock/
├── backend/                 # FastAPI 后端
│   ├── app/
│   │   ├── routers/         # auth / links / tools / commands / topology / inspection / settings / audit / system
│   │   ├── services/        # 书签、命令渲染、巡检引擎、调度、报告、加密
│   │   ├── models.py        # SQLAlchemy 模型
│   │   ├── schemas.py       # Pydantic 模型
│   │   ├── security.py      # 口令哈希、会话令牌
│   │   └── main.py          # 应用入口 + 静态资源托管
│   └── tests/               # pytest
├── frontend/                # Vue 3 SPA
│   └── src/{views,tools,components,layouts,stores,api,utils}
├── templates/commands/      # 内置命令模板（YAML，按厂商分文件）
├── launcher/                # Windows 本机启动助手（PowerShell 脚本：安装 / 托盘助手 / 卸载）
├── docs/PRD.md              # 产品需求文档
├── Dockerfile / docker-compose.yml
├── LICENSE (MIT) · THIRD_PARTY_NOTICES.md · CONTRIBUTING.md · SECURITY.md · CHANGELOG.md
```

## 文档

- [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md)：部署、环境变量、备份与恢复、使用 MySQL、升级、Nginx / Caddy 反代（含 SSE 配置）、常见问题
- [`docs/ACCEPTANCE.md`](docs/ACCEPTANCE.md)：V1.0 验收对照表与已知限制
- [`docs/PRD.md`](docs/PRD.md)：产品需求文档
- [`templates/commands/README.md`](templates/commands/README.md)：命令模板结构、过滤器与贡献方式
- [`CHANGELOG.md`](CHANGELOG.md)：版本更新日志

## 参与贡献

欢迎 Issue 与 PR！请先阅读 [`CONTRIBUTING.md`](CONTRIBUTING.md) 与 [`SECURITY.md`](SECURITY.md)。
新增依赖请确认许可证与 MIT 兼容，并更新 [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md)。

## 许可证

[MIT](LICENSE) © 2026 z850672062

**简体中文** | [English](README.en.md)
