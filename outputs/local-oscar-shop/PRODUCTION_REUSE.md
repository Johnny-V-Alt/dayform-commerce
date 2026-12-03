# 本阶段开源复用清单

只统计本次部署阶段新增的复用，不把之前的 Oscar、PayPal、履约和邮件实现重复计数。

## Cookiecutter Django：原样复制与适配分开

上游：[cookiecutter/cookiecutter-django](https://github.com/cookiecutter/cookiecutter-django/tree/45baa3dc901c81fc9981e1759be74c4df6f65345)，BSD-3-Clause。保留的 22 个原文件及逐文件哈希位于 `deploy/vendor/cookiecutter-django/SOURCE.json`，包含许可证；**22 份参考文件不等于 22 份都被用进运行代码**。

| 类型 | 上游内容 → 本项目位置 | 数量 |
|---|---|---:|
| 原样复制，接入 Linux 运行配置（未实跑） | Django `entrypoint` → `deploy/linux/entrypoint`；Postgres `backup`、`constants.sh`、`messages.sh` → `deploy/linux/maintenance/` | 4 个文件，70 行非空内容 |
| 适配 Python 3.11 和现有项目路径 | Django `Dockerfile`、`start` → `deploy/linux/` | 2 份上游文件 |
| 适配既有任务和角色/卷/日志 | `docker-compose.production.yml` → `deploy/compose.yml` | 1 份上游配置 |
| 适配现有 Oscar 设置 | `config/settings/production.py` → `shop/settings_production.py` | 1 份上游配置 |
| 适配本地证书、Linux ACME 和私有媒体限制 | Traefik YAML、NGINX `default.conf` → `deploy/render_proxy.py` 生成配置 | 2 份上游配置 |

合计：**4 个运行文件原样复制；6 份上游配置/脚本经适配落入 5 个文件**，共 9 个落地文件。适配部分仅有 28 行非空文本与上游逐字匹配，其余是项目适配，不把它们算成“复制的源码”。数值由 `deploy/audit_reuse.py` 计算并保存于 `evidence/production/reuse.json`；忽略空白、保留顺序匹配，不表示业务逻辑百分比。许可证单独保留，不计作功能源码。

没有套用上游会删除当前数据库的 `restore` 脚本；本项目恢复工具只创建新数据库。也没有应用上游用户模型、迁移、Celery 或认证模块，以免替换已有商城结构。上游当前默认 Django 6/Python 3.14，不能整套直接覆盖这个 Django 5.2/Python 3.11 项目。

## 直接运行原生组件

| 项目 | 实际复用 | 本次状态 |
|---|---|---|
| [PostgreSQL](https://www.postgresql.org/) 17.12 | 数据库、`initdb`/`pg_ctl`/`pg_dump`/`pg_restore` | 已运行并完成迁移、转储和新库恢复 |
| [restic](https://github.com/restic/restic) 0.20.0 | 原生加密仓库、快照、全数据校验和子目录恢复 | 已运行，包括定时备份和实际恢复 |
| [Traefik](https://github.com/traefik/traefik) 3.8.0 | HTTP→HTTPS、TLS、按主机与路径路由 | 本机已运行；真实 ACME 未验收 |
| [NGINX](https://github.com/nginx/nginx) 1.30.8 | 商品媒体文件服务 | 本机已运行，私有文件路径拒绝 |
| [Waitress](https://github.com/Pylons/waitress) 3.0.2 | 已有依赖的 WSGI 服务与可信代理处理 | 本机部署运行，不使用开发服务器代替 |
| [Docker Compose](https://github.com/docker/compose) 5.7.1 | 官方独立 CLI 配置解析 | 仅配置校验；没有 Docker 引擎 |

前 4 个是本阶段新增并实际运行的官方原生组件，直接使用未修改的发布程序，不是自行重写数据库、代理或加密算法。Windows 发布包来源和 SHA256 在 `deploy/.runtime/tools/install.json`。PostgreSQL、restic、Traefik 和独立 Compose 已比对发布者校验和；NGINX 从官方网站通过 HTTPS 下载并记录本地 SHA256，未验证发布者 PGP 签名，不声称同等级供应链验证。

## Python 原生依赖

新增 8 个直接依赖，固定在 `requirements-production.txt`：

- `django-environ`：原生环境变量/数据库 URL 解析。
- `whitenoise`：原生静态文件压缩、摘要清单和 WSGI 服务。
- `psycopg[binary]`：原生 PostgreSQL 驱动。
- `PyYAML`：生成/读取代理配置。
- `cryptography`：本地 CA 与证书签发，未自写加密实现。
- `psutil`：识别、停止自己管理的子进程。
- `sentry-sdk`：原生 Django/日志集成；本地内存传输验证脱敏，远端 DSN 未配置。
- `gunicorn`：Linux WSGI 启动配置，已安装但没有在 Windows 运行，也没有容器运行验收。

前 6 项已用于本机演练；Sentry SDK 在测试中实际执行；Gunicorn 为待 Linux 验收的依赖。第三方 Python 包未改源码。Healthchecks 只使用公开 Ping API，**没有复制或部署 Healthchecks 服务端**。

自写部分主要是现有项目的连接代码：独立数据目录、本机守护、配置生成、仅恢复到新库、数据/媒体逐项校验、健康检查及验收脚本。不能把整个商城描述成“都从 GitHub 复制完成”，也不按第三方总代码体积捏造复用率。
