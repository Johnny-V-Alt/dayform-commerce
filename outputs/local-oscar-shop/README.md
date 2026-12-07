# 本地 Oscar 商城使用说明

**交给甲方体验与验收请使用 [图文操作指南](docs/DAYFORM商城使用与验收指南.html) 或 [PDF 版](docs/DAYFORM商城使用与验收指南.pdf)**，两份都已内嵌图片，可单独发送。按页面说明点击入口、展示内容、操作步骤和通过标准，并附验收记录表；可维护文字版见 [CLIENT_GUIDE.md](CLIENT_GUIDE.md)。

**第一次使用请先读 [商城总使用说明](USER_GUIDE.md)。** 它集中说明各环境区别、账号与启动、商品/订单/发货/退货操作、通知、备份、验收和故障排查；下方内容保留各阶段的实现记录。

**2026-11-25：Linux 容器验收准备。** WSL 3.0.5 已用微软签名 MSI 安装，VirtualMachinePlatform 已启用但系统要求手动重启；未自动重启。Ubuntu 官方镜像已下载校验，独立 Compose 覆盖和继续脚本已准备、静态校验通过，容器尚未构建/启动。重启后继续方法及真实验证边界见 [LINUX_SETUP.md](LINUX_SETUP.md)。

**2026-11-25：新增独立 PayPal 联调与只读 QA。** 联调商城为 <http://127.0.0.1:8003/catalogue/>，独立 PostgreSQL 与 USD 示例商品；只读离线验收后台为 <http://127.0.0.1:8004/dashboard/>，展示模拟支付、分包发货、退货、退款和 9 封本机通知。按本轮要求暂不配置凭据、不启动公网隧道，远端 PayPal 交易未验收。SQLite/PostgreSQL 各 150 项自动测试通过。操作见 [STAGING_SETUP.md](STAGING_SETUP.md)，验证见 [STAGING_ACCEPTANCE.md](STAGING_ACCEPTANCE.md)，7 个已有主要组件加 1 个新增工具的复用见 [STAGING_REUSE.md](STAGING_REUSE.md)。

**2026-11-25：新增生产部署基础与本机恢复演练。** 独立 PostgreSQL、Waitress、Traefik HTTPS、NGINX 图片服务、任务守护及每日 restic 加密备份已在本机运行；完整停机重启与恢复后下单已验证。原 `8001` / SQLite 商城保留。使用方法见 [PRODUCTION_SETUP.md](PRODUCTION_SETUP.md)，验证边界见 [PRODUCTION_ACCEPTANCE.md](PRODUCTION_ACCEPTANCE.md)，原样复制及适配数量见 [PRODUCTION_REUSE.md](PRODUCTION_REUSE.md)。Linux Compose 配置已校验，容器构建、真实域名和公网部署尚未验收。

**2026-11-25：新增交易邮件与通知。** 下单、确认付款、分包裹发货、退货申请/审批/验收及确认退款连接到实际数据库邮件队列。已接入 django-post_office 与 Mailpit，支持失败重试、后台日志和重启恢复。入口：[通知后台](http://127.0.0.1:8001/dashboard/notifications/)、[本机收件箱](http://127.0.0.1:8025/)。操作见 [EMAIL_SETUP.md](EMAIL_SETUP.md)，138 项测试及真实 SMTP 验收见 [EMAIL_ACCEPTANCE.md](EMAIL_ACCEPTANCE.md)，3 个项目与 5 个复制模板的复用明细见 [EMAIL_REUSE.md](EMAIL_REUSE.md)。当前仍为 local，不外发邮件。

**2026-11-25：新增订单履约与售后。** 支持分包裹发货、承运商和跟踪号、可打印装箱单、签收/异常记录、顾客退货申请、审批、分批验收、可售库存回补，以及关联 PayPal 的退货退款。入口：[Fulfilment & returns](http://127.0.0.1:8001/dashboard/fulfilment/)，完整演示订单为 **100009**。直接复用 3 个项目的代码，其中 Oscar 履约处理器 10 个原生方法；详细操作见 [FULFILMENT_SETUP.md](FULFILMENT_SETUP.md)，复用数量见 [FULFILMENT_REUSE.md](FULFILMENT_REUSE.md)，验证结果及远端服务边界见 [FULFILMENT_ACCEPTANCE.md](FULFILMENT_ACCEPTANCE.md)。

**2026-11-25：新增 PayPal 沙盒支付与订单联动。** 已接入官方 SDK，实现待支付订单、通知验签、主动对账、超时取消、库存释放、重复请求处理及后台部分/全额退款。当前未配置沙盒凭据，尚未完成 PayPal 远端交易；原无付款测试下单保留。配置与验证边界见 [PAYPAL_SETUP.md](PAYPAL_SETUP.md)，实际复用说明见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。入口：[PayPal payments](http://127.0.0.1:8001/dashboard/payments/paypal/)。

本地商城基础和第一轮品牌改造已完成：DAYFORM 英文品牌首页、统一前台样式、SQLite 数据库、示例商品、购物车、无真实付款的测试下单，以及商品和订单管理后台。DAYFORM 是暂定示例品牌，正式品牌和销售品类尚待确定。

品牌改造及重启验收见 [STOREFRONT_ACCEPTANCE.md](STOREFRONT_ACCEPTANCE.md)，设计规范、参考来源及图片生成提示词见 [DESIGN.md](DESIGN.md)。

商品详情页已继续完善：图库切换/放大、可输入购买数量、后台可编辑的材料/尺寸/使用说明，以及库存不足提示，见 [PRODUCT_DETAIL_ACCEPTANCE.md](PRODUCT_DETAIL_ACCEPTANCE.md)。主要示例为 Ceramic Coffee Mug，参数与图片明确标注为演示内容。

颜色规格及独立库存已接入，新增 [Everyday Ceramic Mug](http://127.0.0.1:8001/catalogue/everyday-ceramic-mug_5/) 集合：Forest、Cream、Terracotta 分别对应真实子商品、SKU、价格和库存。实际下单及后台维护方法见 [VARIANTS_ACCEPTANCE.md](VARIANTS_ACCEPTANCE.md)。原单 SKU 商品和历史订单保留不变。

分类与商品浏览已完成：真实子分类、CNY 价格排序、同 SKU 的颜色/价格/库存组合筛选、分页与无结果提示。浏览入口仍为 `/catalogue/`，搜索为 `/search/`，两者查询实时数据库。复用来源、详细验收和后台维护方式见 [CATALOGUE_ACCEPTANCE.md](CATALOGUE_ACCEPTANCE.md)。

购物车体验已完善：每行显示所选规格、SKU、单价、已保存数量及小计；支持数量增减/输入、移除、登录后的保存备用，以及库存不足和更新失败恢复。结算按钮会先保存待提交数量，金额由 Oscar 服务端计算。实测记录和复核方法见 [CART_ACCEPTANCE.md](CART_ACCEPTANCE.md)。

结算流程已扩展为国际地址 → 配送选择 → 最终金额确认：直接复用 Oscar 计费和订单模块，接入 `google-i18n-address`，支持后台维护目的地、配送费率和测试税率。实际测试订单为 **100006 / CNY 76.68**。验收和范围说明见 [CHECKOUT_ACCEPTANCE.md](CHECKOUT_ACCEPTANCE.md)，开源复用及授权见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。

2026-11-25 阶段登记的开发配置 196 条路由及逐条用途，见 [ROUTES.md](ROUTES.md)。该阶段生产配置为 195 条，媒体由 NGINX 提供；后续商品内容与订单售后 Agent 入口见 [AGENT_PILOT.md](AGENT_PILOT.md) 和 [AFTERCARE_GUIDE.md](AFTERCARE_GUIDE.md)。

## 打开商城

- 商城：<http://127.0.0.1:8001/>
- 全部商品：<http://127.0.0.1:8001/catalogue/>
- 购物车：<http://127.0.0.1:8001/basket/>
- 品牌介绍：<http://127.0.0.1:8001/about/>
- 常见问题：<http://127.0.0.1:8001/faq/>
- 商城说明：<http://127.0.0.1:8001/store-information/>
- 后台：<http://127.0.0.1:8001/dashboard/>
- 后台商品管理：<http://127.0.0.1:8001/dashboard/catalogue/>
- 后台订单管理：<http://127.0.0.1:8001/dashboard/orders/>
- 发货与退货管理：<http://127.0.0.1:8001/dashboard/fulfilment/>
- 邮件通知管理：<http://127.0.0.1:8001/dashboard/notifications/>
- 本地测试收件箱：<http://127.0.0.1:8025/>
- 配送与税费配置：<http://127.0.0.1:8001/dashboard/checkout/>
- 测试订单 100006：<http://127.0.0.1:8001/dashboard/orders/100006/>

用户名：`localadmin`。初始密码保存在本机 `data/local-admin.json`。该文件只供本地使用，已被 `.gitignore` 排除。

使用 8001 端口是因为电脑上的 8000 端口已有其他 Django 项目在运行。本项目只监听 `127.0.0.1`，启动和停止脚本不会停止那个项目。

## 启动和停止

可以直接双击项目中的 `start.cmd` 启动、`stop.cmd` 停止。启动后请保持服务器窗口打开；关闭启动窗口或按 `Ctrl+C` 会停止服务。停止窗口显示结果后可按任意键关闭。

在 Windows PowerShell 中运行下面的命令。`-ExecutionPolicy Bypass` 仅作用于这次脚本进程，不修改系统的长期执行策略。

启动：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "C:\Users\ASUS\Documents\Codex\2026-11-23\https-github-com-django-oscar-django\outputs\local-oscar-shop\start.ps1"
```

停止：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "C:\Users\ASUS\Documents\Codex\2026-11-23\https-github-com-django-oscar-django\outputs\local-oscar-shop\stop.ps1"
```

启动后请保持这个服务器终端窗口打开。重启电脑后，重新执行启动命令即可。正常启动不会重新生成数据库，也不会重置商品或订单。在 Codex 中启动时，服务器需要放在保留的运行会话中，不能依赖一次性命令派生的后台进程。

已经完成首次安装。只有 Python 环境被删除、或需要重建环境时，才运行：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "C:\Users\ASUS\Documents\Codex\2026-11-23\https-github-com-django-oscar-django\outputs\local-oscar-shop\setup.ps1"
```

此脚本需要网络来安装锁定版本的依赖，之后执行数据库迁移、补充缺失的示例商品、构建商品索引。它不会重置已经存在的商品、密码和订单。备份数据后再做未来的数据库结构升级。

## 自己验收一次

1. 打开商城，查看示例商品，点击详情，核对名称、图片和价格。
2. 加入购物车，核对规格和 SKU，修改数量并点击 `Update basket`，确认已保存数量、小计及总价正确。`Remove` 移除商品；超库存时根据提示改正后再次更新。`Continue to checkout` 会先保存当前填写的数量再进入结算。
3. 进入结算，使用 `your-test@example.test` 之类的虚构邮箱，选择游客结账。
4. 填写虚构收货信息。示例：名字 Demo，姓 Buyer，地址 `1 Demo Street`，城市 San Francisco，州 California，邮编 `94105`，国家 United States。国家切换会调整州/省和邮编规则，并保留草稿。
5. 选择配送方式，点击 `Continue to review`，核对商品、运费、测试税额和总价，再点击 `Place test order`。记下订单编号。若后台规则或商品金额在预览后改变，会要求重新确认。
6. 登录后台，打开订单管理，查找这个编号，核对商品、数量和金额。
7. 在后台创建商品：选择 `Standard product` → “新商品”；填写标题和唯一 UPC；“分类”选择 `Demo products`；“库存和定价”选择 `Local Demo Supplier`，填写唯一 SKU、库存、货币 CNY 和价格；保存。图片可在“图片”标签上传。
8. 回到前台，确认新商品可见。停止、再启动商城，确认商品和订单仍在。

下单只创建本地测试订单，没有真实扣款或发货。当前运费和税费来自后台的测试规则，不再默认免费和零税；未配置完整报价时不能下单。新邮件写入数据库队列并由本机 Mailpit 接收，不会发到互联网上；`data/emails/` 保留旧阶段的历史邮件文件。最初基础验收见 `ACCEPTANCE.md`，结算验收见 `CHECKOUT_ACCEPTANCE.md`，最新邮件验收见 `EMAIL_ACCEPTANCE.md`。

## 代码、数据库和图片在哪里

工作目录：

```text
C:\Users\ASUS\Documents\Codex\2026-11-23\https-github-com-django-oscar-django
```

该目录中的布局：

```text
outputs/local-oscar-shop/           你可以继续开发的商城项目
  manage.py                        Django 管理命令入口
  shop/settings.py                 数据库、语言、货币、订单流程等配置
  shop/urls.py                     网页路由
  store/                           自己的业务代码；首页、说明页面、语言处理、自动化测试和示例数据命令
  templates/                       自己的网页模板；可覆盖 Oscar 默认模板
  static/                          自己的 CSS、JavaScript 等文件
  data/db.sqlite3                  商品、用户、购物车、订单等真实数据库
  data/media/                      商品图片及缩略图
  data/search-index/               本地 Whoosh 商品搜索索引
  data/emails/                     旧阶段历史邮件文件
  data/mailpit.sqlite3             本地测试收件箱数据
  data/email.env                   邮件模式和可选正式 SMTP 配置
  data/local-admin.json            本地管理员初始登录信息
  data/secret-key.txt              本地 Django 密钥
  logs/server.err.log              旧后台启动方式的请求及错误日志
  logs/server.out.log              旧后台启动方式的标准输出
  evidence/                       浏览器截图、验收及重启前后数据快照
  verify_local.py                  针对已完成验收记录的只读复核工具
  requirements.txt                此次安装环境的完整版本锁定
work/.venv/                        当前工作目录专用 Python 虚拟环境
```

Oscar 作为官方 Python 包安装在 `work/.venv/Lib/site-packages/oscar/` 中，未修改它的源码。你的项目代码在 `outputs/local-oscar-shop/`。以后修改自己的项目；默认页面通过项目里的同名模板覆盖，不直接修改第三方包。

备份时先停止服务，再复制整个项目 `data` 目录。SQLite 文件保存业务数据，`data/media` 保存上传图片；两者都要保留。搜索索引可重建。不要把 `data` 和日志提交到 Git 或公开发布。

## 继续开发

当前实际环境：Python 3.11.9、Django 5.2.19、django-oscar 4.2.1、Whoosh 2.7.4。前台通过项目模板和 CSS 覆盖 Oscar 默认外观；后台保留 Oscar 默认管理界面。前后端连接同一个 SQLite 数据库。jQuery 等基础页面资源使用本机包内文件。

日常使用 `start.ps1`，请求与错误日志会显示在服务器窗口中。修改 Python 代码后，运行停止再启动命令即可生效。修改模板或 CSS 后刷新浏览器；CSS 被浏览器缓存时使用 Ctrl+F5。如果希望修改文件时自动重载，可以先停止现有服务，再在项目文件夹中运行开发服务：

```powershell
& "..\..\work\.venv\Scripts\python.exe" manage.py runserver 127.0.0.1:8001
```

按 `Ctrl+C` 停止服务。不要同时启动两个占用同一端口的服务。

本机启用 `DEBUG=True` 和 Django 开发服务器，适合当前本地开发阶段。真实支付、实际配送、正式邮件、生产部署和推荐算法不在第一阶段交付范围内。

官方参考：[建站说明](https://docs.oscarcommerce.com/en/latest/internals/getting_started.html)、[模板和业务定制](https://docs.oscarcommerce.com/en/latest/topics/customisation.html)、[项目源码](https://github.com/django-oscar/django-oscar)。官方 latest 文档可能与安装版本不同，具体行为以锁定版本和本项目验收结果为准。
