# 本阶段具体复用了多少

本轮重点沿用 **7 个已有主要项目/组件，新增 1 个官方工具**；其余底层依赖继续使用原环境。没有为增加数量再复制一套支付或订单实现。

| 项目/组件 | 本轮复用内容 | 实际验证 |
|---|---|---|
| Django Oscar 4.2.1 | 原生商品/库存 ORM、购物车、订单、付款账簿、EventHandler 发货/库存事件和后台 | PostgreSQL 实际执行；9 个原生处理器方法调用 44 次 |
| PayPal Server SDK 2.4.0 | 已有 `PayPalGateway` 原生客户端、订单模型、OAuth、创建/查询/捕获、退款/查询退款接口 | 现有官方模型和请求适配保留，自动测试通过；远端 API 未调用 |
| django-post_office 3.12.0 | 原生 Email/Log、队列、渲染与投递 | 9 封 QA 交易通知投递到本机文件 |
| PostgreSQL 17.12 | 原生集群初始化、普通角色、真实数据库、`pg_dump`/`pg_restore` QA 副本 | 独立集群、独立 QA、完整停机重启通过 |
| Waitress 3.0.2 | 原生 WSGI、线程、请求体限制、代理头清理 | 联调 Web、只读 QA Web 和回调入口实际运行 |
| Traefik 3.8.0 | 原生主机/路径路由和本地 TLS | `8003`/`8444`/`8004` 实际运行 |
| NGINX 1.30.8 | 原生媒体文件服务 | 联调与 QA 分开媒体目录，实际返回商品图片 |
| cloudflared 2026.11.2（新增） | 官方 Quick Tunnel 程序，给以后 PayPal 回调提供临时 HTTPS 入口 | 下载、发布者 SHA256、版本检查通过；隧道未启动 |

新增下载的可执行工具 **1 个**；新增复制的上游功能源码文件 **0 个**。这是直接调用成熟项目的原生实现，不等于没有代码复用。新保留的上游许可证文件为 `licenses/cloudflared-2026.11.2.txt`（Apache-2.0），不算功能源码。发布来源与校验值记录在 `evidence/staging/cloudflared.json`，对应 [官方发布](https://github.com/cloudflare/cloudflared/releases/tag/2026.11.2)。

项目内进一步直接复用：

- `serve_rehearsal.py`、`run_worker.py` 两个现成运行入口。
- `verify_fulfilment.py` 现有完整工作流，增加受保护的 PostgreSQL QA 参数和 SKU/Cookie 适配；默认原 SQLite 行为保留。
- `verify_lifecycle.py` 现有故障验收脚本，只增加选择联调环境的参数。
- 已有证书生成、Traefik/NGINX 配置生成、原生工具定位、进程所有权检查和子进程停止函数。

9 个实际执行的 Oscar 原生方法及次数：

| 方法 | 次数 |
|---|---:|
| `are_stock_allocations_available` | 2 |
| `calculate_payment_event_subtotal` | 3 |
| `consume_stock_allocations` | 2 |
| `create_note` | 10 |
| `create_shipping_event` | 6 |
| `handle_order_status_change` | 3 |
| `handle_shipping_event` | 6 |
| `have_lines_passed_shipping_event` | 4 |
| `validate_shipping_event` | 8 |

上述次数由原验收脚本包装计数；包装随后调用原方法，没有用替身替换订单/库存处理器。PayPal 远端响应在离线 QA 中明确模拟，外部 HTTP 整体封锁；这两个范围分开统计。

自写部分是隔离配置、工具编排、测试入口限制、只读 QA 限制、验收脚本与文档。没有添加新的支付引擎、库存引擎或邮件引擎，没有捏造一个“源码复制百分比”。
