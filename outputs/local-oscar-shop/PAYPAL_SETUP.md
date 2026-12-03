# PayPal 本地开发与配置

更新：2026-11-25（Asia/Shanghai）。默认 Sandbox，不使用真实资金。

代码已实现；此电脑尚未配置 PayPal Sandbox 应用凭据，未完成 PayPal 远端端到端验收。普通商户登录账户不等于 Developer Sandbox 应用。没有凭据时 PayPal 按钮禁用，伪造提交也不能创建支付订单；原本地无付款测试下单保留。

## 配置与启动

1. 账户持有人在 [PayPal Developer](https://developer.paypal.com/dashboard/applications/sandbox) 选择 Sandbox 应用，准备独立的测试商户和测试买家账户。
2. 在本机 `data/paypal.env` 填写沙盒 `PAYPAL_CLIENT_ID`、`PAYPAL_CLIENT_SECRET`。不要把密钥发到聊天或提交 Git；`data/` 已忽略。显式的操作系统环境变量优先。
3. 保持 `PAYPAL_ENVIRONMENT=sandbox`。可填写 `PAYPAL_MERCHANT_ID`，服务端会进一步核对收款商户。`PAYPAL_BASE_URL` 默认 `http://127.0.0.1:8001`，供浏览器返回。
4. 运行 `stop.cmd`，再运行 `start.cmd`。启动脚本同时运行支付恢复任务，每 30 秒查询未完成支付和退款、处理超时订单；停止商城时一并停止。没有待处理记录时不请求 PayPal。

从工作目录的 PowerShell 检查配置（不输出密钥）：

```powershell
.\work\.venv\Scripts\python.exe .\outputs\local-oscar-shop\manage.py check_paypal
.\work\.venv\Scripts\python.exe .\outputs\local-oscar-shop\manage.py check_paypal --remote
```

`--remote` 只检查 OAuth 认证，不创建付款；认证成功不代表支付流程已验收。任务输出位于 `logs/paypal-worker.log` 和 `logs/paypal-worker-error.log`。

## 通知与本地恢复

公网 HTTPS 通知地址应为 `https://你的域名/payments/paypal/webhook/`，在同一 PayPal 应用注册后填写 `PAYPAL_WEBHOOK_ID`。PayPal 无法访问电脑的 `127.0.0.1`；本轮没有部署网站或开通公网隧道。

订阅 `CHECKOUT.ORDER.APPROVED`、`PAYMENT.CAPTURE.COMPLETED`、`PAYMENT.CAPTURE.PENDING`、`PAYMENT.CAPTURE.DENIED`、`PAYMENT.CAPTURE.REFUNDED`、`PAYMENT.CAPTURE.REVERSED`。通知经过 [PayPal 官方验签接口](https://developer.paypal.com/api/webhooks/v1)；没有 webhook ID 时拒绝通知。当前 SDK 没有 Webhooks v1 控制器，这个固定官方 URL 的请求复用 SDK OAuth，并通过 requests 发出。

没有公网通知时，本地恢复任务可主动查询并捕获买家已批准的订单，顾客关闭浏览器也不依赖其会话继续完成。测试时必须让服务和恢复任务保持运行；关闭期间不能实时更新，重启后继续对账。

## 币种与页面操作

正常商城原有商品、配送和税费仍为 CNY，历史订单不变；独立 QA 数据库使用 USD。PayPal CNY、MYR 等有商户所在地限制，联调前要确认账户支持的币种。若使用 USD，应同时修改示例商品 StockRecord、配送和税费币种，不能只改支付请求。接口不会静默换币或接受前端自报金额。[官方币种说明](https://developer.paypal.com/api/codes/currency/)

顾客流程：商品 → 购物车 → 国际地址 → 配送 → Review → Continue to PayPal sandbox。先保存 Oscar 待支付订单和库存占用，再跳转 PayPal 批准。服务端确认捕获结果、金额、币种、订单引用和已配置的商户后记录付款；浏览器返回 URL 本身不证明付款成功。

后台：[PayPal payments](http://127.0.0.1:8001/dashboard/payments/paypal/)，沿用现有管理员账户，可对账、取消未付款订单和申请部分/全额退款。查看需要 `store.view_paypalpayment`，对账/取消需要 `store.change_paypalpayment`，退款需要 `store.refund_paypalpayment`；超级管理员具备全部权限。

2026-11-25 增加了与订单履约和退货案件的连接：已发商品通过 [Fulfilment & returns](http://127.0.0.1:8001/dashboard/fulfilment/) 实际验收后，可按案件中的成交商品价值申请退款。收货、库存回补和资金退款分别记录；部分发货后全额退款仅释放未发部分的库存分配。使用与验证范围见 [FULFILMENT_SETUP.md](FULFILMENT_SETUP.md)。

## 一致性与已知边界

- 支付来源、交易流水、支付事件和库存分配继续使用 Oscar 原生代码。创建、捕获和退款请求的 UUID 会先落库，并作为 `PayPal-Request-Id` 复用。重复提交、重复通知和多次确认不会再次记录同一扣款。
- 网络超时不能证明扣款失败。处理中、PayPal 审核中或结果不明时保留库存继续对账。超出安全重试窗口后要求人工检查。
- 未付款取消和超时释放库存一次；已扣款订单需要退款。晚到扣款若对应已取消且库存已释放的订单，会记录到账并进入人工审核，不能直接发货。
- 退款先预留可退额度；确认成功才更新原生已退款金额。重复表单复用原 UUID。部分、处理中和不确定退款都不能导致后续超退。
- 未发货的全额退款释放剩余库存；有发货事件的订单不自动重新入库，实物退货另行处理。
- 未付款、异常或已全额退款订单不能经后台状态/商品行/发货事件绕过付款。手工支付事件不能代替实际支付接口。PayPal 订单地址固定为确认报价中的地址；变更需取消/退款后重建。
- 在 PayPal 网站直接操作的外部退款或冲正会提示人工对账审核，不猜测它与本地退款申请的关系。
- 邮件仍使用原本机文件邮箱，本阶段未新增支付通知邮件。尚未进行真实收退款、PayPal 远端沙盒交易或生产并发压力测试。

## 保存位置与验证

- 日常数据：`data/db.sqlite3`（支付、退款、通知记录与 Oscar 订单/库存）；迁移前备份：`data/backups/before-paypal.sqlite3`。
- 独立 QA 数据：`data/qa-paypal-20261125-final.sqlite3`，外部 API 响应为模拟，不是 PayPal 真实沙盒交易，不参与日常服务。
- `evidence/paypal/tests.log`：自动测试；`file-database.json`：独立文件数据库与新进程读取对比；`before-restart.json`、`after-restart.json`：正常商城重启检查。

```powershell
.\work\.venv\Scripts\python.exe .\outputs\local-oscar-shop\manage.py test store --noinput
```

生产上线另需正式商户参数、真实运费税费、HTTPS、生产数据库和受监督的恢复任务。本阶段不把本地验证等同于正式收款已就绪。
