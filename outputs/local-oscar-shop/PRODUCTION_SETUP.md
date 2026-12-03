# 本机部署与恢复演练

2026-11-25。Local rehearsal is implemented and tested. Public deployment is pending.

本阶段按你的要求只在本机实施。使用独立 PostgreSQL 17.12、Waitress 3.0.2、Traefik 3.8.0、NGINX 1.30.8 和 restic 0.20.0。`DEBUG=False`，实际 HTTPS、数据库、后台任务、加密备份均运行。原 SQLite / `8001` 商城继续保留。

## 访问与登录

- 日常原商城：<http://127.0.0.1:8001/>；后台：<http://127.0.0.1:8001/dashboard/>。
- 隔离部署演练：<https://localhost:8443/>；后台：<https://localhost:8443/dashboard/>。
- 演练 HTTP `8080` 自动跳转到 HTTPS；`8101`/`8102` 是内部服务，数据库只监听本机 `55433`。
- 管理员仍是 `localadmin`，密码保存在 `data/local-admin.json`。演练库复制了原管理员，无须另设账号。不要把该文件或任何 `.env` 发到聊天或提交 Git。

演练证书由本机 CA 签发，**没有安装到 Windows 信任库**。浏览器默认不信任，因此 `8443` 不具备正式网站的免配置访问体验；不要忽略证书错误。自动验收使用 `deploy/.runtime/tls/ca.pem` 显式验证证书。日常查看可以继续使用 `8001`。真实域名、公开可信证书和 ACME 续期要留到有服务器/域名后验收。启动时若证书不足一天有效期会重新签发本地证书，CA 文件也随之更新。

## 启动、停止和状态

在本项目目录打开 PowerShell：

```powershell
.\start-production-rehearsal.ps1
```

保留此窗口。另一个 PowerShell 窗口停止：

```powershell
.\stop-production-rehearsal.ps1
```

也可在启动窗口 Ctrl+C。停止保留所有数据。脚本不会终止不属于演练站的端口占用者。状态命令：

```powershell
..\..\work\.venv\Scripts\python.exe deploy/rehearsal.py status
```

启动器管理 Web、邮件任务、PayPal 对账任务、图片服务器、HTTPS 代理和备份任务；它会拉起退出的子进程。Windows 的开机自启动尚未注册，不能据此声称电脑重启后自动运行。正常商城仍用原来的 `start.ps1`/`stop.ps1`，两套数据独立。

## 代码、数据与密钥位置

项目根目录：`C:\Users\ASUS\Documents\Codex\2026-11-23\https-github-com-django-oscar-django\outputs\local-oscar-shop`。

| 内容 | 项目根目录下的位置 |
|---|---|
| Django 生产设置 | `shop/settings_production.py` |
| Linux 部署文件 | `deploy/compose.yml`、`deploy/linux/` |
| 原数据库/媒体 | `data/db.sqlite3`、`data/media/` |
| 演练 PostgreSQL 数据文件 | `deploy/.runtime/postgres-data/`，主库 `dayform` |
| 演练媒体、静态文件、邮件 | `deploy/.runtime/app-data/` |
| 演练环境及应用数据库凭据 | `deploy/.runtime/rehearsal.env` |
| 数据库管理账号 | `deploy/.runtime/database-admin.json`；与 Web 普通数据库账号分开 |
| HTTPS 证书 | `deploy/.runtime/tls/` |
| 组件日志 | `deploy/.runtime/logs/` |
| 加密备份仓库 | `deploy/.runtime/backup-repository/` |
| 备份计划和最近凭据指针 | `deploy/.runtime/backup-schedule.json`、`latest-backup.json`、`latest-restore.json` |
| 恢复出来的文件 | `deploy/.runtime/restored/`；恢复库名以 `dayform_restore_` 开头 |
| 验收证据 | `evidence/production/` |

`.runtime`、`.env` 已被 Git/Docker 构建上下文排除。备份口令位于私有 `rehearsal.env`，请与备份仓库分开保存在自己的密码管理器中；丢失口令无法解密。当前保留了私有明文迁移/备份中间文件供核对；不要把整个 `.runtime` 当成可公开交付的源码包。

## 自动备份与恢复

演练守护程序运行期间，每 24 小时创建一次 restic 加密快照，并用 `check --read-data` 读取全部备份内容校验。首轮自动任务已执行成功；计划见 `backup-schedule.json`。演练备份时会短暂停止 Web 和两个业务任务，确保数据库与媒体一致，然后自动恢复。不要同时运行多个备份/恢复验收任务。

立即备份、恢复到新库：

```powershell
..\..\work\.venv\Scripts\python.exe deploy/backup_restore.py backup
..\..\work\.venv\Scripts\python.exe deploy/backup_restore.py restore
```

服务需处于运行状态。恢复默认选择最近一次本机备份，创建**新目录、新数据库**；不会删除或覆盖原库，也不会自动切换业务。结果位置和库名见 `latest-restore.json`。每轮先用上面的 `restore` 生成新库，再执行：

```powershell
..\..\work\.venv\Scripts\python.exe deploy/verify_restored.py
```

该命令会暂时暂停演练站，将 HTTPS 接到恢复库和恢复媒体，验证历史订单并新增一笔测试订单，随后切回原演练库。不要对已完成下单验收的同一个恢复库再次运行；需要重验时重新执行 `restore`。仅适用于本地测试环境。

目前备份在同一台电脑，**没有异地灾备**。自动任务也依赖演练启动窗口持续运行。尚未设置自动删旧/保留数量，避免自动删除可恢复快照；正式运营需按磁盘容量制定保留策略。数据库管理员凭据和 restic 口令应另行保管。

## 日志、健康检查和告警

`/health/live/` 表示 Web 存活；`/health/ready/` 检查数据库以及邮件/PayPal 任务心跳，失联或心跳过期返回 503。只返回状态，不公开连接信息。备份任务结果单独保存在 `backup-schedule.json`。

Sentry 官方 SDK 已接入，异常事件会去掉请求、用户信息、格式化日志参数、异常字符串和栈帧变量。Healthchecks Ping API 接入两个业务任务和备份成功/失败状态。本机 SDK 传输前脱敏及 Ping 调用约定已测试；未填写远端 DSN/Ping URL，没有声称真实报警投递成功。Linux Compose 的容器日志限制为每组件 3×10MB；本机演练日志是独立文件，需自行查看磁盘使用。

## 有服务器后的 Linux 方案（尚未构建运行）

Compose 服务包括 PostgreSQL、一次性迁移、Gunicorn Web、两个后台任务、NGINX、Traefik、备份和恢复工具。5 个基础镜像已固定发布摘要；Web 用普通数据库角色，数据库/媒体/证书/备份分卷持久化，只有 80/443 公开。

1. 在 Linux 安装 Docker Engine + Compose，复制源码，安装 Python 和 `python-dotenv`/`PyYAML` 以运行控制脚本。
2. 将 `deploy/production.env.example` 复制为 `deploy/.env`，填写真实域名、随机密钥和不同的数据库/备份口令。数据库 URL 中密码需要 URL 编码。保持 `DJANGO_ALLOWED_HOSTS` 包含业务域名及 `localhost`，后者供内部探针使用。
3. DNS 指向服务器并开放 80/443；运行 `python deploy/linux_control.py check`，再 `python deploy/linux_control.py up`。它先构建、迁移，再启动服务。占位值会被拒绝。
4. 当前数据库/图片迁移需要在启动业务前安排；不要对已有库直接运行覆盖式恢复。可以将本机原生 PostgreSQL 转储迁移到空的新库，并核对商品、订单、库存和图片后再切换。
5. 将 Django Sites 中 `SITE_ID=1` 的域名改为真实商城域名，并检查密码重置等邮件的链接。正式收款、SMTP、发件人地址、承运商及正式税费仍按各自配置文档联调。当前示例数据和测试下单不能作为真实收款验收。
6. 首次部署成功后才安装 `deploy/linux/dayform.service`，将 `/opt/dayform` 改为实际路径，再 `systemctl enable --now dayform`。该单元配合 Docker 的 `unless-stopped` 用于主机启动恢复，尚未做真实 Linux 重启验收。

维护时的一致备份：`python deploy/linux_control.py backup`。定时在线备份使用上游 `pg_dump` 脚本与 restic；数据库本身是一致快照，但跨数据库/媒体不是一个事务，涉及删除或替换媒体时应使用维护备份。

Linux 恢复工具（需要先构建备份镜像）：

```bash
docker compose --env-file deploy/.env -f deploy/compose.yml run --rm restore latest
```

它创建新的 `dayform_restore_*` 库和 `recovery_data` 卷中的新目录，不切换正在运行的商城。验证后再修改数据库 URL 和媒体挂载。远端 restic 仓库须提前初始化；设置 S3 凭据和仓库地址后才能验收异地备份。容器挂载、Linux 文件权限及恢复工具尚待实机执行验证。

当前没有 Docker 引擎/可用 WSL，也没有 Linux 服务器和域名；只完成官方 Compose 配置校验、Shell 语法及镜像存在性核验。**没有完成 Docker build/up、公网 HTTPS、真实主机重启、远端报警或异地恢复验收。**
