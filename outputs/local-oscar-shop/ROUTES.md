# 当前商城完整路由说明

统计日期：2026-11-25（Asia/Shanghai）。开发配置直接展开 Django URL resolver，共 **196 条叶子路由规则**：Oscar 保留 167 条，自建首页和信息页 4 条，结算后台 6 条，PayPal 新增 6 条，履约售后新增 7 条，邮件后台新增 2 条，健康检查 2 条，切换语言 1 条，媒体资源 1 条。生产配置关闭 Django 媒体路由，共 195 条；媒体交给 NGINX。原规则编号保持不变，新增入口在文末列出。

一条规则可以对应很多真实网址。例如 `/catalogue/<product_slug>_<pk>/` 是一条规则，商品 ID 不同会生成不同网址。查询参数（例如 `?q=Notebook`）不另算路由。

`/static/` 在开发环境由 Django 静态文件处理器提供、生产环境由 WhiteNoise 提供，不在这 196 条 URLconf 规则中。数据库中可另外创建的内容页面通过 FlatPageFallbackMiddleware 处理，也不按页面数量加入本统计。

注册路由不代表全部业务已配置或验收。商品、购物车、国际结算、测试下单和管理后台已验证。PayPal 支付代码已接入并做本地模拟验证，但此电脑未配置沙盒凭据，未完成远端交易。邮件仅保存本机，配送税费仍使用测试规则。

## 模块数量

| 模块 | 规则数 |
|---|---:|
| 根入口 | 1 |
| about | 1 |
| faq | 1 |
| store-information | 1 |
| i18n | 1 |
| health | 2 |
| catalogue | 8 |
| basket | 5 |
| checkout | 9 |
| accounts | 42 |
| search | 1 |
| dashboard | 111 |
| orders | 1 |
| payments | 4 |
| offers | 2 |
| wishlists | 1 |
| password-reset | 4 |
| media | 1 |

## 阅读方式

- 所有相对路径都以 `http://127.0.0.1:8001` 开头。
- `<int:pk>`、`<pk>`、`<product_pk>` 等代表实际记录 ID，不能原样输入浏览器。
- 后台路由需要管理员或具有对应权限的用户。顾客账户路由多数需要顾客登录，个人数据还会校验归属。
- “POST 操作”应通过页面上的按钮或表单完成。直接在地址栏打开可能返回 405（请求方法不允许）。
- 结账步骤依赖购物车、地址和会话；缺少前置步骤时，跳转到购物车或前一步是正常行为。
- GET、POST 等请求方法并不代表有无权限，也不代表页面是否已完成业务验收。下表只特别标明纯 POST 入口。
- 删除、取消、提交订单等入口会更改数据，不要为测试访问而批量调用。
- `/admin/` 未在本项目注册，管理商品和订单请使用 `/dashboard/`。

## 根入口（1 条）

| 序号 | 路由规则 | 用途 |
|---:|---|---|
| 1 | `/` | DAYFORM 品牌首页，展示真实数据库中的精选商品。 |

## about（1 条）

| 序号 | 路由规则 | 用途 |
|---:|---|---|
| 2 | `/about/` | 品牌概念介绍，说明当前示例品牌和商品状态。 |

## faq（1 条）

| 序号 | 路由规则 | 用途 |
|---:|---|---|
| 3 | `/faq/` | 购物、货币、示例图片及测试下单常见问题。 |

## store-information（1 条）

| 序号 | 路由规则 | 用途 |
|---:|---|---|
| 4 | `/store-information/` | 当前测试订单、配送、付款及联系方式的说明。 |

## i18n（1 条）

| 序号 | 路由规则 | 用途 |
|---:|---|---|
| 5 | `/i18n/setlang/` | 切换界面语言，通常由语言选择表单提交。 |

## catalogue（8 条）

| 序号 | 路由规则 | 用途 |
|---:|---|---|
| 6 | `/catalogue/<product_slug>_<product_pk>/reviews/<int:pk>/` | 指定商品的一条评价详情。 |
| 7 | `/catalogue/<product_slug>_<product_pk>/reviews/add/` | 填写并提交商品评价；受购买和登录等配置约束。 |
| 8 | `/catalogue/<product_slug>_<product_pk>/reviews/<int:pk>/vote/` | 对商品评价投票的提交入口。 |
| 9 | `/catalogue/<product_slug>_<product_pk>/reviews/` | 指定商品的评价列表。 |
| 10 | `/catalogue/` | 所有商品列表，支持分页和排序。 |
| 11 | `/catalogue/<product_slug>_<pk>/` | 指定商品的详情、价格、库存和加入购物车入口。 |
| 12 | `/catalogue/category/<category_path>_<pk>/` | 指定分类及其商品列表；分类路径可有多级。 |
| 13 | `/catalogue/ranges/<slug>/` | 展示指定商品集合（range），需先配置集合数据。 |

## basket（5 条）

| 序号 | 路由规则 | 用途 |
|---:|---|---|
| 14 | `/basket/` | 查看购物车；提交数量修改或移除商品。 |
| 15 | `/basket/add/<int:pk>/` | 把指定商品加入购物车的 POST 提交入口，不能作为普通页面直接浏览。 |
| 16 | `/basket/vouchers/add/` | 填写并应用优惠码，需存在可用优惠券。 |
| 17 | `/basket/vouchers/<int:pk>/remove/` | 移除已应用优惠券的 POST 提交入口。 |
| 18 | `/basket/saved/` | 管理“稍后购买”的购物车商品，依赖相应登录和购物车状态。 |

## checkout（9 条）

| 序号 | 路由规则 | 用途 |
|---:|---|---|
| 19 | `/checkout/` | 结账入口：游客邮箱或用户登录；空购物车会跳转回购物车。 |
| 20 | `/checkout/shipping-address/` | 填写或选择收货地址。 |
| 21 | `/checkout/user-address/edit/<int:pk>/` | 在结账流程中编辑已保存的收货地址。 |
| 22 | `/checkout/user-address/delete/<int:pk>/` | 在结账流程中删除已保存地址，需用户和地址权限。 |
| 23 | `/checkout/shipping-method/` | 选择配送方式；当前只有免费配送，会自动进入下一步。 |
| 24 | `/checkout/payment-method/` | 付款方式衔接步骤；当前默认测试流程会跳转，不接真实支付。 |
| 25 | `/checkout/payment-details/` | 本地测试结账提示；点击 Review order 进入订单预览。 |
| 26 | `/checkout/preview/` | 预览商品、地址、运费和总额；POST 提交正式创建本地测试订单。 |
| 27 | `/checkout/thank-you/` | 下单成功及订单编号页面，需要对应订单会话或管理员测试参数。 |

## accounts（41 条）

| 序号 | 路由规则 | 用途 |
|---:|---|---|
| 28 | `/accounts/login/` | 顾客登录入口。 |
| 29 | `/accounts/logout/` | 顾客退出登录。 |
| 30 | `/accounts/register/` | 注册顾客账户。 |
| 31 | `/accounts/` | 用户中心总入口，按默认设置跳转到个人资料。 |
| 32 | `/accounts/change-password/` | 已登录用户修改密码。 |
| 33 | `/accounts/profile/` | 查看个人资料。 |
| 34 | `/accounts/profile/edit/` | 编辑个人资料。 |
| 35 | `/accounts/profile/delete/` | 账户删除流程，可能移除用户数据。 |
| 36 | `/accounts/orders/` | 当前登录顾客的历史订单列表。 |
| 37 | `/accounts/order-status-form/<order_number>/<hash>/` | 使用订单编号及验证信息查询游客订单的表单入口。 |
| 38 | `/accounts/order-status/<order_number>/<hash>/` | 使用订单编号和有效签名查看游客订单。 |
| 39 | `/accounts/orders/<str:order_number>/` | 当前顾客的指定订单详情，也包含相应订单操作。 |
| 40 | `/accounts/orders/<str:order_number>/<int:line_id>/` | 当前顾客订单中的一个商品行详情与操作。 |
| 41 | `/accounts/addresses/` | 当前顾客的收货地址簿。 |
| 42 | `/accounts/addresses/add/` | 新增地址。 |
| 43 | `/accounts/addresses/<int:pk>/` | 编辑指定地址，需属于当前用户。 |
| 44 | `/accounts/addresses/<int:pk>/delete/` | 删除指定地址，需属于当前用户。 |
| 45 | `/accounts/addresses/<pk>/<default_action>/` | 把地址设为默认收货或默认账单地址；action 为 default_for_shipping 或 default_for_billing。 |
| 46 | `/accounts/emails/` | 查看系统为当前顾客留存的邮件记录。 |
| 47 | `/accounts/emails/<int:email_id>/` | 查看指定邮件记录内容。 |
| 48 | `/accounts/notifications/` | 站内通知总入口，默认重定向到通知收件箱。 |
| 49 | `/accounts/notifications/inbox/` | 站内通知收件箱。 |
| 50 | `/accounts/notifications/archive/` | 已归档的站内通知。 |
| 51 | `/accounts/notifications/update/` | 批量更新通知状态的 POST 操作。 |
| 52 | `/accounts/notifications/<int:pk>/` | 指定站内通知详情。 |
| 53 | `/accounts/alerts/` | 当前顾客的到货提醒订阅列表。 |
| 54 | `/accounts/alerts/create/<int:pk>/` | 为指定商品订阅到货提醒。 |
| 55 | `/accounts/alerts/confirm/<str:key>/` | 使用有效 key 确认到货提醒订阅。 |
| 56 | `/accounts/alerts/cancel/key/<str:key>/` | 使用有效 key 取消到货提醒。 |
| 57 | `/accounts/alerts/cancel/<int:pk>/` | 使用提醒 ID 取消订阅，需要权限。 |
| 58 | `/accounts/wishlists/` | 管理当前顾客的心愿单列表。 |
| 59 | `/accounts/wishlists/add/<int:product_pk>/` | 把商品加入默认心愿单或 key 指定的心愿单。 |
| 60 | `/accounts/wishlists/<str:key>/add/<int:product_pk>/` | 把商品加入默认心愿单或 key 指定的心愿单。 |
| 61 | `/accounts/wishlists/create/` | 创建心愿单。 |
| 62 | `/accounts/wishlists/create/with-product/<int:product_pk>/` | 创建心愿单并加入指定商品。 |
| 63 | `/accounts/wishlists/<str:key>/` | 当前顾客自己的指定心愿单详情。 |
| 64 | `/accounts/wishlists/<str:key>/update/` | 修改心愿单信息或可见性。 |
| 65 | `/accounts/wishlists/<str:key>/delete/` | 删除指定心愿单。 |
| 66 | `/accounts/wishlists/<str:key>/lines/<int:line_pk>/delete/` | 按心愿单行 ID 或商品 ID 移除心愿单商品。 |
| 67 | `/accounts/wishlists/<str:key>/products/<int:product_pk>/delete/` | 按心愿单行 ID 或商品 ID 移除心愿单商品。 |
| 68 | `/accounts/wishlists/<str:key>/lines/<int:line_pk>/move-to/<str:to_key>/` | 把商品从一个心愿单移到另一个有权限的心愿单。 |

## search（1 条）

| 序号 | 路由规则 | 用途 |
|---:|---|---|
| 69 | `/search/` | 商品搜索，例如 /search/?q=Notebook；q 是查询参数，不另算一条路由。 |

## dashboard（96 条）

| 序号 | 路由规则 | 用途 |
|---:|---|---|
| 70 | `/dashboard/` | 管理员信息中心，展示商品、订单等统计。 |
| 71 | `/dashboard/catalogue/products/bulk-action/` | 商品批量操作的确认及提交。 |
| 72 | `/dashboard/catalogue/products/<int:pk>/` | 编辑商品详情、图片、分类、价格、库存等。 |
| 73 | `/dashboard/catalogue/products/create/` | 商品创建入口；未指定类型时先选择类型，指定类型后展示创建表单。 |
| 74 | `/dashboard/catalogue/products/create/<product_class_slug>/` | 商品创建入口；未指定类型时先选择类型，指定类型后展示创建表单。 |
| 75 | `/dashboard/catalogue/products/<int:parent_pk>/create-variant/` | 为父商品创建规格变体。 |
| 76 | `/dashboard/catalogue/products/<int:pk>/delete/` | 删除商品的确认及提交。 |
| 77 | `/dashboard/catalogue/` | 管理商品列表与搜索。 |
| 78 | `/dashboard/catalogue/stock-alerts/` | 库存不足提醒列表。 |
| 79 | `/dashboard/catalogue/product-lookup/` | 按条件查找商品，供后台选择控件使用。 |
| 80 | `/dashboard/catalogue/categories/` | 分类列表和管理操作。 |
| 81 | `/dashboard/catalogue/categories/<int:pk>/` | 指定分类下的子分类列表和管理。 |
| 82 | `/dashboard/catalogue/categories/create/` | 创建顶级分类。 |
| 83 | `/dashboard/catalogue/categories/create/<int:parent>/` | 在指定父分类下创建子分类。 |
| 84 | `/dashboard/catalogue/categories/<int:pk>/update/` | 修改分类名称、描述等。 |
| 85 | `/dashboard/catalogue/categories/<int:pk>/delete/` | 删除分类的确认及提交。 |
| 86 | `/dashboard/catalogue/product-type/create/` | 创建商品类型（例如带规格的衣服或普通商品）。 |
| 87 | `/dashboard/catalogue/product-types/` | 商品类型列表。 |
| 88 | `/dashboard/catalogue/product-type/<int:pk>/update/` | 修改商品类型与属性定义。 |
| 89 | `/dashboard/catalogue/product-type/<int:pk>/delete/` | 删除商品类型的确认及提交。 |
| 90 | `/dashboard/catalogue/attribute-option-group/create/` | 创建商品属性的可选值组，例如颜色选项组。 |
| 91 | `/dashboard/catalogue/attribute-option-group/` | 商品属性选项组列表。 |
| 92 | `/dashboard/catalogue/attribute-option-group/<str:pk>/update/` | 修改属性可选值组。 |
| 93 | `/dashboard/catalogue/attribute-option-group/<str:pk>/delete/` | 删除属性可选值组。 |
| 94 | `/dashboard/catalogue/option/` | 商品购买附加选项列表。 |
| 95 | `/dashboard/catalogue/option/create/` | 创建商品附加选项。 |
| 96 | `/dashboard/catalogue/option/<str:pk>/update/` | 编辑商品附加选项。 |
| 97 | `/dashboard/catalogue/option/<str:pk>/delete/` | 删除商品附加选项。 |
| 98 | `/dashboard/reports/` | 后台报表入口，可选择相应报表和时间范围。 |
| 99 | `/dashboard/orders/` | 查询订单、批量更新状态或导出订单。 |
| 100 | `/dashboard/orders/statistics/` | 订单统计数据入口，供统计界面使用。 |
| 101 | `/dashboard/orders/<str:number>/` | 订单详情、状态修改、备注及订单事件等操作。 |
| 102 | `/dashboard/orders/<str:number>/notes/<int:note_id>/` | 在订单详情中查看或编辑指定备注。 |
| 103 | `/dashboard/orders/<str:number>/lines/<int:line_id>/` | 订单中的指定商品行详情。 |
| 104 | `/dashboard/orders/<str:number>/shipping-address/` | 修改已下单订单的收货地址。 |
| 105 | `/dashboard/users/` | 顾客列表、搜索和管理操作。 |
| 106 | `/dashboard/users/<pk>/` | 顾客资料及相关订单等信息。 |
| 107 | `/dashboard/users/<pk>/password-reset/` | 为指定顾客触发密码重设邮件的 POST 操作。 |
| 108 | `/dashboard/users/alerts/` | 顾客到货提醒订阅列表。 |
| 109 | `/dashboard/users/alerts/<pk>/delete/` | 删除到货提醒订阅。 |
| 110 | `/dashboard/users/alerts/<pk>/update/` | 编辑到货提醒订阅。 |
| 111 | `/dashboard/pages/` | 管理说明、关于我们等静态内容页面；页面需自行创建。 |
| 112 | `/dashboard/pages/create/` | 创建内容页面及其 URL。 |
| 113 | `/dashboard/pages/update/<str:pk>/` | 编辑内容页面。 |
| 114 | `/dashboard/pages/delete/<str:pk>/` | 删除内容页面。 |
| 115 | `/dashboard/partners/` | 供货或履约合作方列表；不是完整的商家入驻平台。 |
| 116 | `/dashboard/partners/create/` | 创建合作方。 |
| 117 | `/dashboard/partners/<int:pk>/` | 编辑合作方信息。 |
| 118 | `/dashboard/partners/<int:pk>/delete/` | 删除合作方。 |
| 119 | `/dashboard/partners/<int:partner_pk>/users/add/` | 为合作方创建关联用户。 |
| 120 | `/dashboard/partners/<int:partner_pk>/users/select/` | 查找并选择可以关联到合作方的用户。 |
| 121 | `/dashboard/partners/<int:partner_pk>/users/<int:user_pk>/link/` | 把指定用户关联到合作方。 |
| 122 | `/dashboard/partners/<int:partner_pk>/users/<int:user_pk>/unlink/` | 解除用户与合作方关联的 POST 操作。 |
| 123 | `/dashboard/partners/<int:partner_pk>/users/<int:user_pk>/update/` | 修改合作方关联用户信息。 |
| 124 | `/dashboard/offers/` | 促销活动列表。 |
| 125 | `/dashboard/offers/new/metadata/` | 创建或编辑促销的名称和基本信息。 |
| 126 | `/dashboard/offers/new/condition/` | 创建或编辑促销门槛条件，例如满额要求。 |
| 127 | `/dashboard/offers/new/incentive/` | 创建或编辑促销优惠内容，例如折扣或减免。 |
| 128 | `/dashboard/offers/new/restrictions/` | 创建或编辑促销时间、次数等限制。 |
| 129 | `/dashboard/offers/<int:pk>/metadata/` | 创建或编辑促销的名称和基本信息。 |
| 130 | `/dashboard/offers/<int:pk>/condition/` | 创建或编辑促销门槛条件，例如满额要求。 |
| 131 | `/dashboard/offers/<int:pk>/incentive/` | 创建或编辑促销优惠内容，例如折扣或减免。 |
| 132 | `/dashboard/offers/<int:pk>/restrictions/` | 创建或编辑促销时间、次数等限制。 |
| 133 | `/dashboard/offers/<int:pk>/delete/` | 删除促销活动。 |
| 134 | `/dashboard/offers/<int:pk>/` | 促销活动详情与相应管理操作。 |
| 135 | `/dashboard/ranges/` | 商品集合列表，供促销或专题选品使用。 |
| 136 | `/dashboard/ranges/create/` | 创建商品集合。 |
| 137 | `/dashboard/ranges/<int:pk>/` | 编辑商品集合信息。 |
| 138 | `/dashboard/ranges/<int:pk>/delete/` | 删除商品集合。 |
| 139 | `/dashboard/ranges/<int:pk>/products/` | 管理商品集合中的商品。 |
| 140 | `/dashboard/ranges/<int:pk>/reorder/` | 调整商品集合中商品排序的 POST 操作。 |
| 141 | `/dashboard/reviews/` | 商品评价审核列表。 |
| 142 | `/dashboard/reviews/<int:pk>/` | 编辑或审核商品评价。 |
| 143 | `/dashboard/reviews/<int:pk>/delete/` | 删除商品评价。 |
| 144 | `/dashboard/vouchers/` | 优惠券列表。 |
| 145 | `/dashboard/vouchers/create/` | 创建优惠券。 |
| 146 | `/dashboard/vouchers/update/<int:pk>/` | 修改优惠券。 |
| 147 | `/dashboard/vouchers/delete/<int:pk>/` | 删除优惠券。 |
| 148 | `/dashboard/vouchers/stats/<int:pk>/` | 指定优惠券的使用统计。 |
| 149 | `/dashboard/vouchers/sets/` | 优惠券批次列表。 |
| 150 | `/dashboard/vouchers/sets/create/` | 创建一批优惠券。 |
| 151 | `/dashboard/vouchers/sets/update/<int:pk>/` | 编辑优惠券批次。 |
| 152 | `/dashboard/vouchers/sets/detail/<int:pk>/` | 查看优惠券批次详情。 |
| 153 | `/dashboard/vouchers/sets/download/<int:pk>/` | 下载批次内的优惠码。 |
| 154 | `/dashboard/vouchers/sets/delete/<int:pk>/` | 删除优惠券批次。 |
| 155 | `/dashboard/comms/` | 订单等通知邮件模板列表。 |
| 156 | `/dashboard/comms/<slug>/` | 编辑指定通知模板。 |
| 157 | `/dashboard/shipping/weight-based/` | 按重量计费的配送方式列表。 |
| 158 | `/dashboard/shipping/weight-based/create/` | 创建按重量计费的配送方式。 |
| 159 | `/dashboard/shipping/weight-based/<int:pk>/` | 指定配送方式详情与重量区间管理。 |
| 160 | `/dashboard/shipping/weight-based/<int:pk>/edit/` | 编辑配送方式基本配置。 |
| 161 | `/dashboard/shipping/weight-based/<int:pk>/delete/` | 删除配送方式。 |
| 162 | `/dashboard/shipping/weight-based/<int:method_pk>/bands/<int:pk>/` | 编辑配送方式中的重量区间及费用。 |
| 163 | `/dashboard/shipping/weight-based/<int:method_pk>/bands/<int:pk>/delete/` | 删除配送费用的重量区间。 |
| 164 | `/dashboard/login/` | 管理员后台登录。 |
| 165 | `/dashboard/logout/` | 后台退出登录的 POST 提交入口。 |

## offers（2 条）

| 序号 | 路由规则 | 用途 |
|---:|---|---|
| 166 | `/offers/` | 顾客可见的促销活动列表；需要先配置活动。 |
| 167 | `/offers/<slug>/` | 指定促销活动的详情。 |

## wishlists（1 条）

| 序号 | 路由规则 | 用途 |
|---:|---|---|
| 168 | `/wishlists/<str:key>/` | 根据心愿单 key 查看可公开或可分享的心愿单，受可见性权限控制。 |

## password-reset（4 条）

| 序号 | 路由规则 | 用途 |
|---:|---|---|
| 169 | `/password-reset/` | 提交找回密码请求；当前邮件保存到本地，不会外发。 |
| 170 | `/password-reset/done/` | 提示找回密码请求已处理。 |
| 171 | `/password-reset/confirm/<str:uidb64>/<str:token>/` | 带用户标识及有效令牌的密码重设页面。 |
| 172 | `/password-reset/complete/` | 密码重设完成提示。 |

## media（1 条）

| 序号 | 路由规则 | 用途 |
|---:|---|---|
| 173 | `/media/<path>` | 本地开发时读取上传商品图片、缩略图等媒体文件。 |

## 页面与代码怎么对应

2026-11-24 新增结算后台入口，均要求后台登录和相应配置权限：

| 序号 | 路由规则 | 用途 |
|---:|---|---|
| 174 | `/dashboard/checkout/` | 查看配送服务和税费规则；后台导航中的 Delivery & tax。 |
| 175 | `/dashboard/checkout/countries/` | 启用或停用配送目的地国家。 |
| 176 | `/dashboard/checkout/delivery/add/` | 新增配送服务，复用 Oscar 按订单/件数或重量计费。 |
| 177 | `/dashboard/checkout/delivery/<int:pk>/` | 编辑目的地、费用、包邮门槛和排除地区等。 |
| 178 | `/dashboard/checkout/tax/add/` | 新增国家/州/税类规则，支持测试与正式配置隔离。 |
| 179 | `/dashboard/checkout/tax/<int:pk>/` | 编辑税率、区域、币种和启用状态。 |

原 `/checkout/` 下的 9 条规则继续沿用。地址、配送、预览和确认页面由项目扩展类接入，没有新增一套平行结算 URL。

请求流程：浏览器请求 URL → `shop/urls.py` 接入 Oscar 路由 → 对应 Django View 处理业务 → 读取或写入 SQLite → 使用 Django 模板生成 HTML。前端和后端属于同一个 Django 项目，当前没有额外开发 React/Vue 前端或 REST API。

自己的页面覆盖模板位于 `templates/oscar/`，项目配置在 `shop/settings.py`。Oscar 原始页面、路由和业务模块来自锁定版本的第三方包，不应直接修改虚拟环境中的代码。

本说明根据当前安装的 django-oscar 4.2.1 和项目配置生成；以后新增或替换模块后应重新统计。

## 2026-11-25 PayPal 新增路由

| 序号 | 路由规则 | 用途 |
|---:|---|---|
| 180 | `/payments/paypal/webhook/` | POST：官方验签后处理付款或退款通知；临时失败返回 503 供 PayPal 重试。 |
| 181 | `/payments/paypal/<uuid:pk>/` | 顾客支付状态页；通过 CSRF 表单开始、确认、查询或取消未付款订单。UUID 链接为私密访问凭据。 |
| 182 | `/payments/paypal/<uuid:pk>/return/` | PayPal 返回入口；检查 token，单凭返回参数不认定已付款。 |
| 183 | `/payments/paypal/<uuid:pk>/cancel/` | 返回取消提示；GET 不直接取消订单或释放库存。 |
| 184 | `/dashboard/payments/paypal/` | 有权限的管理员查看支付记录。 |
| 185 | `/dashboard/payments/paypal/<uuid:pk>/` | 查看捕获和退款，对账、取消未付款订单、申请部分或全额退款。 |

## 2026-11-25 履约与售后新增路由

| 序号 | 路由规则 | 用途 |
|---:|---|---|
| 186 | `/dashboard/fulfilment/` | 员工订单履约列表、近期退货案件。 |
| 187 | `/dashboard/fulfilment/orders/<str:number>/` | 查看原 SKU 数量、分包裹发货、私密顾客入口。 |
| 188 | `/dashboard/fulfilment/shipments/<uuid:pk>/` | 包裹历史；POST 保存手工物流状态或查询已绑定的 EasyPost 跟踪记录。 |
| 189 | `/dashboard/fulfilment/shipments/<uuid:pk>/packing-slip/` | 按该包裹实际数量打印装箱单，需要员工权限。 |
| 190 | `/dashboard/fulfilment/returns/<uuid:pk>/` | 员工审批、分批验收、可售库存回补和关联 PayPal 退款。各操作独立检查权限。 |
| 191 | `/accounts/orders/<str:number>/fulfilment/` | 已登录订单所有者查看物流、申请退货和填写退件跟踪号。 |
| 192 | `/orders/<str:number>/fulfilment/<str:hash>/` | 原生 Oscar 签名私密链接，供游客访问同一顾客功能；无有效链接不可查询。 |

所有变更动作使用带 CSRF 的 POST 表单。GET 不发货、不入库、不退款。物流默认手工记录；可选 EasyPost 未配置凭据，远端服务未验收，见 [FULFILMENT_SETUP.md](FULFILMENT_SETUP.md)。

## 2026-11-25 邮件通知新增路由

| 序号 | 路由规则 | 用途 |
|---:|---|---|
| 193 | `/dashboard/notifications/` | 员工查看业务通知、按订单筛选，检查发送进程心跳及队列状态。 |
| 194 | `/dashboard/notifications/<uuid:pk>/` | 查看正文与投递日志；有独立权限的员工可通过 CSRF POST 重试失败记录，成功消息不能重复发送。 |

Mailpit 运行在本机独立端口 `8025`，其 SMTP 端口为 `1025`，不计入 Django 路由数。当前仅本地收件，正式邮件尚未联调，见 [EMAIL_SETUP.md](EMAIL_SETUP.md)。

## 2026-11-25 部署健康检查新增路由

| 序号 | 路由规则 | 用途 |
|---:|---|---|
| 195 | `/health/live/` | Web 进程存活状态；不提供数据库或配置内容。 |
| 196 | `/health/ready/` | 验证数据库和邮件/PayPal 任务心跳；失联、失败或过期返回 503。 |

两个端点不要求登录，只返回 `ok` 或 `unavailable`。备份结果位于私有状态文件，不由此端点公开。生产配置没有 Django 开发媒体路由，因此生产 URLconf 叶子总数为 195；Traefik/NGINX 和 WhiteNoise 提供的路由不计入 Django 统计。
