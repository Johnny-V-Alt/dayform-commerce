# 本机生产部署与恢复验收

验收日期：2026-11-25，Windows 本机。The local rehearsal passed; Linux and public hosting remain unverified.

最终汇总：`evidence/production/final.json`。原站保留 627 条业务记录，演练 HTTPS/搜索就绪，6 个守护组件运行，每日备份首轮成功。Web 数据库角色已实际核验为非超级用户、不可创建数据库或角色；Linux 配置另通过了全部 9 个服务的解析及管理口令/备份口令隔离检查，见 `secret-isolation.json`。

## 已实际通过

| 验证 | 实际结果 | 证据 |
|---|---|---|
| SQLite → PostgreSQL | 627 条持久化业务记录逐项一致；修复 post-office 收件人列表的默认序列化问题 | `evidence/production/migration.json` |
| 全套回归 | SQLite 143 项、PostgreSQL 143 项全部通过；支付/退款供应商使用隔离模拟 | `sqlite-tests.log`、`postgres-tests.log` |
| HTTPS 页面与测试下单 | 本地 CA 证书验证开启；商品、购物车、国际地址、配送、最终确认、管理后台共 32 项通过 | `https-shop.json` |
| 实际订单 | 演练主库订单 `100011`，SKU `DEMO-NOTE`，数量 1，CNY 76.68；库存分配增加 1，无真实付款 | `shopping.json` |
| 静态与媒体 | WhiteNoise 带摘要静态文件与 NGINX 商品图片实际返回 200；私有/不存在路径返回 404；缺 CSRF 返回 403 | `https-shop.json` |
| 子进程故障恢复 | 主动结束自己管理的 Web 子进程，约 4.59 秒自动换 PID 并恢复 HTTPS 就绪 | `process-recovery.json` |
| 完整停止 | Web、媒体、HTTPS、重定向、PostgreSQL 五个监听端口全部释放 | `full-stop.json` |
| 完整重启 | 重新启动数据库及服务；原订单、SKU、库存分配和国际金额快照保留，共 29 项通过 | `https-persistence.json` |
| 加密备份 | 原生 `pg_dump` + restic；备份仓库 `check --read-data` 无错误，包含 60 个媒体文件 | `backup.json`、`restic-check.log` |
| 恢复到新库 | 639 条业务记录逐项一致，60 个媒体文件哈希一致；新库 `dayform_restore_9e73efacbf25`，原库保留 | `restore.json` |
| 恢复后实际运行 | HTTPS 临时连接恢复库和恢复媒体，历史订单仍存在并新增测试订单 `100012`，35 项通过 | `restored-runtime.json`、`restored-shopping.json` |
| 自动备份任务 | 首轮定时任务成功，下一次计划为执行后 24 小时；仅在本机守护程序运行期间生效 | `scheduled-backup.log`、`deploy/.runtime/backup-schedule.json` |
| 告警适配 | Sentry 原生 SDK 在内存 Transport 中验证脱敏；Healthchecks Ping 成功/失败调用约定通过 | `store/tests_operations.py`、测试日志 |
| Linux 配置 | 官方 Compose v5.7.1 `config` 通过；6 份 Shell 脚本语法通过；5 个基础镜像在官方仓库可用并固定摘要 | `scaffold.json`、`compose-cli.json` |
| 依赖兼容 | `pip check` 无依赖冲突；不是漏洞扫描结论 | 本次执行输出 |

原 `8001` 商城与演练环境使用不同数据库、媒体和任务进程。原商品、库存及订单数据的保留核对见 `original-preserved.json`。演练主库共 8 笔订单，恢复验收库共 9 笔；新增验收订单没有写回原 SQLite。

两处 PostgreSQL 兼容修复：发货订单行与通知的 `select_for_update(of=("self",))`，避免锁定可空外关联；库存仍由已有业务流程独立加锁。没有修改第三方安装包源文件。

## 部署检查的两条保留建议

`manage.py check --deploy --fail-level=ERROR` 无错误，仍有 **security.W005 / security.W021**：尚未启用域名下全部子域 HSTS 与浏览器预加载。本机没有真实域名，不提前作出永久域名级承诺。这不是“零警告生产检查”，日志完整保存在 `deploy-check.log`。

## 尚未通过、不能据此交付的部分

- 没有 Docker 引擎/可用 WSL：没有执行 Linux 容器构建、容器启动、挂载权限或 Linux 恢复脚本。
- 没有服务器和域名：没有公网 DNS、公开可信证书、ACME 续期、外网稳定性或主机开机恢复验收。
- 本地证书不在 Windows 信任库：浏览器默认不信任，日常预览继续使用原 `8001`。
- 没有远端 Sentry/Healthchecks 配置：未验证真实告警送达、收件人及告警响应。
- 备份保存在本机：没有异地灾备、存储故障后异地恢复、容量/保留期策略或恢复耗时承诺。
- PayPal、SMTP、承运商仍未配置远端凭据；本阶段没有远端付款、真实发货或正式税费验收。示例商品和演示税率仍在。
- 尚未做生产容量、并发/压力、故障期间支付并发回放或完整安全审计。

首次迁移、补充测试和 Windows 目录 ACL 恢复中发现的问题均已修正并重验；最终结果以本文件引用的完成报告为准。`https-persistence.json` 表示服务完整停止再启动的数据保留，不能替代真实操作系统重启证明。
