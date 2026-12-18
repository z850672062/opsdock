# 更新日志

本项目遵循 [语义化版本](https://semver.org/lang/zh-CN/)。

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
