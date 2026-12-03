# PayPal 联调阶段本地验收

2026-11-25。按用户本轮确认暂不配置凭据，远端 PayPal 交易未验收。

Local tests passed. Provider responses in the QA database are simulated.

| 实际验证 | 结果 | 证据 |
|---|---|---|
| 全套业务回归 | SQLite 150 项、PostgreSQL 150 项全部通过；新增 7 项支付必选/回调限制测试 | `evidence/staging/sqlite-tests.log`、`postgres-tests.log` |
| 新联调站 | 36 项 HTTP/HTTPS、USD 商品/配送/税费、购物车、管理后台及回调入口限制通过 | `local.json` |
| 无凭据保护 | PayPal 按钮禁用，伪造免付款/PayPal 提交不生成订单、不占库存 | `local.json`、`store/tests_staging.py` |
| 完整停机与重启 | 所有本机联调监听释放；重启后 37 项检查通过，库存完全一致 | `stopped.json`、`after-restart.json` |
| 进程故障恢复 | 主动结束联调 Web 子进程，约 5.62 秒恢复 HTTPS 就绪 | `process-recovery.json` |
| PostgreSQL QA 工作流 | 下单、模拟确认付款、两次分包发货/签收、退货申请/审批、分批验收与回补、模拟退款等 20 项通过 | `qa-workflow.json` |
| QA 持久化 | 新进程及数据库完整重启后，订单/包裹/退货/库存/退款逐项一致，另 2 项检查通过 | `qa-workflow.json` 的 `restart_checks` |
| 邮件队列 | 原生 Oscar → Post Office 渲染/队列/投递，9 封写入本机文件，没有 SMTP | `qa-email.json` |
| 只读 QA 后台 | 实际登录并查看订单/支付/履约/通知；业务 POST 被拒绝、外部支付凭据为空，共 13 项通过 | `qa-ui.json` |
| 回调工具 | cloudflared 2026.11.2 官方发布者 SHA256 一致，版本命令成功；没有启动公网隧道 | `cloudflared.json` |
| 原商城保护 | 原 627 条业务记录与之前快照一致，6 个原站 HTTP 路由可访问 | `evidence/production/original-preserved.json` |
| 生产配置修正 | 结算模式从无效的 `paypal` 改为支持的 `live`，官方 Compose 含 tools 配置校验通过 | `deploy/production.env.example`、`compose.yml` |

真实联调库 `dayform_stage` 初始仅含 2 个 USD 商品和独立管理员，当前付款、退款、通知回调交易记录均为 0。模拟记录只存在 `dayform_stage_qa_0c4d717e`，只读界面位于 `8004`；没有把模拟付款伪装成联调站付款。

离线 QA 订单 `100001`：USD 23.76，2 件 `SANDBOX-NOTE`；2 个包裹，1 个退货案件，2 次验收，模拟退款 USD 19.44。退款已落入原生账簿，但外部结果由测试夹具模拟；这不是 PayPal 退款成功证明。PayPal 全额退款、未付款超时、重复回调、关闭浏览器后的恢复等边界由现有全套自动测试覆盖，仍未做远端沙盒验收。

复用的 Oscar EventHandler 原生方法有 9 个，工作流共调用 44 次，详见 [STAGING_REUSE.md](STAGING_REUSE.md)。没有修改第三方安装包源码。

完整回归中发现并修复了页脚币种上下文缺省时的模板异常，随后两种数据库完整回归均通过。页面币种已改为从配置读取，浏览器实际确认联调站 USD 与原站 CNY 分开显示。

尚未完成：PayPal OAuth 远端认证、买家批准、远端捕获/退款、PayPal 发出的通知及验签、临时隧道真实连接。原因是用户明确选择本轮不配置凭据、先完成本地验收；未进行任何远端 PayPal API 请求。SMTP、承运商、正式运费/税费和生产上线仍不属于本轮完成范围。
