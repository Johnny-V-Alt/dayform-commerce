# PayPal 联调与离线 QA 使用说明

2026-11-25。按本轮确认，先完成代码与本地验收，暂不配置 PayPal 凭据、不启动公网隧道。

The local integration environment is ready. Remote PayPal transactions are not yet verified.

## 直接查看

| 环境 | 入口 | 数据与作用 |
|---|---|---|
| 原商城 | <http://127.0.0.1:8001/> | 原 SQLite、CNY、历史商品与订单，保留 |
| 新联调商城 | <http://127.0.0.1:8003/catalogue/> | 独立 PostgreSQL、USD 商品；目前没有任何付款或模拟交易 |
| 新联调后台 | <http://127.0.0.1:8003/dashboard/> | 可维护独立联调数据，等待以后连接 PayPal Sandbox |
| 离线 QA 只读后台 | <http://127.0.0.1:8004/dashboard/> | 展示已验证的订单、分包裹、退货、模拟退款与通知，不能修改业务数据 |

两个新后台的用户名均为 `stageadmin`，密码在 `deploy/.staging/admin-login.json`，与原商城密码不同。QA 库从联调库独立复制，因此初始管理员相同。页面明确标注 `OFFLINE QA (read-only)`；这里的付款结果是模拟的，不是 PayPal 交易。

联调商品为 `SANDBOX-MUG / USD 19.00`、`SANDBOX-NOTE / USD 9.00`，各 100 库存。配送费和税率均为示例。无沙盒凭据时 PayPal 按钮禁用；服务器拒绝伪造的支付提交和免付款下单，不会生成“已付款”订单。

## 启动、停止

在项目目录打开 PowerShell：

```powershell
.\start-paypal-staging.ps1
```

保持窗口运行；另一个窗口执行以下命令停止，或在启动窗口 Ctrl+C：

```powershell
.\stop-paypal-staging.ps1
```

停止保留数据库和媒体。脚本只管理新联调站的进程和数据库，不停止 `8001`、原部署演练的 `8443`/`55433`。本机联调库监听 `55434`；内部服务为 `8201`、`8202`、`8203`，QA 为 `8204`、`8205`。

状态命令（不显示密钥）：

```powershell
..\..\work\.venv\Scripts\python.exe deploy/staging.py status
```

Web、邮件、支付恢复、回调入口、反向代理、媒体以及 QA Web/媒体共 8 个子进程由启动器管理。退出的子进程会重启。此联调环境没有注册 Windows 开机自启动，也未纳入原演练环境的每日备份。

## 保存位置

项目根目录：`C:\Users\ASUS\Documents\Codex\2026-11-23\https-github-com-django-oscar-django\outputs\local-oscar-shop`。

| 内容 | 根目录下的位置 |
|---|---|
| 联调 Django 设置 | `shop/settings_paypal_staging.py` |
| 联调工具与启动器 | `deploy/staging*.py`、`deploy/prepare_staging.py` |
| PostgreSQL 文件 | `deploy/.staging/postgres-data/` |
| 联调业务库 | `dayform_stage`，普通应用角色 `dayform_stage_app` |
| 联调图片、邮件、静态文件 | `deploy/.staging/app-data/` |
| 联调配置/管理员登录 | `deploy/.staging/staging.env`、`admin-login.json` |
| 数据库管理凭据 | `deploy/.staging/database-admin.json`，不传给 Web 进程 |
| PayPal 配置 | `deploy/.staging/paypal.env`，当前为空 |
| 离线 QA 库和目录指针 | `deploy/.staging/latest-qa.json` |
| QA 文件、验收订单与媒体 | `deploy/.staging/qa/<数据库名>/` |
| 进程日志 | `deploy/.staging/logs/` |
| 本次验收 | `evidence/staging/` |

`.staging` 已排除 Git 和 Docker 构建。不要提交这些私有配置、凭据和数据文件。联调库与离线 QA 库为不同数据库，QA 模拟结果不会写回联调库或原 SQLite。

## 本地验证与重新生成 QA

初始空交易联调站可运行：

```powershell
..\..\work\.venv\Scripts\python.exe deploy/verify_staging.py
```

这用于当前无凭据、无交易的本地验收；日后创建真实沙盒订单后不应再用“空交易”断言验收。完整重启后加 `--compare` 可比对当前库存与已保存的初始记录。

离线 QA 实际执行 Oscar 下单、分包裹发货、签收、申请退货、分批验收、回补库存、模拟退款和原生邮件队列。外部 HTTP 在整个 QA 工作流中被显式封锁。当前库 `dayform_stage_qa_0c4d717e` 中的订单是 `100001`，两件 Notebook 的完整测试金额 USD 23.76，已退商品模拟退款 USD 19.44；剩余金额为示例配送及其税费，不是一次 PayPal 全额退款证明。

复查现有 QA：

```powershell
..\..\work\.venv\Scripts\python.exe deploy/qa_staging.py check
..\..\work\.venv\Scripts\python.exe deploy/verify_qa_ui.py
```

重新执行完整流程时，先停止联调站，再运行 `prepare_staging.py` 启动数据库，然后按顺序运行：

```powershell
..\..\work\.venv\Scripts\python.exe deploy/prepare_staging.py
..\..\work\.venv\Scripts\python.exe deploy/qa_staging.py prepare
..\..\work\.venv\Scripts\python.exe deploy/qa_staging.py seed
..\..\work\.venv\Scripts\python.exe deploy/qa_staging.py check
..\..\work\.venv\Scripts\python.exe deploy/qa_staging.py email
.\start-paypal-staging.ps1
```

每次 `prepare` 都创建新的 QA 数据库，不删除旧库。不要对同一个已完成的 QA 库重复 `seed`。先停止 Web 是为了避免 QA 只读界面在旧数据库上继续运行；重启后它选择最近的 QA 副本。当前 QA 界面禁用 PayPal 凭据，除后台登录/退出外拒绝所有修改请求。

## 以后连接真正的 PayPal Sandbox

1. 在 [PayPal Developer](https://developer.paypal.com/dashboard/applications/sandbox) 创建或选择 Sandbox 应用，准备测试商户与测试买家账户。
2. 在 `deploy/.staging/paypal.env` 填写 Sandbox Client ID、Secret。保持 `PAYPAL_ENVIRONMENT=sandbox`；填入 `live` 会被拒绝。不要发到聊天。
3. 停止并重新启动联调站，使 Web 和后台任务加载配置。执行 `python deploy/staging.py remote-check` 验证 OAuth；它不创建付款，认证成功不等于支付验收完成。无凭据返回非零状态并明确标记阻塞。
4. 从 `8003` 的页面下单，使用 PayPal 的测试买家批准支付，观察待支付→已付款。继续在后台手工发货、退货和退款，核对资金记录、库存、邮件及重复请求。
5. 支付通知还需要 PayPal 能连接的 HTTPS 地址。工具已安装并校验，需另开窗口显式执行：

```powershell
..\..\work\.venv\Scripts\python.exe deploy/staging.py tunnel
```

它只连接到 `127.0.0.1:8203`。该监听器允许 `GET /health/callback/` 和 `POST /payments/paypal/webhook/`；其他路径返回 404，不能访问商城或后台。它移除 Cookie/Authorization/外部 Host，继续调用已有 Django 通知验签逻辑。无合法验签结果不会把付款记为成功。

将工具显示的 HTTPS 域名加 `/payments/paypal/webhook/`，注册到同一个 Sandbox 应用；订阅事件和填写 `PAYPAL_WEBHOOK_ID` 参见 [PAYPAL_SETUP.md](PAYPAL_SETUP.md)，然后重启联调站。隧道每次启动地址可能改变，需要更新测试应用的回调配置；停止隧道窗口 Ctrl+C。它是临时开发入口，没有生产可用性保证。[Cloudflare 官方说明](https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/)

本轮遵照你的选择，**没有启动隧道、注册远端回调、调用 PayPal 或外发邮件**。API 凭据、买家批准和公网通知连接仍是后续远端验收的前置条件。

## 与生产环境的区别

`8003`/`8004` 是只监听本机的 HTTP 联调入口，使用独立 Cookie 名称，方便本地浏览和支付回跳。它们不是公网生产配置。`8444` 可做显式验证本地 CA 的 HTTPS 请求，未安装系统信任，不需忽略浏览器警告。生产 HTTPS、容器和公网验收仍按 [PRODUCTION_SETUP.md](PRODUCTION_SETUP.md) 另行实施。
