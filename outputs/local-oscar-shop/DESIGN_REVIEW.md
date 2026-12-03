# 从 Oscar Demo 到面向海外市场的个人品牌独立站：设计仓库评估

日期：2026-11-23（Asia/Shanghai）。目标：在当前实际连接数据库的 Oscar 商城上，建立可维护的品牌网站，并逐步补齐真实营业能力。本轮是仓库评估，没有修改商城的页面、业务代码、数据库或支付配置。

## 阅读范围与结论

来源：`https://github.com/xjli360/awesome-design-md-ecommerce`，固定版本 `e4dc419594fae8b1f5f678e0dc5e335e71b8e3bb`。

已全量读取 Git 跟踪的 3,692 个文件的内容；其中 3,586 个为文本文件，106 个为 PNG 图片。文本、JSON、设计文档 YAML 前缀与 Python AST 均完成读取或结构化核对，无读取/解析失败。设计参考包含 2,733 份 DESIGN.md、35 份 MEASURED.md 及对应的 35 份 MEASUREMENTS.json。另对 105 张实测截图核对了记录中的 SHA256，全部一致。

这不等于逐一访问或视觉验收了 2,636 个官网。本次视觉查看了 Our Place 桌面、Caraway 移动端、Ritual 桌面、Roborock 桌面和 Quince 移动端等代表性截图；其余图片做了文件完整性和元数据检查。重点精读了根目录说明、证据分级与限制、生成/校验工具、候选品牌以及当前 Oscar 模板和配置。全量设计内容已建立结构化索引，便于后续按商品类别选取，不能把程序化索引等同于逐品牌完整视觉评审。

仓库定位是设计参考语料库，提供设计参数、组件描述、采样数据和工作流工具。它没有提供可以直接替换 Oscar 的完整电商前后端，也没有支付、物流、订单履约或真实营业能力。

已确认市场方向为海外；尚未确定商品品类、具体国家、经营主体、发货地和品牌资料。以下采用单品牌、小规模商品目录、以英文为主要界面的规划，不假设所有海外市场相同。

## 证据质量：采用顺序

| 层级 | 当前仓库情况 | 本项目采用方式 |
|---|---|---|
| 实测组件资料 | 35 组，包含桌面 1440×1000、平板 768×1024、手机 390×844 | 优先读取 MEASURED.md、MEASUREMENTS.json，并结合截图判断所采样组件 |
| 有 CSS 值来源的参考 | 712 份 DESIGN.md | 可参考已记录的颜色/字体值；布局、语义用途、尺寸及响应式仍可能是提案 |
| 历史参考 | 2,021 份，其中 2,003 未验证，18 份仅部分 CSS 证据 | 用作灵感，不能据此声称还原了真实品牌设计 |
| 完整网站重建验证 | 0 | 不承诺复制即可得到完整、准确、可营业的网站 |

推荐索引的 747 个站点 = 35 个有实测资料的站点 + 712 个 CSS 参考站点。这不代表有 747 套完整网站模板。35 份实测资料不会自动提升同目录历史 DESIGN.md 中所有内容的可信度。

具体发现：Caraway 历史 DESIGN.md 中的按钮圆角为 4px、字体为推测的 GT America / Söhne 系列；同期独立实测资料中的候选按钮圆角为 24px，正文字体声明是 Saans。实施时不能混用后声称是官方一致规范。

实测采样也有范围限制：105 个视口中共有 50 个 product-card 样本，只有 11 个未被标记为遮挡；102 个 footer 样本全部标记为遮挡。菜单打开状态未测，结账完整流程未测。代表性截图里，Our Place 首屏视频画面是灰色占位，Quince 部分商品图片未显示，Caraway 手机首屏文字对比度不理想；这些是捕获状态的限制，不能当作我们应复制的目标效果，也不能据此判断原网站始终如此。

## 可以用于优化当前商城的内容

下表中的“参考”表示仓库提供设计参数或描述，“开发”表示仍需要我们在 Oscar 中实现和验证。

| 编号 | 可用内容 | 对当前 Demo 的具体改进 | 仓库能提供什么 | 本项目要做什么 | 优先级 |
|---|---|---|---|---|---|
| D01 | 统一设计规范 | 统一背景、文字、品牌色、边框、字体层级、间距、圆角 | colors / typography / spacing / rounded | 建立自己的 DESIGN.md 与 CSS 变量，逐一确认来源和自定值 | 第一阶段 |
| D02 | 按钮、输入框、提示 | 统一加入购物车、结账、登录、优惠码表单 | components 及部分 hover/focus 采样 | 补齐加载、禁用、错误、成功和键盘焦点状态 | 第一阶段 |
| D03 | 页头与导航 | 品牌名/Logo、清楚的商品分类、搜索、账户和购物车 | header / navigation 采样及组件描述 | 接入真实分类、账户、购物车数量；实现手机菜单开关及键盘操作 | 第一阶段 |
| D04 | 品牌首页 | 将当前根地址直接跳商品列表改为品牌首页 | hero、announcement、category tile、editorial 等描述及首屏截图 | 新增首页 View/模板，接真实商品与后台可维护内容 | 第一阶段 |
| D05 | 首页选品区 | 展示精选商品、分类和新品 | 商品卡和区块设计参考 | 手工精选或按真实数据生成，不伪造销量和畅销标签 | 第一阶段 |
| D06 | 商品卡片 | 统一图片比例、标题、价格、库存、规格入口 | product-card、image、price、badge 等描述 | 绑定 Product/StockRecord，处理缺图、售罄、价格区间 | 第一阶段 |
| D07 | 分类与搜索结果 | 改进分页、排序、筛选布局和空结果提示 | collection、search、filter 等参考，部分为推测 | 为每个筛选条件实现真实查询；当前关闭的分面不能只补外观 | 第一阶段 |
| D08 | 商品详情页 | 更大图库、购买信息、规格、数量、清楚的加入购物车按钮 | PDP/gallery/swatch/quantity/accordion 等描述 | 接入真实图片、属性、规格库存；实现选择、切图和错误状态 | 第一阶段 |
| D09 | 商品说明组织 | 将详情拆成卖点、材料、尺寸、使用方式、配送和退换说明 | 组件内容层级和折叠区设计参考 | 添加合适的商品属性或内容字段，后台能维护 | 第一阶段 |
| D10 | 购物车体验 | 更清晰的商品行、价格、数量、小计和结账入口 | cart/cart-drawer 等描述，通常无完整交互实测 | 保留真实表单、CSRF 和计算逻辑，验证数量/库存/错误回显 | 第一阶段 |
| D11 | 侧边购物车 | 加入后可查看并继续购物 | drawer 的设计建议，普遍缺少完整测量 | 单独开发开关、焦点管理、同步和无 JS 后备路径；可后做 | 第二阶段 |
| D12 | 结账视觉统一 | 地址、配送、订单确认和成功页风格一致 | 通用表单、按钮、步骤和总结卡片参考 | 在 Oscar 流程上改模板，不重写订单核心；真实支付需另接 | 第一阶段 |
| D13 | 顾客账户 | 改进登录、注册、订单列表和地址簿 | 表单和列表通用规范 | 使用 Oscar 账户逻辑并验证个人数据归属 | 第二阶段 |
| D14 | 品牌内容页 | About、品牌故事、FAQ、联系、配送与退换页 | editorial、footer、accordion、contact 等内容形式 | 写自己的英文内容；建立后台维护方式和联系方式 | 第一阶段 |
| D15 | 可信信息展示 | 明示发货地、配送范围、预计时效、售后和联系方式 | 保障区、FAQ、评价和政策链接的布局参考 | 只展示真实承诺、已接入支付方式和真实评价 | 第一阶段 |
| D16 | 手机适配 | 小屏导航、商品网格、图库、购买区与结账表单 | 三视口采样、响应式描述 | 自己确定断点并测试；不直接复制不同品牌的尺寸拼接 | 第一阶段 |
| D17 | 无障碍与状态 | 可见焦点、标签、错误关联、菜单键盘操作、图片替代文本 | 部分 focus 状态和组件描述 | 完成对比度、键盘、读屏语义、触摸区域检查 | 第一阶段 |
| D18 | 优惠券与促销展示 | 统一优惠码、折扣提示、活动落地页 | badge、promo、bundle 等外观描述 | 绑定 Oscar 已配置活动，确保显示金额与结算一致 | 第二阶段 |
| D19 | 心愿单、评价、最近浏览 | 为现有框架功能统一界面 | 组件与品牌参考中的展示形式 | 使用真实记录，补齐权限、空状态和审核流程 | 第二阶段 |
| D20 | 订阅邮件区 | 页脚订阅入口及确认提示 | newsletter 组件外观 | 另接订阅存储、邮件服务、确认/退订与偏好管理 | 第二阶段 |
| D21 | 商品对比、套装、关联购买 | 针对适合的品类设计对比与套装展示 | comparison、bundle、cross-sell 等参考 | 先确认业务价值；价格、组合库存和关联商品逻辑需要另做 | 后续按品类 |
| D22 | 设计质量验证 | 避免只凭“看起来差不多”交付 | 格式校验、来源核对、采样和截图比较工具 | 建立自己的组件样例页和截图基准，结合功能测试验收 | 第一阶段 |

不能把某个品牌写有 subscription / bundle / rewards 的组件，理解成仓库提供了订阅扣款、套装库存或会员积分后端。它们最多提供外观和内容组织参考。

## 建议优先使用的设计参考

这些是基于当前证据和通用小品牌商城需求的候选，不是对相应官网最新状态的认证。商品品类确认后再收敛为 1 个主要视觉方向及少量组件参考。

| 候选 | 更适合参考的部分 | 适用方向 | 使用限制 |
|---|---|---|---|
| Caraway | 手机页头、分类入口、48px 高候选 CTA、购买保障信息结构 | 家居、生活方式、小型实体商品品牌 | 优先实测文件；不直接照搬历史字体/圆角或截图中低对比度文字 |
| Our Place | 分类导航、首屏信息层级、主次按钮；实测正文字号16px、候选按钮圆角4px | 家居、手作、礼品等需要品牌介绍的商品 | 首屏截图视频素材缺失；照片、字体、视频需自备，菜单交互另做 |
| Ritual | 清楚的品牌色、首屏图文分区、主次 CTA 和说明内容层级 | 少 SKU、强调价值说明的品牌 | 没有因此获得订阅业务；截图中的 Cookie 弹窗不应原样复制 |
| Blueland | 鲜明的品牌色、清晰 CTA 和不同视口的字型/按钮处理 | 日用品、小型消费品品牌 | 采样按钮和字号不自动成为我们的可用性标准，按自己的用户测试调整 |
| Glossier / The Ordinary | 简洁的文字层级、低干扰的商品信息呈现 | 美妆、护理等强调规格说明的品类 | 成分、功效等内容需真实；不要复用品牌素材或不加核实的历史规范 |
| Roborock / Eufy | 产品参数、技术信息、系列入口的展示思路 | 电子产品或需要规格比较的商品 | 本次 Roborock 截图落在中文站；不能把它当成英文海外站的本地化参考，且部分 CTA 采样被遮挡 |
| Quince | 手机分类入口和商品卡信息密度 | 商品较多、分类丰富的商城 | 参考截图有缺图和遮挡，平板字号缩放异常，不能作为完整页面还原基准 |
| Field Notes / Grovemade / Bellroy 等 | 文具、桌面用品、包袋的品牌表达与选品组织灵感 | 与原 Demo 的部分示例商品接近 | 当前对应资料属于历史参考，具体颜色、字体和布局需要重新验证 |

优先顺序是“参考可靠且适合你商品的部分”，而不是按品牌知名度排序。可以从 Caraway、Our Place、Ritual 中选一个整体方向，但品牌名、Logo、图片、文字、字体授权和设计取舍应属于自己的品牌。

## 在当前 Oscar 项目中的落地位置

下列标注“拟新增”的文件目前尚未创建，本轮不会改动它们。

| 改进目标 | 项目落点 | 保留或补充的业务 |
|---|---|---|
| 品牌首页 | `store/views.py`、`shop/urls.py`、`templates/store/home.html`（拟新增） | 把 `/` 从默认重定向改成首页；`/catalogue/` 保留为所有商品 |
| 自有设计参数 | `DESIGN.md`、`static/store/css/theme.css`（拟新增） | 参数转为 CSS 变量，区分自定值与外部参考 |
| 全站框架和导航 | `templates/oscar/layout.html`（拟新增）、现有 `templates/oscar/partials/nav_primary.html` | 只在商城前台加载主题，防止改坏管理后台 |
| 页头、品牌、页脚 | `templates/oscar/partials/brand.html`、`footer.html` 等（拟新增） | 真正的分类、搜索、账户、政策及联系链接 |
| 商品列表和卡片 | `templates/oscar/catalogue/browse.html`、`partials/product.html`（拟新增） | 查询、分页、排序、库存与价格保持连接数据库 |
| 商品详情 | `templates/oscar/catalogue/detail.html` 及图库/购买表单覆盖（拟新增） | 保留 Oscar 商品与规格、StockRecord 和购买表单 |
| 购物车 | `templates/oscar/basket/basket.html`、`partials/basket_content.html`（拟新增） | 保留表单字段、CSRF、AJAX 更新容器及库存校验 |
| 结账 | 现有 `templates/oscar/checkout/checkout.html`、`payment_details.html` 等 | 区分当前测试模式和未来真实支付模式 |
| 用户中心 | `templates/oscar/customer/…`（拟新增） | 不改变账户权限和订单归属规则 |
| 交互逻辑 | `static/store/js/storefront.js`（拟新增） | 手机菜单、图库、折叠说明等；复杂购物车抽屉独立实现 |
| 内容维护 | 优先使用现有 Oscar 内容页；按需新增首页区块/FAQ模型 | 日后改文案、选品和政策不应每次修改 HTML |

技术建议是继续使用 Django 模板，不先引入 React/Vue 或拆分新的前端应用。这个仓库的参数和设计描述不依赖某种前端框架。只有以后出现明确的交互或团队需求时，再评估前后端分离。

## 海外独立站仍需另外完成的能力

| 领域 | 当前 Demo 状态 | 还需要完成 | 这个仓库的作用 |
|---|---|---|---|
| 品牌与商品资料 | 示例品牌、示例商品、占位图 | 品牌定位、商品英文名、真实卖点、规格、图片、价格和库存 | 提供呈现方式，不能代替真实资料 |
| 英文与地区 | 支持英文/简体中文，默认币种 CNY | 确定目标国家及主要语言、日期、地址、电话、尺寸/重量单位 | 只能参考界面，不能解决地区业务 |
| 币种 | 单币种 CNY 价格 | 先确定主要销售币种；若做多币种，需真实定价、结算和退款记录 | 不提供汇率或多币种交易后端 |
| 支付 | 允许不付款的测试下单 | 按经营主体和市场选择可用渠道；付款状态、签名验证、回调、重复通知处理、退款与异常恢复 | 只提供付款相关界面的参考 |
| 配送 | 默认免费配送 | 发货地、可配送国家、分区运费、时效、追踪号、发货通知和缺货处理 | 可参考说明区域，不提供物流集成 |
| 税费与订单金额 | 默认零税费 | 按目标市场确定计税方式及费用展示，核对下单与收款一致 | 不提供税费计算或税务方案 |
| 邮件 | 仅保存本地文件 | 外部交易邮件服务、发件域名配置、订单/发货/重设密码邮件、失败处理 | 可参考通知模板风格 |
| 售后 | 基础订单状态 | 联系方式、退换货政策、退款流程、客服记录和责任人 | 提供页面组织参考 |
| 内容与隐私偏好 | 无完整品牌内容 | About、FAQ、Contact、Shipping、Returns、Privacy 等；按实际跟踪用途设置偏好和政策 | 不提供适合所有国家的政策文本 |
| SEO | Oscar 已有部分商品 meta 标题与描述能力 | 首页和分类信息、canonical、sitemap、robots、真实商品结构化数据、分享卡片；上线后检查索引 | 无现成完整 SEO 实现 |
| 统计与营销 | 未接完整统计 | 需要时配置浏览、加购、结账、支付成功等事件与偏好控制，确保金额/订单去重 | 只能帮助设计展示，不提供统计后端 |
| 生产运行 | 本机127.0.0.1、DEBUG=True、开发服务器、SQLite | 域名、HTTPS、生产进程托管、关闭Debug、环境密钥、数据库/媒体备份和恢复、日志与告警、发布回滚 | 不提供托管和生产部署 |
| 数据库与搜索 | SQLite、Whoosh、关闭分面筛选 | 根据订单量、并发、运维和检索需求决定是否升级；不是必须第一天更换一切 | 无数据库迁移或搜索服务实现 |
| 库存和订单可靠性 | 本地基本流程已验收 | 并发、付款超时、重复提交、库存预留与释放、取消/退款恢复测试 | 无业务正确性保证 |

仅添加美元符号不等于支持美元结算；仅展示信用卡/PayPal 等图标不等于接入支付；仅画出筛选器不等于能筛选；仅加订阅表单不等于能发订阅邮件。所有面向客户的承诺必须与后台能力一致。

## 我建议的交付顺序与验收

### 第一批：完成品牌外观和真实页面

交付自有设计规范、品牌首页、导航、商品列表/详情、购物车与结账主题、英文品牌内容页和手机适配。继续使用测试付款，不混入真实收款。

验收：三个视口无意外横向滚动；所有入口可访问；真实商品数据一致；菜单、图库、规格选择、购物车更新可操作；表单错误可理解；键盘可操作；无明显对比度问题；修改后仍能完成原有测试订单，重启后数据保留。桌面、平板、手机截图只作为展示证据，另做业务功能检查。

### 第二批：完成真实交易及履约

在国家、经营主体、发货地和币种确定后，接支付、运费、税费、交易邮件、发货追踪和售后流程。

验收：支付成功、失败、取消、重复回调、超时和退款都有正确结果；支付金额与订单一致；库存状态正确；交易邮件和追踪信息确实送达；客服能从后台处理订单。先在服务商测试环境验证，再按其正式账户条件上线。

### 第三批：完成公开部署和持续运行

域名、HTTPS、生产服务、备份恢复、日志监控、SEO与统计。需要时再加入邮件营销、商品对比、套装、搜索升级或多币种。

验收：外部网络访问成功；重启或发布后服务和数据正常；能恢复备份；错误可定位；敏感配置不暴露；真实支付回调可达；无需依赖这次聊天的运行会话。当前本机的 start.cmd 不是生产托管方式。

目前的下一步应是确定商品方向及品牌资料，再产出一套适配 Oscar 的自有设计规范与首页原型。没有必要先复制几千份品牌文件，或在页面美化阶段就引入推荐算法、会员积分和复杂订阅。

## 仓库工具的可复用范围

| 文件/工具 | 用途 | 是否属于商城运行依赖 |
|---|---|---|
| `RECOMMENDED.md`、`scripts/recommend.py` | 按品牌/类别筛选优先资料，默认排除历史参考 | 否，用于设计选型 |
| `SOURCE.json`、`data/manifest.json`、`evidence.py` | 追溯来源、证据状态、别名、未完成来源 | 否，用于筛选和审阅 |
| `MEASURED.md`、`MEASUREMENTS.json`、`measurements.py` | 组件位置、计算样式、视口、部分hover/focus数据 | 否，可借鉴测量方法 |
| `check_format.py`、`design_system.py` | 检查设计文档语法、字段、引用 | 否，适合开发期规范校验 |
| `check_evidence.py`、`source_proofs.py` | 检查来源证明及哈希是否一致 | 否，不等同于视觉或品牌真实性认证 |
| `check_measurements.py` | 检查测量数据、截图和生成说明一致 | 否，可借鉴证据管理 |
| `compare_reconstruction.py` | 同尺寸截图的像素误差比较 | 否，可辅助回归；不能替代业务、无障碍和人工审阅 |
| `capture_rendered.py`、`extract_site.py` | 外部网站采集与组件取样 | 否，本轮未运行外部采集器；后续按需要使用合适的浏览器工具 |
| `worker_claude.py` 等批处理脚本 | 调用Claude CLI生成参考文档并管理批次 | 否，不是商城生成器，不需要为了改本站运行 |
| `tests/`、`.github/workflows/validate.yml` | 该资料库的校验与流水线测试 | 否，不是我们的下单/支付测试 |
| `assets/` | 仓库自身的介绍图和标识 | 不作为你品牌的商品或Logo素材 |

仓库 requirements 中 Pillow 为 `>=11,<13`，而当前商城锁定 Pillow 13.0.0。若以后复用其校验工具，使用单独工具环境，不把整套依赖覆盖到商城虚拟环境。本轮只读取和解析仓库，没有执行其采集器、Claude CLI、生成器或更改系统依赖。

MIT 许可见仓库 LICENSE。仓库说明明确字体和商品图片不随资料库分发，品牌商标归对应持有人。我们使用设计参考时，应自备品牌标识、照片、视频和可使用的字体；保留实际复用代码/文档要求的归属说明。这里没有对任何第三方品牌素材作可商用保证。

## 后续需要你提供的资料

1. 商品品类、SKU数量、是否有颜色/尺寸等规格。
2. 优先销售国家、经营主体所在地、发货地与可配送范围。
3. 品牌名、Logo、希望的风格以及英文文案的现有资料。
4. 真实商品图片、售价、库存、材料/尺寸和售后承诺。
5. 是否已有域名、邮件服务、支付账户和物流合作方。

这些信息会决定采用哪个设计方向以及真实交易如何落地；不影响本次已经完成的仓库评估。

## 来源

- [完整仓库固定版本](https://github.com/xjli360/awesome-design-md-ecommerce/tree/e4dc419594fae8b1f5f678e0dc5e335e71b8e3bb)
- [README](https://github.com/xjli360/awesome-design-md-ecommerce/blob/e4dc419594fae8b1f5f678e0dc5e335e71b8e3bb/README.md)
- [证据状态](https://github.com/xjli360/awesome-design-md-ecommerce/blob/e4dc419594fae8b1f5f678e0dc5e335e71b8e3bb/STATUS.md)
- [推荐参考](https://github.com/xjli360/awesome-design-md-ecommerce/blob/e4dc419594fae8b1f5f678e0dc5e335e71b8e3bb/RECOMMENDED.md)
- [资料格式与限制](https://github.com/xjli360/awesome-design-md-ecommerce/blob/e4dc419594fae8b1f5f678e0dc5e335e71b8e3bb/CONTRIBUTING.md)
- [Caraway实测](https://github.com/xjli360/awesome-design-md-ecommerce/blob/e4dc419594fae8b1f5f678e0dc5e335e71b8e3bb/design-md/caraway/MEASURED.md)
- [Our Place实测](https://github.com/xjli360/awesome-design-md-ecommerce/blob/e4dc419594fae8b1f5f678e0dc5e335e71b8e3bb/design-md/our-place/MEASURED.md)
- [Ritual实测](https://github.com/xjli360/awesome-design-md-ecommerce/blob/e4dc419594fae8b1f5f678e0dc5e335e71b8e3bb/design-md/ritual/MEASURED.md)

逐文件清点、哈希、品牌证据状态和35组实测资料概览见 [evidence/design-reference-inventory.json](evidence/design-reference-inventory.json)。它记录读取范围，不宣称网站完整复刻或生产可用。

## 附录：35组实测资料逐项概览

下表数字为三个视口中未被标记为遮挡的样本数，括号内为总采样数。并不表示完整页面或所有组件已验证；未遮挡也不能替代加载状态和视觉检查。

| 品牌 | 实测资料 | 桌面 | 平板 | 手机 |
|---|---|---:|---:|---:|
| Blueland | [MEASURED.md](https://github.com/xjli360/awesome-design-md-ecommerce/blob/e4dc419594fae8b1f5f678e0dc5e335e71b8e3bb/design-md/blueland/MEASURED.md) | 6（9） | 6（9） | 6（9） |
| Brooklinen | [MEASURED.md](https://github.com/xjli360/awesome-design-md-ecommerce/blob/e4dc419594fae8b1f5f678e0dc5e335e71b8e3bb/design-md/brooklinen/MEASURED.md) | 6（9） | 5（8） | 5（9） |
| Buffy | [MEASURED.md](https://github.com/xjli360/awesome-design-md-ecommerce/blob/e4dc419594fae8b1f5f678e0dc5e335e71b8e3bb/design-md/buffy/MEASURED.md) | 5（9） | 5（8） | 4（8） |
| Caraway | [MEASURED.md](https://github.com/xjli360/awesome-design-md-ecommerce/blob/e4dc419594fae8b1f5f678e0dc5e335e71b8e3bb/design-md/caraway/MEASURED.md) | 8（9） | 8（9） | 8（9） |
| Casper | [MEASURED.md](https://github.com/xjli360/awesome-design-md-ecommerce/blob/e4dc419594fae8b1f5f678e0dc5e335e71b8e3bb/design-md/casper/MEASURED.md) | 8（9） | 7（8） | 4（8） |
| Coyuchi | [MEASURED.md](https://github.com/xjli360/awesome-design-md-ecommerce/blob/e4dc419594fae8b1f5f678e0dc5e335e71b8e3bb/design-md/coyuchi/MEASURED.md) | 5（8） | 4（7） | 4（8） |
| Cozy Earth | [MEASURED.md](https://github.com/xjli360/awesome-design-md-ecommerce/blob/e4dc419594fae8b1f5f678e0dc5e335e71b8e3bb/design-md/cozy-earth/MEASURED.md) | 6（10） | 7（10） | 7（10） |
| Drunk Elephant | [MEASURED.md](https://github.com/xjli360/awesome-design-md-ecommerce/blob/e4dc419594fae8b1f5f678e0dc5e335e71b8e3bb/design-md/drunk-elephant/MEASURED.md) | 3（10） | 3（10） | 1（9） |
| Eufy | [MEASURED.md](https://github.com/xjli360/awesome-design-md-ecommerce/blob/e4dc419594fae8b1f5f678e0dc5e335e71b8e3bb/design-md/eufy/MEASURED.md) | 6（9） | 4（8） | 5（8） |
| Fenty Beauty | [MEASURED.md](https://github.com/xjli360/awesome-design-md-ecommerce/blob/e4dc419594fae8b1f5f678e0dc5e335e71b8e3bb/design-md/fenty-beauty/MEASURED.md) | 6（8） | 8（9） | 6（9） |
| Glossier | [MEASURED.md](https://github.com/xjli360/awesome-design-md-ecommerce/blob/e4dc419594fae8b1f5f678e0dc5e335e71b8e3bb/design-md/glossier/MEASURED.md) | 3（9） | 3（9） | 3（9） |
| Great Jones | [MEASURED.md](https://github.com/xjli360/awesome-design-md-ecommerce/blob/e4dc419594fae8b1f5f678e0dc5e335e71b8e3bb/design-md/great-jones/MEASURED.md) | 2（7） | 2（6） | 1（6） |
| Hexclad | [MEASURED.md](https://github.com/xjli360/awesome-design-md-ecommerce/blob/e4dc419594fae8b1f5f678e0dc5e335e71b8e3bb/design-md/hexclad/MEASURED.md) | 6（9） | 7（9） | 6（9） |
| Ilia Beauty | [MEASURED.md](https://github.com/xjli360/awesome-design-md-ecommerce/blob/e4dc419594fae8b1f5f678e0dc5e335e71b8e3bb/design-md/ilia-beauty/MEASURED.md) | 6（9） | 5（9） | 7（9） |
| Jones Road | [MEASURED.md](https://github.com/xjli360/awesome-design-md-ecommerce/blob/e4dc419594fae8b1f5f678e0dc5e335e71b8e3bb/design-md/jones-road/MEASURED.md) | 8（10） | 6（10） | 7（10） |
| Kosas | [MEASURED.md](https://github.com/xjli360/awesome-design-md-ecommerce/blob/e4dc419594fae8b1f5f678e0dc5e335e71b8e3bb/design-md/kosas/MEASURED.md) | 6（9） | 5（9） | 3（9） |
| Made In | [MEASURED.md](https://github.com/xjli360/awesome-design-md-ecommerce/blob/e4dc419594fae8b1f5f678e0dc5e335e71b8e3bb/design-md/made-in/MEASURED.md) | 4（8） | 2（7） | 3（7） |
| Material Kitchen | [MEASURED.md](https://github.com/xjli360/awesome-design-md-ecommerce/blob/e4dc419594fae8b1f5f678e0dc5e335e71b8e3bb/design-md/material-kitchen/MEASURED.md) | 1（10） | 5（9） | 5（9） |
| Merit | [MEASURED.md](https://github.com/xjli360/awesome-design-md-ecommerce/blob/e4dc419594fae8b1f5f678e0dc5e335e71b8e3bb/design-md/merit/MEASURED.md) | 6（9） | 5（8） | 3（8） |
| Muuto | [MEASURED.md](https://github.com/xjli360/awesome-design-md-ecommerce/blob/e4dc419594fae8b1f5f678e0dc5e335e71b8e3bb/design-md/muuto/MEASURED.md) | 5（7） | 3（6） | 2（6） |
| The Ordinary | [MEASURED.md](https://github.com/xjli360/awesome-design-md-ecommerce/blob/e4dc419594fae8b1f5f678e0dc5e335e71b8e3bb/design-md/ordinary/MEASURED.md) | 3（5） | 1（5） | 1（5） |
| Our Place | [MEASURED.md](https://github.com/xjli360/awesome-design-md-ecommerce/blob/e4dc419594fae8b1f5f678e0dc5e335e71b8e3bb/design-md/our-place/MEASURED.md) | 7（8） | 7（8） | 7（8） |
| Parachute | [MEASURED.md](https://github.com/xjli360/awesome-design-md-ecommerce/blob/e4dc419594fae8b1f5f678e0dc5e335e71b8e3bb/design-md/parachute/MEASURED.md) | 6（10） | 6（10） | 6（10） |
| Peloton | [MEASURED.md](https://github.com/xjli360/awesome-design-md-ecommerce/blob/e4dc419594fae8b1f5f678e0dc5e335e71b8e3bb/design-md/peloton/MEASURED.md) | 2（6） | 2（6） | 2（6） |
| Quince | [MEASURED.md](https://github.com/xjli360/awesome-design-md-ecommerce/blob/e4dc419594fae8b1f5f678e0dc5e335e71b8e3bb/design-md/quince/MEASURED.md) | 3（9） | 2（8） | 5（8） |
| Rare Beauty | [MEASURED.md](https://github.com/xjli360/awesome-design-md-ecommerce/blob/e4dc419594fae8b1f5f678e0dc5e335e71b8e3bb/design-md/rare-beauty/MEASURED.md) | 7（10） | 6（9） | 5（9） |
| Ritual | [MEASURED.md](https://github.com/xjli360/awesome-design-md-ecommerce/blob/e4dc419594fae8b1f5f678e0dc5e335e71b8e3bb/design-md/ritual/MEASURED.md) | 7（9） | 7（9） | 7（9） |
| Roborock | [MEASURED.md](https://github.com/xjli360/awesome-design-md-ecommerce/blob/e4dc419594fae8b1f5f678e0dc5e335e71b8e3bb/design-md/roborock/MEASURED.md) | 4（7） | 4（7） | 4（7） |
| Saatva | [MEASURED.md](https://github.com/xjli360/awesome-design-md-ecommerce/blob/e4dc419594fae8b1f5f678e0dc5e335e71b8e3bb/design-md/saatva/MEASURED.md) | 7（9） | 7（9） | 7（9） |
| Saie | [MEASURED.md](https://github.com/xjli360/awesome-design-md-ecommerce/blob/e4dc419594fae8b1f5f678e0dc5e335e71b8e3bb/design-md/saie/MEASURED.md) | 5（8） | 3（8） | 2（8） |
| Smithey | [MEASURED.md](https://github.com/xjli360/awesome-design-md-ecommerce/blob/e4dc419594fae8b1f5f678e0dc5e335e71b8e3bb/design-md/smithey/MEASURED.md) | 4（8） | 5（8） | 4（8） |
| Starface | [MEASURED.md](https://github.com/xjli360/awesome-design-md-ecommerce/blob/e4dc419594fae8b1f5f678e0dc5e335e71b8e3bb/design-md/starface/MEASURED.md) | 4（8） | 3（8） | 4（8） |
| Summer Fridays | [MEASURED.md](https://github.com/xjli360/awesome-design-md-ecommerce/blob/e4dc419594fae8b1f5f678e0dc5e335e71b8e3bb/design-md/summer-fridays/MEASURED.md) | 6（10） | 5（9） | 5（9） |
| Topicals | [MEASURED.md](https://github.com/xjli360/awesome-design-md-ecommerce/blob/e4dc419594fae8b1f5f678e0dc5e335e71b8e3bb/design-md/topicals/MEASURED.md) | 4（9） | 4（9） | 4（9） |
| Tower 28 | [MEASURED.md](https://github.com/xjli360/awesome-design-md-ecommerce/blob/e4dc419594fae8b1f5f678e0dc5e335e71b8e3bb/design-md/tower-28/MEASURED.md) | 5（10） | 4（9） | 7（9） |
