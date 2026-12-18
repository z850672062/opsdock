# 贡献指南（Contributing to OpsDock）

感谢参与 OpsDock（运维码头）！欢迎提交 Issue 和 Pull Request。

## 开发环境

- 后端：Python 3.10+（推荐 3.12），`pip install -r backend/requirements-dev.txt`
- 前端：Node.js 20+，`cd frontend && npm install`

分别启动：

```bash
# 终端 1：后端（默认 8080）
cd backend && uvicorn app.main:app --reload --port 8080

# 终端 2：前端开发服务器（默认 5173，/api 代理到 8080）
cd frontend && npm run dev
```

运行测试与构建：

```bash
cd backend && python -m pytest -q
cd frontend && npm run build
```

## PR 约定

1. 一个 PR 聚焦一件事；描述中说明动机与改动点。
2. 后端改动请补充或更新 `backend/tests/` 中的测试。
3. 新增/升级依赖：请在 PR 中注明许可证，并确认与 MIT 兼容（见 `docs/PRD.md` 附录 E）；更新 `THIRD_PARTY_NOTICES.md`。
4. 不要提交真实内网地址、账号、口令、密钥或公司信息；示例数据请使用 `example.com` / RFC 5737 地址段。
5. 代码风格：后端遵循 ruff 默认规则；前端使用 2 空格缩进与单引号（跟随现有代码）。
6. 提交前请自查：`git status` 不包含 `.env`、`data/`、`secret.key`。

## 后续可贡献方向

- 命令模板（YAML，`templates/commands/`，随 M2 开放）
- 网络设备厂商巡检适配（SNMP OID / SSH 命令解析，随 M4 开放）
- 文档、翻译与使用案例

## 许可证

贡献的代码将以 MIT License 发布。提交 PR 即表示你同意以该许可证授权你的贡献。
