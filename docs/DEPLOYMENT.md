# OpsDock 部署与运维指南

本文档面向自托管部署 OpsDock 的用户，覆盖部署、配置、备份恢复、升级、反向代理和常见问题。

## 1. 环境要求

| 项 | 要求 |
| --- | --- |
| 部署方式 | Docker Engine / Docker Desktop（推荐）；也支持不用 Docker 的开发模式 |
| 资源 | 最低 1 核 1 GB 内存；巡检并发 10 时建议 2 GB |
| 网络 | 部署主机需能访问要巡检的内网平台、服务器与网络设备 |
| 浏览器 | Chrome / Edge / Firefox / Safari 近两年版本，PC 优先（≥ 1366×768） |

## 2. 快速开始

```bash
git clone https://github.com/z850672062/opsdock.git
cd opsdock
cp .env.example .env        # 可选：修改时区、端口、主密钥等
docker compose up -d --build
# 浏览器打开 http://localhost:8080 （或你在 .env 里设置的 OPSDOCK_HOST_PORT）
```

首次打开会引导设置管理员口令（至少 6 位）。

## 3. 环境变量

| 变量 | 默认 | 说明 |
| --- | --- | --- |
| `OPSDOCK_DATA_DIR` | `/data` | 数据目录（容器内路径） |
| `OPSDOCK_SECRET_KEY` | 空 | 凭据 / API Key 加密与会话签名主密钥。留空则自动生成到 `data/secret.key`。**务必单独备份** |
| `OPSDOCK_ADMIN_PASSCODE` | 空 | 可选：首次启动的管理员口令；不设置则在首次访问页面时初始化 |
| `OPSDOCK_TZ` | `Asia/Shanghai` | 时区，影响页面展示与定时巡检 |
| `OPSDOCK_PORT` | `8080` | 容器内监听端口 |
| `OPSDOCK_HOST_PORT` | `8080` | 宿主机映射端口（compose 使用）；8080 被占用时改这里 |
| `OPSDOCK_LOG_LEVEL` | `INFO` | 日志级别 |
| `DATABASE_URL` | 空（SQLite） | 可选：PostgreSQL DSN |
| `NODE_IMAGE` / `PYTHON_IMAGE` | 官方镜像 | 构建镜像时可换国内镜像（见 `.env.example` 末尾） |
| `NPM_REGISTRY` / `PIP_INDEX_URL` | 官方源 | 构建时 npm / pip 源，可换国内源 |

## 4. 数据目录、备份与恢复

`data/` 目录（容器内 `/data`）包含全部数据：

```
data/
├── opsdock.db        # SQLite 数据库：链接、分类、命令模板、拓扑、巡检、AI 会话、设置、口令哈希
├── opsdock.db-wal / -shm
├── secret.key        # 自动生成的加密主密钥（若未设置 OPSDOCK_SECRET_KEY）
├── uploads/          # 上传的图标
├── cache/            # favicon 缓存
├── reports/          # 报告
└── backups/          # 页面导出的备份 zip
```

**备份**

- 页面：系统设置 → 数据备份 → 下载备份（zip）；或
- 直接复制整个 `data/` 目录（`docker compose stop` 后复制更稳妥）。

**恢复（手动）**

```bash
docker compose stop
# 解压备份 zip，用其中的 opsdock.db、uploads/ 覆盖当前 data/ 目录（保留原 data/secret.key，除非备份里也包含）
docker compose start
```

> 注意：`secret.key` / `OPSDOCK_SECRET_KEY` 与数据库里的加密凭据、AI API Key 是配套的，丢了主密钥这些密文无法解密。升级、换机器时请把 `data/`（含 `secret.key`）或 `OPSDOCK_SECRET_KEY` 一起带走。

## 5. 使用 MySQL（可选，推荐 Docker Desktop / Windows 用户）

默认使用 SQLite（零配置，Linux 下稳定）。在 **Docker Desktop（Windows）** 上，SQLite 的文件锁经过 Windows 目录 bind mount（`./data:/data`）并不可靠，异常退出后可能反复出现 `database is locked`（读正常、写 500）；把数据库换成 MySQL 可以彻底避开这个问题。

1. 在 `.env` 中设置数据库密码（建议字母 / 数字 / 下划线，避免特殊字符）：

   ```
   OPSDOCK_DB_PASSWORD=OpsDock_ChangeMe_123
   OPSDOCK_DB_ROOT_PASSWORD=OpsDock_Root_ChangeMe_123
   ```

2. 使用两份 compose 文件启动（仓库自带 `docker-compose.mysql.yml`：MySQL 8.4 + 健康检查 + 命名卷 `opsdock_mysql`，opsdock 通过 `DATABASE_URL=mysql+pymysql://...` 连接）：

   ```bash
   docker compose -f docker-compose.yml -f docker-compose.mysql.yml up -d --build
   ```

3. 从现有 SQLite 迁移数据（只做一次；原 `data/opsdock.db` 会保留作备份）：

   ```bash
   # 先停掉旧的 SQLite 版容器（如果之前建过 docker-compose.override.yml 请删掉）
   docker compose down
   # 只启动 mysql 并等待健康
   docker compose -f docker-compose.yml -f docker-compose.mysql.yml up -d --wait mysql
   # 用 opsdock 镜像跑迁移脚本（读 /data/opsdock.db → 写入 MySQL）
   docker compose -f docker-compose.yml -f docker-compose.mysql.yml run --rm --no-deps opsdock \
     python /app/backend/scripts/migrate_sqlite_to_mysql.py /data/opsdock.db
   # 启动应用
   docker compose -f docker-compose.yml -f docker-compose.mysql.yml up -d
   ```

说明：

- 迁移脚本会在目标库自动建表并复制全部表（用户 / 链接 / 模板 / 拓扑 / 巡检 / AI 会话 / 审计等）；目标库已有数据时默认中止，可加 `--replace` 清空后重导。
- MySQL 数据在 Docker 命名卷 `opsdock_mysql` 中（Linux 文件系统，稳定）；`data/` 目录继续放上传图标 / 缓存 / 报告 / 备份，原 SQLite 文件可留作备份。
- **备份**：应用内「系统设置 → 数据备份」在 MySQL 模式下会导出 `database_dump.json`（全部表 JSON）+ uploads；也可用 mysqldump：
  `docker compose -f docker-compose.yml -f docker-compose.mysql.yml exec mysql sh -c 'mysqldump -uroot -p"$MYSQL_ROOT_PASSWORD" opsdock' > backup.sql`
- **外部 MySQL**：不启动 compose 里的 mysql，直接设置 `DATABASE_URL=mysql+pymysql://user:pass@host:3306/opsdock?charset=utf8mb4` 即可（需 MySQL 5.7+ / 8.x，库字符集 utf8mb4）。

## 6. 升级

```bash
git pull
docker compose up -d --build
```

- 启动时会自动创建新增的数据表，不会清空已有数据。
- 升级前建议先备份 `data/`（见上）。
- 升级后浏览器 `Ctrl+F5` 强刷一次，避免旧前端资源缓存。

## 7. 反向代理与 HTTPS

OpsDock 定位内网 / 自托管工具；如需跨网访问，请放在 Nginx / Caddy 后面并启用 HTTPS。**AI 对话和巡检进度使用 SSE 流式响应，反代必须关闭缓冲。**

### Nginx 示例

```nginx
server {
    listen 443 ssl;
    server_name opsdock.example.com;
    ssl_certificate     /etc/nginx/ssl/opsdock.crt;
    ssl_certificate_key /etc/nginx/ssl/opsdock.key;

    location / {
        proxy_pass http://127.0.0.1:8080;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;

        # SSE（AI 对话 / 巡检进度）需要关闭缓冲
        proxy_buffering off;
        proxy_cache off;
        proxy_read_timeout 600s;
    }
}
```

### Caddy 示例

```caddy
opsdock.example.com {
    reverse_proxy 127.0.0.1:8080 {
        flush_interval -1
    }
}
```

## 8. 安全建议

- 仅在内网使用，或通过 HTTPS 反代暴露给可信网络；不要把 8080 直接暴露到公网。
- 设置强管理员口令；`OPSDOCK_SECRET_KEY` 用随机长字符串并单独备份。
- 巡检使用**只读账号**（SSH 只读用户 / SNMP 只读 community 或只读用户）。
- AI 模型 API Key 加密保存、界面不回显；凭据与密钥不会进入 AI 上下文。
- 定期备份 `data/` 目录。

## 9. 常见问题（FAQ）

**拉取镜像 / 安装依赖很慢或失败（国内网络）**

- Docker Desktop → Settings → Resources → Proxies：检查代理是否可用（或设为 Off / 可用的本地代理）。
- 或配置 Docker Engine 的 `registry-mirrors`。
- 或在 `.env` 里把 `NODE_IMAGE` / `PYTHON_IMAGE` / `NPM_REGISTRY` / `PIP_INDEX_URL` 换成国内镜像与源（见 `.env.example` 末尾注释）。
- 如果 `docker pull hello-world` 正常但 `docker compose up --build` 报 `failed to fetch anonymous token ... auth.docker.io`：先手动 `docker pull node:22-alpine` 与 `docker pull python:3.12-slim`，再在 `.env` 配置国内 npm / pip 源后重建。

**端口被占用**

- 在 `.env` 增加 `OPSDOCK_HOST_PORT=18080`，执行 `docker compose up -d`，访问 `http://localhost:18080`。

**Docker Desktop 停止容器卡住（`tried to kill container, but did not receive an exit event`）**

- `docker compose down` 失败时用 `docker kill <容器ID>` 强制结束；仍不行就退出并重启 Docker Desktop（或管理员 PowerShell 执行 `wsl --shutdown` 后重启 Docker Desktop）。
- compose 已配置 `init: true`，减少此问题。数据都在宿主机 `data/`，kill / 重建容器不会丢数据。
- **不要执行 `docker compose down -v`**，也不要删 `data/` 目录。

**巡检 `localhost` / `127.0.0.1` 目标连接被拒**

- 巡检在容器内发起，`localhost` 是容器自己。OpsDock 会在直连失败时自动改用 `host.docker.internal` 重试（仅对本地地址生效），说明中会标注。
- 若宿主机服务只监听回环地址导致仍不通：让服务监听 `0.0.0.0`（如 `npm run dev -- --host`），或把链接/目标地址换成电脑局域网 IP。

**内网 HTTPS 平台证书报错（自签名 / 私有 CA）**

- URL 巡检在证书校验失败时会忽略校验完成可用性检查，并单列一条“SSL 证书信任”警告；证书到期天数对自签名证书同样生效。
- 想彻底跳过证书信任检查，可在目标“高级配置”里加 `{"verify_ssl": false}`。

**定时巡检没有执行**

- 检查时区 `OPSDOCK_TZ`、Cron 表达式（5 字段：分 时 日 月 周）以及任务是否启用；页面会显示下次运行时间。
- 调度器在进程内运行，**同一数据库只运行一个 OpsDock 实例**（不要多副本）。
- 服务重启后启用中的定时任务会自动重新注册。

**AI 助手没有回复 / 报错**

- 对话区会显示红色错误条并弹 toast；也可查看 `docker compose logs --tail=50 opsdock` 中 `AI model request failed` 日志。
- 模型需要支持 **工具调用（Function Calling）** 才能执行系统操作；不支持时会提示。纯对话可用任意模型。
- 使用 OpenCode Go 订阅（`https://opencode.ai/inference/go/openai/v1`）：OpsDock 已自动发送 `x-opencode-session` 与自有 User-Agent。若报地区 / 权限错误，请到 OpenCode Console → Settings › Privacy 把 Regions 设为 Global（DeepSeek V4 系列等模型），或在 Console 查看用量额度。
- 自建反代时确认已关闭 SSE 缓冲（见第 7 节）。

**Docker Desktop（Windows）上 `database is locked` 反复出现 / 容器停止卡死**

- 原因：Windows 目录通过 bind mount（`./data:/data`）挂进 WSL 后，SQLite WAL 依赖的 POSIX 文件锁在 9p/virtiofs 挂载上并不可靠；容器被强制 kill / 异常退出后容易出现锁状态残留，导致所有写操作（登录写审计、保存设置等）报 locked，且容器可能无法正常停止。
- **根治办法：把数据目录换成 Docker 命名卷**（数据放在 WSL 的 Linux 文件系统里，锁可靠），原来的 `./data` 留作备份。在本机建一个 `docker-compose.override.yml`（已被 .gitignore 忽略，不会提交）：

  ```yaml
  services:
    opsdock:
      volumes:
        - opsdock_data:/data
  volumes:
    opsdock_data:
      external: true
  ```

  一次性迁移命令（PowerShell）：

  ```powershell
  cd C:\souikunn\vibecoding\OpsDock
  docker compose down
  Copy-Item -Recurse data data-backup-3
  docker volume create opsdock_data
  docker run --rm -u root --entrypoint sh -v opsdock_data:/to -v "C:\souikunn\vibecoding\OpsDock\data:/from" opsdock/opsdock:latest -c "cp -av /from/. /to/ && chown -R 10001:10001 /to"
  # 写入上面的 docker-compose.override.yml 后：
  docker compose up -d
  ```

- 迁移后备份方式：应用内「设置 → 数据备份」下载 zip 不变；也可以把卷里的数据拷回宿主机目录：
  `docker run --rm -u root --entrypoint sh -v opsdock_data:/from -v "C:\souikunn\vibecoding\OpsDock\data:/to" opsdock/opsdock:latest -c "cp -av /from/. /to/"`

**登录或任何写操作报 500，日志是 `sqlite3.OperationalError: database is locked`**

- 根治：改用 MySQL（见第 5 节「使用 MySQL」，推荐 Docker Desktop / Windows 用户）。下面是不换数据库时的临时处理。
- 原因：SQLite 同一时间只允许一个写入者。常见于：① 之前强制 kill / 容器异常退出后，旧容器进程或 `-shm` 锁状态残留在 WSL 里；② 同时运行了多个 opsdock 容器挂载同一个 `data/`；③ Windows 上用数据库工具打开了 `data/opsdock.db`。
- 处理（数据安全，先备份）：
  ```powershell
  docker compose down
  docker ps -a --filter "name=opsdock"        # 确认没有多余的 opsdock 容器在跑，有就 docker rm -f
  Copy-Item -Recurse data data-backup-2
  Remove-Item data\opsdock.db-shm -ErrorAction SilentlyContinue   # 仅删 -shm（会自动重建），不要先删 -wal
  ```
  然后退出 Docker Desktop → 管理员 PowerShell 执行 `wsl --shutdown` → 重新启动 Docker Desktop → `docker compose up -d`。
- 如果仍 locked：确认 Windows 侧没有程序打开着 `data/opsdock.db`；还不行可在备份后停服删除 `opsdock.db-wal` 与 `opsdock.db-shm` 再启动（会丢失最后一次 checkpoint 之后的极少量写入，业务数据通常已在主库中）。

**忘记管理员口令**

- 停止容器后，用 SQLite 工具把 `data/opsdock.db` 里 `users` 表的 `password_hash` 置空：`UPDATE users SET password_hash='';`，重启后打开页面会重新进入“初始化管理员口令”。（该操作不影响其他数据。）

## 10. 单实例与数据规模说明

- 后端使用 SQLite（WAL 模式）+ 进程内 APScheduler，按单实例设计；支持 500+ 链接、200+ 命令模板、100+ 巡检目标。
- 需要多实例 / 更大并发时，可设置 `DATABASE_URL` 使用 PostgreSQL，并自行把调度器拆到单实例运行。

## 11. 本地工具快速启动（本机启动助手）

OpsDock 的「本地工具」页（`/launchpad`）和 `Ctrl+K` 快速启动可以一键打开常用软件（如 CrystalDiskInfo、CrystalDiskMark、AIDA64、Wireshark，或自己用 AI 写的程序）。浏览器出于安全限制不能直接运行 exe，所以 exe / 文件夹类工具需要在一个**本机启动助手**配合下运行。

**工作原理**

- 网页点击卡片（或 Ctrl+K 选中工具）→ 浏览器向 `http://127.0.0.1:18765/launch` 发请求（带 `X-OpsDock-Token` 令牌）→ 助手按 OpsDock 里配置的路径启动本机程序
- 助手只监听 `127.0.0.1:18765`（仅本机可访问）；令牌由 OpsDock 生成（`本地工具 → 本机助手设置` 查看/复制/重置），重置后旧令牌立即失效
- 每位运维同事在自己电脑上装一次助手；同一套工具清单共用，点卡片是在**点击者自己的电脑**上打开
- 网页链接类型（`target_type=url`）的工具直接在浏览器新标签打开，不需要助手
- 每次启动 / 失败都会写审计日志（`launchpad.launch`）

**安装助手（每位同事的 Windows 电脑，约 1 分钟）**

1. 打开 OpsDock →「本地工具」→ 右上角「本机助手设置」→ 点「下载启动助手（Windows）」得到 `opsdock-launcher.zip` 并解压
2. 复制弹窗里的令牌；在解压目录空白处 Shift + 右键 →「在此处打开 PowerShell 窗口」，执行：
   ```powershell
   powershell -ExecutionPolicy Bypass -File .\install-launcher.ps1 -Token "粘贴你的令牌"
   ```
   （脚本会复制到 `%LOCALAPPDATA%\OpsDockLauncher`、写入配置、在「启动」文件夹创建快捷方式实现登录自启、并立即启动助手）
3. 右下角托盘出现图标即成功；回网页点「重新检测」应显示「在线（v1.0.0，端口 18765）」
4. 卸载：运行 `%LOCALAPPDATA%\OpsDockLauncher\uninstall-launcher.ps1`（或运行解压包里的 uninstall-launcher.ps1）

**工具管理（网页里维护）**

- 「本地工具」页 →「+ 新增工具」：名称、分类、Emoji 图标、类型（程序 / 文件夹 / 网页链接）、路径、启动参数、工作目录、管理员运行、置顶、启用、说明
- 路径支持环境变量：`%ProgramFiles%\Wireshark\Wireshark.exe`、`%LOCALAPPDATA%\Programs\xxx\app.exe`；直接写文件名（如 `calc.exe`）会在 PATH 中查找
- 路径输入框右侧「浏览…」按钮：通过本机启动助手弹出 Windows 原生文件 / 文件夹选择框，自动填入完整路径（需要助手在线；未安装助手时可手动粘贴路径）
- 勾选「以管理员身份运行」：每次启动都会弹 UAC 确认（Wireshark 抓包 / AIDA64 传感器等常需要）
- 首次启动已内置 4 个示例（CrystalDiskInfo / CrystalDiskMark / AIDA64 Extreme / Wireshark），路径不符时直接编辑卡片即可；删掉后可点空状态里的「添加常用示例」找回
- 某位同事的软件装在特殊位置：让他在网页上把该工具路径改成自己电脑的路径（会影响所有人），或另建一个同名工具给该路径

**Ctrl+K 快速启动**

- 任意页面按 `Ctrl + K`（或点顶栏「搜索」按钮）：同时搜索本地工具与导航台链接；↑↓ 选择，Enter 启动 / 打开，Esc 关闭
- 选中工具但助手未运行时，会提示并自动跳到「本地工具 → 本机助手设置」

**常见问题**

- **点工具提示"本机启动助手未运行"**：托盘里没有图标 → 重新运行 `%LOCALAPPDATA%\OpsDockLauncher\start-hidden.vbs`；或 `127.0.0.1:18765` 被别的程序占用（换个占用程序再启动助手）
- **提示令牌无效（401）**：在「本机助手设置」里复制当前令牌（或重置令牌后复制新令牌），重新运行 `install-launcher.ps1 -Token "新令牌"`
- **提示找不到程序**：检查网页里配置的路径在该电脑上是否存在（环境变量会按该电脑展开）；让该同事在本机确认 exe 位置后修改路径
- **点了没反应 / 窗口没弹出来**：有些工具启动慢；若配置了管理员运行，请确认 UAC 弹窗已点"是"
- **杀毒软件拦截 PowerShell 脚本**：助手脚本只监听本机并启动白名单请求的程序，可将 `%LOCALAPPDATA%\OpsDockLauncher` 加入信任；也可先手动运行 `opsdock-launcher.ps1` 查看是否报错

## 12. 相关文档

- [README](../README.md) · [English README](../README.en.md)
- [产品需求文档 PRD](PRD.md)
- [V1 验收对照表](ACCEPTANCE.md)
- [命令模板贡献指南](../templates/commands/README.md)
- [更新日志](../CHANGELOG.md) · [安全策略](../SECURITY.md) · [贡献指南](../CONTRIBUTING.md)
