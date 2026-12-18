# 更新日志

本项目遵循 [语义化版本](https://semver.org/lang/zh-CN/)。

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
