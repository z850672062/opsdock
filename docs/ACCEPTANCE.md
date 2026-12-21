# OpsDock V1.0 验收对照表

对应 PRD（[PRD.md](PRD.md)）第 11.3 节 V1.0 验收清单。自动化部分由 `backend/tests/`（pytest，共 33 项）与前端构建覆盖；标注“手动/真机”的项需在真实环境中确认。

| # | 验收项 | 状态 | 验证方式 / 说明 |
| --- | --- | --- | --- |
| 1 | `docker compose up` 后完成首次口令设置与登录；错误口令 5 次触发限流 | ✅ | `test_api.py`：初始化、登录、改口令、限流（429） |
| 2 | 分类（两级）与链接 CRUD、图标、标签、置顶、排序、最近访问、搜索；内外网切换 | ✅ | `test_api.py` 分类/链接/搜索/点击/排序；前端构建通过（交互为手动） |
| 3 | 书签 HTML 导入（预览 / 去重 / 按文件夹建分类）；JSON 导出再导入还原 | ✅ | `test_api.py` 书签导入预览与导入、JSON 导出/导入；`test_bookmarks.py` |
| 4 | 子网 / VLSM 计算、≥15 个内置工具、本地计算离线可用 | ✅ | 工具箱 17 个 P0 工具为前端本地实现（构建通过；手动验证） |
| 5 | 自定义外链工具新增 / 展示 / 跳转 | ✅ | 前端构建通过（手动验证）；`kind=tool` 链接接口有测试覆盖 |
| 6 | 命令生成器搜索、华为 VLAN 模板生成、带注释 / 纯命令版、复制 | ✅ | `test_commands.py`：全部 36 个内置模板 examples 逐个渲染校验；纯命令版无 `#` 注释 |
| 7 | 非法参数被拦截（VLAN 5000、IP 格式错、端口格式错等） | ✅ | `test_commands.py::test_render_validation_errors` |
| 8 | 模板管理：自定义模板 CRUD、克隆内置、导入导出（JSON / YAML） | ✅ | `test_commands.py::test_custom_template_crud_clone_and_readonly` / `test_export_and_import_templates` |
| 9 | 拓扑：新建、多节点多连线、属性、撤销重做、刷新保留；JSON 导出再导入 | ✅ | `test_topology.py` CRUD / 乐观锁 / 复制 / 导出导入；画布交互为手动验证 |
| 10 | 拓扑状态叠加按巡检结果着色 | ✅ | 前端读取关联链接 `status`（M4 回写有测试）；界面手动验证 |
| 11 | 拓扑选中华为节点“生成配置”带入厂商与接口预填 | ✅ | 前端预填 + `prefill` 参数（构建通过；手动验证） |
| 12 | URL 目标巡检：状态码 / 耗时 / 证书 / 关键词；HTML 与 Excel 报告可导出且无凭据 | ✅ | `test_inspection.py::test_run_url_targets_and_reports`（真实本地 HTTP 服务）、自签名 HTTPS 回退测试 |
| 13 | SSH 凭据 + 服务器目标测试、采集 CPU / 内存 / 磁盘；接口凭据脱敏 | ✅ 逻辑 | 凭据加密 / 掩码 / 引用保护 / 解析器 / 模拟 SNMP 有测试；**真实 SSH 设备采集需真机验证** |
| 14 | SNMP 目标巡检接口状态、CPU 等；异常项 WARN / FAIL | ✅ 逻辑 | `test_inspection.py::test_snmp_with_fake_client`（模拟华为设备）；**真实设备 MIB 需真机验证** |
| 15 | 定时任务按 Cron 触发；历史可查 | ✅ | `test_inspection.py::test_schedules_crud`（校验 / 下次时间 / 启停）；到点触发由 APScheduler 负责 |
| 16 | AI Provider 配置、测试连接、流式对话、只读工具调用 | ✅ | `test_m5_ai.py`（模拟 OpenAI 兼容服务，流式 tool_calls）；真实 OpenCode Go 已联调通过 |
| 17 | AI 写操作确认卡：取消不生效、确认生效并写审计、不可重放、10 分钟过期 | ✅ | `test_m5_ai.py::test_chat_write_confirmation_flow`（409 重复确认、400 过期、审计断言） |
| 18 | 命令生成器 AI 兜底：带水印提示、可复制、可另存为模板 | ✅ | `test_m5_ai.py::test_command_generate_endpoint`；另存为模板走 `POST /command-templates` |
| 19 | 审计日志筛选分页；重启后数据仍在 | ✅ | `test_api.py::test_audit_logs_and_backup`；SQLite 持久化到 `data/` |
| 20 | 仓库含 LICENSE、THIRD_PARTY_NOTICES、README 快速开始；CI 通过 | ✅ | GitHub Actions 工作流（后端 pytest + 前端构建）；文档见 `docs/DEPLOYMENT.md` |
| 21 | 导航台一键巡检全部平台链接并回写状态灯；localhost → host.docker.internal 回退 | ✅ | `test_inspection.py::test_run_scope_links_inspects_nav_links` / `test_localhost_rewrite_and_fallback` |
| 22 | 巡检结果可展开查看报错 / 指标，可打开链接确认；报告导出 | ✅ | `test_inspection.py` 报告导出断言；前端详情页构建通过 |

## 已知限制（P1 / 后续版本，不阻塞 V1.0）

- Webhook 通知、巡检趋势图、光功率 / 资产序列号、配置基线变更检测、巡检 AI 解读
- MCP Server（对外暴露工具给 OpenCode / Claude 等外部 Agent）
- 多用户与角色管理界面（数据模型已预留，V1 为单一口令）
- 拓扑 SNMP（LLDP / CDP）自动发现、PNG 导出、兼容参考项目 JSON
- 备份“一键恢复”上传（当前按 `docs/DEPLOYMENT.md` 手动恢复）
- SSH / 网络设备厂商命令解析基于通用输出编写，尚未覆盖全部型号，欢迎真机反馈
