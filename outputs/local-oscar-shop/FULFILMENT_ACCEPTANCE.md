# 订单履约与售后验收

日期：2026-11-25（Asia/Shanghai）。环境：Windows、Python 3.11、Django 5.2、Oscar 4.2.1、SQLite。正常站点运行在 `http://127.0.0.1:8001/`，启动方式保持 README 中的 `start.cmd` / `stop.cmd`。

## 已通过的检查

| 验证层 | 结果 | 证据 |
|---|---|---|
| 完整自动测试 | **116 项通过**，含原有 86 项和本阶段新增 30 项 | `evidence/fulfilment/tests.log` |
| 正常数据库操作闭环 | **18 项通过**，实际保存订单、两个包裹、一个退货案件、两次验收入库；没有 PayPal 收款或退款 | `evidence/fulfilment/local-demo.json` |
| 隔离数据库退款闭环 | **20 项通过**，实际数据库和 Oscar 资金账本；PayPal 远端响应为模拟 | `evidence/fulfilment/qa-workflow.json` |
| 两个数据库各自的新进程复查 | 各 **2 项通过**，比对订单、包裹、事件、验收、库存、退款并渲染顾客页 | 上述两个 JSON 的 `restart_checks` |
| 原商城实际 HTTP 回归 | 重启前 **222 项**、重启后 **223 项**通过；多出一项为重启前后快照一致性比较 | `before-restart.json`、`after-restart.json` |
| 新功能 HTTP 和数据审计 | 重启前后均 **95 项通过**，结果逐项一致 | `runtime-before.json`、`runtime-after.json` |
| 数据库与环境 | SQLite integrity/foreign-key 检查通过；`makemigrations --check --dry-run` 无待生成迁移；`pip check` 无依赖冲突 | runtime 报告与本次命令输出 |
| 真实浏览器查看 | 后台列表、订单包裹明细、退货验收页、顾客物流页及展开历史均正常；重启后重新加载退货页无数据丢失 | `evidence/fulfilment/customer-tracking.jpg` |

以上检查有覆盖重叠，不将数量简单相加。请求提交经过启用 CSRF 的 Django 测试客户端，真实 ORM 和 SQLite；运行中的服务另外使用实际 HTTP 和浏览器验收。自动测试使用独立测试数据库与临时搜索/媒体目录。

### 库存、金额和操作保护

- 分包裹发货实际调用 Oscar 原生 allocation 检查、消耗和事件保存。多发、负数、外来订单行、付款未确认、审核中、待退款订单均受保护。
- 同一请求重复发货、验收入库、退货退款只执行一次；改用同一 ID 携带不同数据会拒绝。
- 只有已发、未被其他退货案件占用的数量可申请退货；必须批准后才能收货，不能超量收货。分批验收分别记录可销售和损坏数量。
- 签收所有包裹后订单才完成，异常或承运商退回状态不会自动增加库存。
- 退货按原订单成交价格和税费估值；商品现价变化不影响退款额度；跨案件的分币分配不会重复退款。修复了 SQLite Decimal SUM 多出精度位导致“精确输入退款额度仍被拒绝”的问题，并有回归测试。
- 退货金额不能超过已验收商品价值或订单剩余捕获金额；待确认退款占用额度。部分发货后全额退款只释放尚未发出的分配，已发数量不能自动入库。
- 原后台手工发货事件和直接“已发货/完成/关闭”状态不能绕过新流程；已有包裹的订单不能直接取消或手改订单行状态/收货地址。
- 员工发货、审批、收货和退款分别校验权限；顾客只能访问自己的订单或持有正确原生签名链接的订单。无效链接、跨订单退货 ID、无 CSRF 的 POST 被拒绝。
- EasyPost 缺失配置、跟踪号/承运商不匹配、过期更新及重复查询均经过本地测试；官方 SDK 对象与序列化方法直接参与测试。

## 正常数据库中的演示结果

订单 **100009 / CNY 120.96**：`DEMO-NOTE` 数量 2，分两个包裹，各 1 件。两个包裹都标记签收后订单为 Complete。顾客申请退回 2 件，后台批准，登记退件跟踪号，分两次各验收并回补可售库存 1 件，然后关闭案件。

当前正常数据库中新增 1 张订单、2 个包裹、1 个退货案件、2 条验收单。原有 5 张订单、6 条订单行/成交价格记录、8 个商品、8 张商品图片、4 个分类、7 个 SKU 库存、配送与税费规则均逐行与升级前备份一致。演示 SKU 发出 2 件、收回 2 件，最终物理库存和已分配库存与操作前完全相同。

普通数据库中 PayPalPayment 和 PayPalRefund 都是 **0 条**，没有把模拟付款当成真实收款。另一个隔离 QA 数据库里，同样的流程通过模拟 PayPal 响应退回 **CNY 84.24 商品及商品税费**，保留运费不退；重复提交仅产生一次 SDK 边界调用和一笔账本退款。

## 实际停止和重启

执行项目 `stop.ps1` 后检查了 Windows 真实进程及监听端口：本商城服务器/worker 剩余进程为 **0**，8001 监听为 **0**。随后用 `start.ps1` 启动新的服务器和 PayPal worker，再做全部 HTTP 回归、两个数据库新进程读取及浏览器重新加载。数据比较通过，当前商城保持运行。

## 尚未通过远端验收的项目

| 项目 | 原因与当前行为 |
|---|---|
| 真实 PayPal 沙盒收款和退货退款 | 用户尚未配置 Sandbox 应用凭据；本地退款测试模拟外部响应。未发起真实交易。 |
| 真实物流数据查询 | 未配置 EasyPost API key 或真实已有 tracker。手工物流可操作，SDK 调用契约已测试；没有远端包裹查询结果。 |
| 承运商面单、运费购买、自动揽件 | 本阶段没有实现。当前装箱单为内部可打印页面，不是承运商面单。 |
| 自动物流轮询、换货补发、正式退货政策及邮件通知 | 本阶段未实现；可手工更新或执行已有 tracker 查询命令。 |
| 生产运营验收 | 当前仍为本地演示费率/税率、SQLite 和开发服务器；没有宣称可直接对外营业。 |

没有遗留的本地测试失败。真正支付和物流服务的凭据/账户配置是远端验收所需的外部条件。

## 再次复核

在项目根目录运行，所有证据路径均在本项目内：

```powershell
& ../../work/.venv/Scripts/python.exe -X utf8 manage.py test store --noinput
& ../../work/.venv/Scripts/python.exe -X utf8 verify_fulfilment.py check --report evidence/fulfilment/local-demo.json
& ../../work/.venv/Scripts/python.exe -X utf8 verify_fulfilment.py check --database data/qa-fulfilment-20261125-final.sqlite3 --report evidence/fulfilment/qa-workflow.json
& ../../work/.venv/Scripts/python.exe -X utf8 verify_fulfilment_runtime.py --report evidence/fulfilment/runtime-recheck.json
```

快照检查针对本次保存的演示数据；之后有意修改这些订单、商品或库存时，旧基线不再代表新的业务状态。不要重复执行演示创建脚本来代替只读复核。
