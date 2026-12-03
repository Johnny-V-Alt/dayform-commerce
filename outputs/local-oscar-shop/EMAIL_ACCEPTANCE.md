# 交易邮件验收

2026-11-25（Asia/Shanghai）。当前商城和本地邮件收件箱保持运行。操作见 [EMAIL_SETUP.md](EMAIL_SETUP.md)，实际复用数量见 [EMAIL_REUSE.md](EMAIL_REUSE.md)。

## 验证结果

| 层次 | 结果 | 证据 |
|---|---|---|
| 全套自动测试 | **138 项通过**：原有 116 项和邮件阶段新增 22 项 | `evidence/email/tests.log` |
| 正常数据库业务流程 | 新建本地演示订单 **100010**；两包裹、退货申请、审批、两次验收回补库存，18 项业务检查通过；产生 **7 封**通知 | `local-workflow.json` |
| 正常数据库实际邮件 | 7 封经真正 SMTP 连接被 Mailpit 接收，HTML/纯文本、私密链接、记录和原始业务数据检查：重启前 **89 项**、重启后 **90 项**通过 | `local-mail.json` |
| 隔离付款退款流程 | 数据库中的真实订单/事件/账本，PayPal 响应明确模拟；20 项业务检查通过，产生 **9 封**通知 | `qa-workflow.json` |
| 真实 SMTP 故障与恢复 | 9 封均在本机不可用端口连接失败；原生队列保留失败日志并安排重试。新进程恢复到 Mailpit 后，9 封全部收到，保留原队列行与 Message-ID | `qa-mail.json`、`qa-smtp-failure.log`、`qa-smtp-recovery.log` |
| 隔离邮件重启复查 | **22 项通过**，内容哈希、Message-ID、状态、重试次数、两次日志及 Mailpit 收件均保留 | `qa-mail.json` 的 `restart_checks` |
| 待发消息跨重启恢复 | 创建一条未来计划的合成本地消息；停止全部服务后新进程确认仍待发；设为到期，再启动后只收到一次，**3 项通过** | `pending-restart.json` |
| 原商城 HTTP 回归 | 重启前 **222 项**、重启后 **223 项**通过，原购物车、商品、报价与订单快照一致 | `before-restart.json`、`after-restart.json` |
| 原履约功能 HTTP 回归 | **95 项通过**，现注册路由 **194 条** | `fulfilment-after.json` |

表中证据除完整路径外均位于 `evidence/email/`。不同层次有重叠，不将检查数简单加总。Mailpit 共保存 **17 封**本次测试邮件：正常业务 7 封、隔离业务 9 封、重启探针 1 封。

两套数据库基于同一份初始快照，因此都生成了单号 100010；两套流程各有自己的通知 UUID 和 Message-ID，不代表一个业务事件被重复发送。付款/退款邮件来自隔离库，普通库无模拟 PayPal 收款或退款。隔离邮件的链接使用测试商城域名；查看退款数据应以隔离 QA 报告为准。

## 自动测试覆盖

实际覆盖：原生 checkout 确认通知；待付款不产生付款凭证；重复捕获/退款/发货去重；分包裹数量；退货申请/审批/拒绝/验收；待退款不提前通知；事务回滚；原生模板和后台覆盖；模板错误保留并重试；缺少收件邮箱不破坏订单；收件地址和测试传输方式固定；原生 SMTP 重试、时间计划、上限和日志；手动重试权限及 CSRF；成功消息不能重发；顾客 HTML 安全转义和二次模板保护；标准 Django 邮件/附件队列；重叠发送进程锁；外部 SMTP 配置门槛；清理原队列后不重建已发送通知。

初次测试发现了“无顾客账号且邮箱为空”时的异常，已修复并通过最终全套测试。故障测试中的 TimeoutError / OSError 日志为主动制造，最终结果以测试尾部 `OK` 和恢复记录为准。

## 实际停止与重启

使用项目 `stop.ps1` 停止商城、PayPal worker、邮件 worker 和 Mailpit。检查真实 Windows 进程与 8001/8025/1025 端口：剩余所属进程 **0**，监听 **0**，见 `stopped-processes.json`。之后用更新后的 `start.ps1` 启动，检查待发恢复、16 封业务邮件、数据库记录及全部 HTTP 回归。Mailpit 采用磁盘 SQLite，收件内容在重启后仍存在。

升级前已有的 **6 张订单**、商品、价格、SKU 库存、上阶段包裹/退货/验收数量事件均逐行与 `data/backups/before-email.sqlite3` 比对一致。此次正常演示新增一张无付款订单，发出 2 件、实际验收回补 2 件，库存回到原值。没有重置目录或改动原管理员密码。

`makemigrations --check --dry-run` 无待生成迁移，`pip check` 无依赖冲突，SQLite integrity/foreign-key 检查通过。

## 网页验收与边界

实际浏览器已打开通知后台、Mailpit 邮件详情、付款/退款内容及正常包裹纯文本。HTML 和纯文本 MIME 均经实际收件 API 核对；没有做 Gmail/Outlook 等真实客户端的展示兼容验收。截图：`dashboard.jpg`、`mailpit-received.jpg`。

正式外部 SMTP 未配置，也未验证真实邮箱投递、发件域认证、退信回调。真实 PayPal 沙盒资金交易和物流远端服务仍沿用前阶段的未配置边界。当前完成的是本地交易邮件闭环，不宣称跨境独立站已经完成生产上线验收。

## 只读复核

商城和 Mailpit 启动后，在项目根目录执行：

```powershell
& ../../work/.venv/Scripts/python.exe -X utf8 verify_email.py check --workflow evidence/email/local-workflow.json --report evidence/email/local-mail.json
& ../../work/.venv/Scripts/python.exe -X utf8 verify_email.py check --database data/qa-email-20261125.sqlite3 --workflow evidence/email/qa-workflow.json --report evidence/email/qa-mail.json
& ../../work/.venv/Scripts/python.exe -X utf8 manage.py test store --noinput
```

不要重复创建演示订单或重复执行故障注入来代替复核。之后主动修改了订单、库存或清理收件箱时，原快照不再代表新的业务状态。
