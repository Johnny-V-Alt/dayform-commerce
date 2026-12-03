# 本阶段实际开源代码复用清单

统计日期：2026-11-25。按明确的项目和 API 计数，不用无法核实的代码占比。**直接运行 3 个开源项目的原生代码；其中新安装 1 个 SDK。另有 1 个项目仅参考流程。** 包版本已锁定，未修改虚拟环境中的第三方源码。

| 项目 | 版本 | 本次实际采用的内容 | 项目内连接位置 |
|---|---|---|---|
| [django-oscar/django-oscar](https://github.com/django-oscar/django-oscar) | 4.2.1，原有依赖 | 下列 10 个 EventHandler 方法；原生订单、订单价格分解、库存、发货数量事件、订单备注和后台页面 | `store/fulfilment_service.py`、`store/payment_processing.py`，原后台与顾客模板扩展 |
| [EasyPost/easypost-python](https://github.com/EasyPost/easypost-python) | 10.7.0，本次新增 | 官方 `EasyPostClient`、`client.tracker.retrieve()`、对象 `to_dict()`；仅查询已有 tracker | `store/fulfilment_tracking.py`、`store/management/commands/sync_tracking.py` |
| [paypal/PayPal-Python-Server-SDK](https://github.com/paypal/PayPal-Python-Server-SDK) | 2.4.0，前阶段已有 | 继续复用已有官方退款调用、查询与幂等恢复链路，将退款绑定到本次退货案件 | `store/paypal_gateway.py`、`store/paypal_service.py` |
| [OCA/rma](https://github.com/OCA/rma) | 19.0，未安装 | 参考“申请→审批→实际收货→退款”的职责分离 | 自行编写 Django 适配，**复制 Odoo 源码 0 行** |

## 10 个直接调用的 Oscar 原生方法

来自安装包 `oscar/apps/order/processing.py` 的 `EventHandler`，不是重新实现这些方法。

| 原生方法 | 本商城用途 |
|---|---|
| `are_stock_allocations_available` | 发货前校验原订单库存分配 |
| `validate_shipping_event` | 原生发货数量约束 |
| `consume_stock_allocations` | 实际发货时扣库存并消耗分配 |
| `handle_shipping_event` | 保存发货、签收、退货收货等原生事件 |
| `create_shipping_event` | 上述原生处理器调用的事件和逐行数量落库 |
| `have_lines_passed_shipping_event` | 签收/收退货前核对已发数量 |
| `calculate_payment_event_subtotal` | 按原订单价格、税费、折扣及分币分配计算退货价值 |
| `cancel_stock_allocations` | 全额退款时释放尚未发货部分的分配 |
| `handle_order_status_change` | 推进部分发货、全部发货、完成或关闭状态 |
| `create_note` | 保存操作人及订单审计备注 |

`create_shipping_event` 通过原生 `handle_shipping_event` 调用。验收脚本跟踪了这些原生方法：两个完整演示流程各实际触发其中 **9 种、44 次方法调用**，有嵌套调用，不等于 44 个独立业务动作。第 10 种 `cancel_stock_allocations` 由“部分发货后全额退款只释放未发部分”的自动测试单独覆盖。原始调用次数见 `evidence/fulfilment/local-demo.json` 和 `qa-workflow.json`。

## 我们新写的部分

Oscar 提供事件和库存机制，没有现成的完整售后产品。本阶段新写包裹与退货案件模型、状态协调、细分员工权限、顾客页面、幂等请求、验收后可售库存回补、退款额度上限及 EasyPost 数据匹配适配。这里没有引入第二套库存或支付账本。

原生 `ShippingEvent/ShippingEventQuantity` 保存各次实际数量；`Line/LinePrice` 保留成交价格；`StockRecord` 保存原 SKU 库存；`OrderNote` 保存审计；退款继续写既有 Oscar `Source/Transaction/PaymentEvent`。应用层把它们连接起来。

没有采用 ERPNext、Karrio、Shippo 或 Odoo 运行时。之前的设计参考仓库 `awesome-design-md-ecommerce` 在本阶段没有新增可执行代码复用，不能把设计文档算成物流/退货代码。

## 授权和验证边界

Oscar 的 BSD-3-Clause、EasyPost 的 MIT、PayPal SDK 的许可副本保存在 `licenses/`；详见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。OCA/rma 仅参考业务步骤，未搬入其 AGPL 模块。

Oscar 原生代码已对真实本地数据库运行。EasyPost SDK 调用与返回对象经过本地契约测试，但无物流凭据，未验证远端查询。PayPal 退货退款链路采用隔离数据库和模拟远端响应验证，没有发生真实退款。
