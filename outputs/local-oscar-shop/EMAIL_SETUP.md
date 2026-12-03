# 交易邮件与通知

2026-11-25（Asia/Shanghai）。使用 Oscar 4.2.1 原生模板和邮件分发器、django-post_office 3.12.0 原生队列/重试/日志、Mailpit 1.34.0 本机收件箱。当前为 **local 模式，不投递到互联网邮箱**。

## 打开和日常使用

- [邮件通知后台](http://127.0.0.1:8001/dashboard/notifications/)：按订单查询通知、纯文本/HTML 预览、原生投递日志、失败重试。沿用 `localadmin` 登录，初始密码在 `data/local-admin.json`。
- [Mailpit 本地收件箱](http://127.0.0.1:8025/)：查看真正通过 SMTP 收到的 MIME、HTML 和纯文本。仅监听本机，不需要另一个登录账号。
- Oscar 原来的“内容 → 邮件模板”继续使用。首次渲染一种通知时会建立相应 CommunicationEventType；已保存的数据库模板优先于文件。已经排队的内容保持原样，修改模板影响后续消息。
- 继续双击 `start.cmd` 启动、`stop.cmd` 停止。脚本会管理商城、原 PayPal worker、新邮件 worker 和 Mailpit；启动失败请看终端及 `logs/`。

## 当前自动通知

| 业务事件 | 通知内容与条件 |
|---|---|
| ORDER_PLACED | 创建订单后确认商品、金额和私密查询入口。待付款时明确说明不是付款凭证。 |
| PAYMENT_RECEIVED | 仅在 PayPal 捕获结果已核验并写入账本后通知。异常迟到付款明确说明需人工审核。 |
| ORDER_DISPATCHED | 每个实际保存的包裹一封，列出该包裹的 SKU、数量、承运商和跟踪号。 |
| RETURN_REQUESTED | 顾客提交退货后的确认，提醒获批前不要寄件。 |
| RETURN_APPROVED / RETURN_REJECTED | 审批结果、门店填写的退货说明/地址或拒绝原因。 |
| RETURN_RECEIVED | 每次分批验收的实际收货和可售回补数量，明确收货不等于退款。 |
| REFUND_COMPLETED | 仅在退款确认并写入原生账本后通知实际金额及退款引用。 |

现有历史订单不会自动补发。通知随业务事务一起保存；事务回滚时通知也回滚。后台发送进程先用 Oscar 渲染，再由 Post Office 保存和发送，不在下单请求中建立 SMTP 连接。

## 队列、重试和权限

邮件 worker 默认每 5 秒处理一次，原生发送器使用单进程/单线程，适应当前 Windows + SQLite。SMTP 失败默认最多自动重试 4 次，间隔 15 秒。模板渲染失败单独记录，最多自动尝试 5 次。最终失败后，可在通知详情点击“Retry only if failed”。已排队或已成功的邮件不会通过该按钮重复创建。

员工查看需要 `store.view_ordernotification`，手动重试另需 `store.retry_ordernotification`。超级管理员已有权限。所有重试用 CSRF POST，GET 不发送邮件。顾客不能进入这些后台页面。

业务事件键在数据库中唯一。每条原生邮件保持同一个 Message-ID；Windows 额外 OS 锁防止两个项目发送进程同时工作。不要绕过项目 worker 直接并行调用原生 `send_queued_mail`。手工执行一次请使用：

```powershell
& ../../work/.venv/Scripts/python.exe -X utf8 manage.py run_email_worker --once
```

`Captured locally` 表示 Mailpit 接收成功；`Accepted by SMTP` 表示外部 SMTP 接收成功，不能当作顾客收件箱已收到。普通 SMTP 在“对方已接收但本机未保存成功状态”时不能保证绝对只投递一次。业务重复事件已去重；正式投递状态、退信等仍需邮件服务商回调，目前未接入 Anymail。

## 本机配置与正式邮箱

配置文件已经建立：`data/email.env`，示例为 `email.env.example`，被 `data/` 的忽略规则排除。默认 local 模式无须密钥。

正式 SMTP 可在该文件配置模式 `smtp`、服务商主机/端口、用户名/密码、真实发件地址及 HTTPS 商城域名，TLS 与 SSL 二选一，然后重启。程序会拒绝缺少凭据、没有加密、仍用示例发件地址等配置。沙盒/演示订单仍固定使用 local。

每条已入队邮件保存其传输方式；切换配置不会将历史 local 邮件送往外网。启动脚本为 Mailpit 清除继承的 `MP_*` 配置并显式绑定 loopback，当前没有启用转发、relay 或真实外发。

尚未配置正式邮箱服务，也未验证外部投递、发件域认证或真实收件箱展示。用户选定服务商并配置后，才进行该部分联调；当前不要据本地收件结果宣称正式投递已验收。

## 数据和代码

- `data/db.sqlite3`：正常商城订单、业务通知、Post Office 队列和日志。
- `data/mailpit.sqlite3`：Mailpit 持久化收件箱，运行时还可能有 WAL/SHM 文件。需要复制备份时先停止服务，再备份完整 `data/`。
- `data/backups/before-email.sqlite3`：此次升级前的正常数据库备份，含原有 6 张订单。
- `data/qa-email-20261125.sqlite3`：隔离的 PayPal 模拟流程和邮件重试验收库，不能替换正常库。
- `store/notifications.py`、`email_backend.py`、`email_worker.py`：业务连接、薄适配和 Windows 进程锁。发送和重试主体仍在原生包内。
- `templates/oscar/communication/emails/`：复制覆盖的 5 个 Oscar 模板；新业务内容在 `templates/store/emails/`。
- `logs/email-worker-error.log`：原生 Post Office 发送日志，INFO 也可能写入这个文件，不能仅凭文件名判断错误；后台记录显示每封邮件的真实结果。
- `../../work/tools/mailpit/mailpit.exe`：已校验官方发行包，安装记录在同目录 `install.json`。新环境的 `setup.ps1` 会在缺失时调用 `install_mail_dependencies.py`。

验收、复用数量和边界分别见 [EMAIL_ACCEPTANCE.md](EMAIL_ACCEPTANCE.md)、[EMAIL_REUSE.md](EMAIL_REUSE.md)。
