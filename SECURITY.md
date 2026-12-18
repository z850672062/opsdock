# 安全策略（Security Policy）

## 报告漏洞

请**不要**在公开 Issue 中披露安全问题。请通过 GitHub Security Advisory（仓库 Security 页 → Report a vulnerability）私下报告，或联系维护者。我们会尽快确认并回复。

## 安全设计要点

- 管理员口令使用 Argon2id 哈希；会话使用 HttpOnly + SameSite=Lax Cookie（HMAC 签名）。
- 登录失败限流：同一来源 5 分钟内连续失败 5 次后暂时锁定。
- 后续里程碑引入的巡检凭据、AI 服务 api_key 均使用 AES-256-GCM 加密存储，主密钥来自 `OPSDOCK_SECRET_KEY` 或 `data/secret.key`，不写入数据库。
- 任何 API 响应、日志、报告、AI 上下文都不包含凭据明文；返回一律掩码。
- AI 的写操作必须经用户确认并写入审计日志；V1 不提供“读取凭据”“连接设备执行命令”的 AI 工具。
- 系统不含遥测；除用户配置的 AI 服务与用户触发的网络探测外，不发起外部请求。

## 部署建议

- 通过反向代理（Nginx / Caddy）启用 HTTPS 后再暴露到可信网络之外。
- 本项目定位为内网 / 自托管工具，不建议直接暴露在公网。
- 妥善备份 `OPSDOCK_SECRET_KEY`（或 `data/secret.key`）与 `data/` 目录；主密钥丢失将导致已加密凭据不可恢复。
- 巡检建议使用只读账号与最小权限。
