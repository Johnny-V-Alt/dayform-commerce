# 发货与售后使用说明

2026-11-25（Asia/Shanghai）。本阶段接通实际 SQLite 订单、包裹、物流记录、退货验收、库存和 PayPal 退款记录。默认本地演示模式，没有真实包裹或资金操作。开源复用数量见 [FULFILMENT_REUSE.md](FULFILMENT_REUSE.md)，测试证据见 [FULFILMENT_ACCEPTANCE.md](FULFILMENT_ACCEPTANCE.md)。

## 入口和登录

- 后台：[Fulfilment & returns](http://127.0.0.1:8001/dashboard/fulfilment/)。也可从原订单详情顶部进入。
- 已完成的演示订单：[100009](http://127.0.0.1:8001/dashboard/fulfilment/orders/100009/)。两件 Notebook 分两个包裹发出，分别签收；顾客申请退货，后台批准后分两次验收入库，案件关闭。
- 演示退货：[查看验收历史](http://127.0.0.1:8001/dashboard/fulfilment/returns/d2748440-13d5-4358-b87a-989d334866f7/)。普通数据库未创建任何模拟 PayPal 收款或退款。
- 用户名 `localadmin`，初始密码仍在本机 `data/local-admin.json`。没有改动现有登录凭据。
- 顾客可以从自己的订单详情、匿名订单详情或 PayPal 订单页进入物流与退货页面。后台订单页也有该订单的私密顾客链接；拥有链接的人可访问该订单，应仅交给对应顾客。

## 日常操作

1. 在订单履约页面核对 SKU、已发数量和剩余数量，按实际交给承运商的包裹填写本次发货数量、承运商和跟踪号。每次提交对应一个包裹，支持分批发货。付款未确认、待退款或风险审核中的 PayPal 订单禁止发货。
2. 发货会调用 Oscar 原生库存分配消耗方法，同时记录原生 ShippingEvent/Quantity。重复提交相同请求不会重复扣库存。后台提供按该包裹数量生成的可打印拣货/装箱单，可用浏览器打印或另存为 PDF；这不是承运商面单。
3. 打开包裹，记录运输中、派送中、签收、异常或退回。顾客可查看历史；支持的承运商还可跳转其官方查询站点。所有包裹签收后订单才完成。异常或退回状态不会自动增加库存。
4. 顾客选择已发、尚未申请过退货的商品数量并说明原因。后台批准时必须填写退货说明和实际退货地址，或拒绝并说明原因。顾客获批后可登记退件跟踪号。
5. 收到商品后，在退货案件中填写实际收到数量和其中可再次销售的数量，支持分批验收。只有可销售数量回补原 SKU 库存；损坏商品保留验收记录，不回补可售库存。重复验收请求不会再次入库。
6. 有 PayPal 捕获记录时，可在案件中按已验收商品价值申请部分或全额商品退款。价值来自原订单价格和税费；退款状态单独展示，收货与退款为两个动作。未确定或待处理退款会占用额度，避免重复退款。运费退款由 PayPal 支付后台另行处理，受总捕获金额上限约束。
7. 已部分发货的订单发生全额退款时，仅释放尚未发出的库存分配，不把已发商品自动加回库存。已发部分须实际验收后才能入库。

## 权限

超级管理员已有全部权限。普通员工需按职责分配 `store.view_fulfilmentshipment`、`store.dispatch_fulfilmentshipment`、`store.change_fulfilmentshipment`、`store.view_returnrequest`、`store.approve_returnrequest`、`store.receive_returnrequest`。资金操作另需已有 `store.refund_paypalpayment` 权限。顾客不能批准退货、验收入库或发起后台退款。

## 可选 EasyPost 查询

默认手工录入，无需物流账户。已安装并锁定官方 `easypost==10.7.0`。

1. 将 `logistics.env.example` 复制为 `data/logistics.env`，仅在本机填写 `EASYPOST_API_KEY`，然后重启商城。配置文件被现有 `data/` 忽略规则排除。
2. 录入包裹时可填写自己 EasyPost 账户中**已经存在**的 `trk_...` ID。后台点击查询，或执行 `python manage.py sync_tracking`，读取这些已有跟踪记录。
3. 校验返回的 tracker ID、跟踪号、承运商及更新时间；重复或过期消息不倒退包裹状态。缺少密钥、查询失败或记录不匹配时保留原数据并提示。

本阶段没有自动购买面单、创建收费跟踪记录、预约取件或自动轮询物流。EasyPost 服务的可用范围和费用由实际账户决定；当前未配置物流凭据，未做远端服务验收。

## 启动、停止和保存位置

继续使用项目根目录的 `start.cmd` / `stop.cmd`，或 README 中的 PowerShell 命令。启动会同时启动原有 PayPal 恢复 worker；该 worker 不查询物流。

- 代码：本项目 `store/fulfilment_service.py`、`fulfilment_tracking.py`、`fulfilment_views.py`、`fulfilment_forms.py`、`templates/store/fulfilment/`。
- 正常数据：`data/db.sqlite3`，包裹数量仍以 Oscar ShippingEvent/Quantity 为准。
- 升级前备份：`data/backups/before-fulfilment.sqlite3`，含原有五张订单。
- 隔离退款验收库：`data/qa-fulfilment-20261125-final.sqlite3`，使用模拟 PayPal 响应，仅用于测试。不要将它替换为正常数据库。
- 证据：`evidence/fulfilment/`。正常重启不重置数据库。

## 当前边界

真实 PayPal 沙盒收款与退款还需应用凭据；真实物流还需自己的物流账户和实际包裹。演示运费税率仍未变为正式规则。自动面单、邮件通知、换货/补发、退货期限政策、多仓调拨和生产部署未包含在本阶段。当前代码和本地闭环可继续开发，不等于已经完成线上运营验收。
