# Third-Party Notices

OpsDock is released under the MIT License (see `LICENSE`). It depends on the
following third-party open-source packages. Versions and complete license texts
are available in `backend/requirements.txt`, `frontend/package-lock.json`, and
the generated SBOM for each release.

> 本清单为工程记录，不构成法律意见；新增依赖前请确认其许可证与 MIT 兼容（参见 `docs/PRD.md` 附录 E）。

## 后端（Python）

| 包 | 许可证 | 用途 |
| --- | --- | --- |
| FastAPI | MIT | Web API 框架 |
| Uvicorn | BSD-3-Clause | ASGI 服务器 |
| SQLAlchemy | MIT | ORM |
| Pydantic / pydantic-settings | MIT | 数据校验与配置 |
| argon2-cffi | MIT | 管理员口令哈希（Argon2id） |
| python-multipart | Apache-2.0 | 文件上传表单解析 |
| cryptography | Apache-2.0 OR BSD-3-Clause | 加密基础库（后续里程碑凭据加密） |
| httpx | BSD-3-Clause | HTTP 客户端（网络工具探测、后续 AI 调用） |
| dnspython | ISC | DNS 查询 |
| pytest（开发依赖） | MIT | 测试框架 |
| paramiko | LGPL-2.1 | SSH 客户端（作为未修改的依赖库使用） |
| pysnmp | BSD-2-Clause | SNMP v1 / v2c / v3 客户端 |
| APScheduler | MIT | 定时巡检调度 |
| openpyxl | MIT | Excel 巡检报告导出 |
| PyMySQL | MIT | MySQL 数据库驱动 |

## 前端（JavaScript / TypeScript）

| 包 | 许可证 | 用途 |
| --- | --- | --- |
| Vue | MIT | 前端框架 |
| Vue Router | MIT | 路由 |
| Pinia | MIT | 状态管理 |
| Naive UI | MIT | UI 组件库 |
| @vicons/ionicons5 | MIT | 图标（Ionicons） |
| Vite | MIT | 构建工具 |
| TypeScript | Apache-2.0 | 类型系统 |
| vue-tsc（开发依赖） | MIT | 类型检查 |
| @vitejs/plugin-vue（开发依赖） | MIT | Vue 插件 |

## 说明

- 运行时依赖只使用宽松许可（MIT / BSD / Apache-2.0 / ISC）。
- 后续里程碑计划引入的依赖（如 netmiko[MIT]、Jinja2[BSD-3-Clause]）将仅作为未修改的依赖库使用，并在此处登记。
- 不复制任何 GPL / AGPL 项目代码；如参考开源项目思路（如 `net-topo-cmd-generator-web`，仓库无 LICENSE 文件），仅借鉴产品形态并自行实现。
