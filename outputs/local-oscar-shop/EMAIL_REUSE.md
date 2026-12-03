# 邮件阶段开源复用清单

日期：2026-11-25。**3 个项目实际参与运行，其中新引入 2 个；直接复制覆盖 5 个 Oscar 模板文件。没有修改第三方安装包源码。**

| 项目 | 实际复用 | 本项目适配位置 |
|---|---|---|
| [django-oscar/django-oscar](https://github.com/django-oscar/django-oscar) 4.2.1 | Dispatcher、OrderDispatcher、CommunicationEventType 模板解析、CommunicationEvent 记录、原生邮件模板管理界面与 5 个模板 | `store/checkout_order.py`、`notifications.py`、`templates/oscar/communication/emails/` |
| [ui/django-post_office](https://github.com/ui/django-post_office) 3.12.0 | 原生 EmailBackend、Email/Log 模型、MIME/附件提取、14 个数据库迁移、send_queued_mail 命令、批次发送、失败状态、重试次数和重试时间、稳定 Message-ID | `store/email_backend.py` 薄子类、`email_worker.py` 调用原命令 |
| [axllent/mailpit](https://github.com/axllent/mailpit) 1.34.0 | 官方 Windows 编译程序的完整 SMTP 接收、Web UI、API 和持久化数据库功能 | 启动/停止脚本、本机 SMTP 适配、验收脚本 |

Mailpit 使用官方发行程序，没有把 Go 源码粘贴到 Django。已验证的 ZIP SHA-256：`8f080d41374bf22686606374a0a483c8563c1bf29ae078179792392ff8c911d7`，对应[官方 v1.34.0 资产页](https://github.com/axllent/mailpit/releases/expanded_assets/v1.34.0)。

## 直接复制的源码文件

来自本机锁定版本 Oscar 4.2.1 的 `oscar/templates/oscar/communication/emails/`：

1. `base.html`：保留原生邮件布局、CSS 和内容区，增加品牌及本地测试提示。
2. `base.txt`：原生纯文本基础模板。
3. `commtype_order_placed_body.html`：保留原生订单行、价格、运费、地址结构；调整付款状态说明及私密查询入口。
4. `commtype_order_placed_body.txt`：对应纯文本版本。
5. `commtype_order_placed_subject.txt`：适配带订单号的主题和测试前缀。

这 5 个文件经逐行比对，保留 **323 行非空原文**。这是文件级匹配统计，不含空行，也不代表整个功能的代码占比。原包路径、文件哈希及逐文件统计在 `evidence/email/reuse.json`。

原生库的完整代码通过依赖直接运行，不计入上述复制行数。隔离验收实际跟踪到了 Oscar `get_messages` 9 次、`dispatch_order_messages` 9 次、Post Office `EmailBackend.send_messages` 9 次和 `send_queued` 1 次；发送失败处理与恢复均执行原生库。见 `evidence/email/qa-mail.json`。

## 本项目新增代码

- 将订单、已确认付款、分包裹发货、退货审批/验收及已确认退款连接到持久化业务 outbox，并设置唯一事件键。
- 固定入队时的收件地址与 local/smtp 传输方式，避免配置或账户邮箱变化重定向旧通知。
- 原生 Oscar 已渲染的文本经过 Post Office 时用 verbatim 保留，避免顾客输入被二次当作 Django 模板执行；HTML 继续使用原生转义。
- 增加 Windows OS 进程锁。上游文件锁在 Windows 上使用各 PID 的文件，项目锁保护两个 worker/手工执行之间的互斥。
- 增加 Oscar 风格的队列后台、权限、失败重试按钮和 worker 心跳显示，读取原生 Email/Log，未另写一套投递重试算法。

Anymail 此次未安装：目前没有确定正式邮箱服务商，已有 Django SMTP 可完成本地与可配置 SMTP 链路。django-mailer、Celery、Redis 未加入依赖，也不计入复用数量。

## 授权

Oscar 为 BSD-3-Clause，Post Office 和 Mailpit 为 MIT。完整副本分别保存在 `licenses/django-oscar-4.2.1.txt`、`licenses/django-post_office-3.12.0.txt`、`licenses/Mailpit-1.34.0.txt`。参见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。
