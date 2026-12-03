# 商品详情页：交付与验收

日期：2026-11-23。本轮只完成商品详情页，沿用现有品牌和交易后端。

## 查看与操作

- 主要示例：<http://127.0.0.1:8001/catalogue/ceramic-coffee-mug_2/>
- 后台编辑：<http://127.0.0.1:8001/dashboard/catalogue/products/2/>
- 缺图示例：<http://127.0.0.1:8001/catalogue/acceptance-test-pen_4/>

后台仍用 `localadmin`，密码在本机 `data/local-admin.json`。服务继续运行在 127.0.0.1:8001；启动、停止和数据位置见 `README.md`。

## 本轮改动

- 桌面双栏布局：左侧大图与缩略图，右侧名称、真实价格、货币、库存、简述和购买区；手机改为单栏。
- 图库直接读取 Oscar ProductImage：点击缩略图切换；左右键切换缩略图；点击主图打开原生模态大图，关闭按钮或 Escape 关闭并还原焦点。没有 JavaScript 时缩略图仍是原图链接。
- 购买数量由可输入数字控件提交给 Oscar 的真实购物车表单，保留 CSRF 与后端价格/库存校验；失败时保留输入并显示原因。
- 材料、尺寸、使用说明采用原生 details/summary 折叠区；配送说明保持当前测试商城的真实状态。
- 商品描述和真实评价区域继续读取后台内容；面包屑 Home 指向真正的品牌首页。
- 缺图、售罄、无价格有明确后备状态。新布局适用于当前全部商品，Mug 提供完整示例内容。
- 不新增路由，当前仍为 173 条。

参考固定版本 `awesome-design-md-ecommerce@e4dc419594fae8b1f5f678e0dc5e335e71b8e3bb` 的 Our Place 商品信息层级和 Bellroy product-image-gallery、accordion-row 描述。这些是设计灵感，图库交互、布局和错误处理由本项目实现；相关历史文档不是完整网站的实测重建结果。没有使用参考品牌的商品照片、标识或字体。

## 后台如何维护

进入商品编辑页：

1. 「商品详情」修改标题与正文说明。
2. 「属性」修改 Short description、Materials、Dimensions & capacity、Care & use、Image disclosure。
3. 「图片」上传图片、修改说明和排序，首图用作主图。图库支持任意已有图片数量；没有图片时显示占位。
4. 「库存和定价」仍维护真实货币、价格与库存。
5. 保存后刷新前台，内容直接从数据库读取。

本轮利用 Oscar 原有商品属性模型增加了 5 个可选属性，没有另建商品表或做数据库结构迁移。属性代码分别为 `product_summary`、`materials`、`dimensions`、`care_instructions`、`image_note`，属于现有 Standard product 类型。其他商品类型如需同样的内容，可在其商品类型中添加这些属性代码。

Mug 的图片、尺寸和材料均为明确标注的演示内容，不能当作真实商品承诺。真实商品上架时必须换成自己的实物照片和经核实的参数。

## 实际验收

| 内容 | 结果 |
|---|---|
| 图库 | 两张数据库图片可切换，说明、选中状态与图片计数同步；桌面和手机放大可用。 |
| 键盘 | 缩略图左右键生效；Escape 关闭大图并返回主图链接；Care & use 通过 Enter 展开。 |
| 后台联动 | 实际在后台把 Materials 改为 `Glazed ceramic with a satin finish. Illustrative demo specification.`，保存后前台同步显示。 |
| 价格与库存 | 原价仍为 CNY 59；已分配 2、可售 98 的库存与之前订单一致。 |
| 超库存输入 | 浏览器输入 99 件时，后端提示 `a maximum of 98 can be bought`，商品没有加入购物车。 |
| 正常购买 | 浏览器输入 2 件，购物车确实显示数量 2、单价 CNY 59、合计 CNY 118。验收前购物车为空，验证后已移除本轮测试商品。 |
| 响应式 | 1440、768、390、320px 下没有横向溢出，购买按钮实测高度 52px，已有图库图片均加载成功；有商品的手机购物车也无横向溢出。 |
| 自动化测试 | 11 项通过，包含原来的 6 项回归以及详情属性/价格更新、属性文本转义、图库及透明图缩略图、真实数量提交/超库存拒绝、售罄及缺图状态。Django system check 无问题。 |
| 缩略图修复 | 测试发现透明 PNG 在当前 Pillow 13/JPEG 缩略图路径发生 RGBA 编码错误；改用支持透明度的 WebP 缩略图后通过测试。原始图片保留不变。 |
| 重启 | 实际 stop/start 后完成 115 项只读复核断言；商品描述、属性、图片路径/顺序/说明/文件校验值、价格、库存、原有订单与重启前完全一致。浏览器再次确认材料说明和图库存在。 |

11 项测试与 115 项断言包含多项资源状态和数据比对，不表示新增了 126 个业务功能。本轮没有新增测试订单，测试下单已在上阶段完成；原订单 100003 等数据继续保留。本轮没有重新验收整个注册、支付或订单履约流程。

证据保存在 `evidence/product-detail/`：桌面/手机详情、放大图库、后台属性、超库存提示、真实购物车截图，以及响应式数据和重启前后 JSON 快照。

复核工具：

```powershell
& work/.venv/Scripts/python.exe outputs/local-oscar-shop/verify_product_detail.py --snapshot outputs/local-oscar-shop/evidence/product-detail/recheck.json
```

工具对当前保留的示例数据做断言；以后主动修改示例价格、库存或文字时，需要同步更新相应断言。

## 代码与数据

- 模板：`templates/oscar/catalogue/detail.html`、`templates/store/partials/product_gallery.html`、`product_purchase.html`。
- 样式和交互：`static/store/css/product-detail.css`、`static/store/js/product-detail.js`。
- 后台属性读取：`store/templatetags/store_product_tags.py`。
- 示例内容命令：`manage.py prepare_product_detail_demo`，只补缺失示例属性；不会重置价格、库存和订单。
- 数据仍为 `data/db.sqlite3`，上传的图库在 `data/media/`。
- 改动前数据库备份：`data/backups/before-product-detail.sqlite3`。旧的 Mug 示例插图文件仍保存在原媒体目录；本轮只更新了对应图片记录，没有删除旧文件。

## 图片生成记录

模式：内置 imagegen。最终项目素材：`static/store/images/ceramic-mug-studio.png`；图库数据库副本：`data/media/images/products/2026/11/dayform-mug-studio.png`。第二张场景图复用之前生成的 `static/store/images/everyday-still-life.png`，并以明确说明“道具不包含”的场景图加入图库。生成的原始文件保留于 Codex 生成目录。

最终提示词：

> Use case: product-mockup. Asset type: illustrative product-detail photograph for the existing DAYFORM local demo store. Create one photorealistic studio product photograph, square composition. Subject: a single deep forest-green ceramic coffee mug, gently rounded cylindrical body with a substantial curved handle pointing right, subtly speckled satin glaze, realistic handmade-looking ceramic texture, unbranded and empty. Place it on a warm off-white matte seamless surface with a softly lit off-white background. Front three-quarter camera angle slightly above the rim, whole mug clearly visible and centered, occupies approximately 65 percent of the frame, soft natural window light from upper left, subtle believable shadow, crisp product detail, restrained independent lifestyle store art direction. This is an illustrative sample product, not documentation of a real manufactured item. No props, no text, no letters, no logo, no watermark, no hands, no collage, no dimensions printed on the image.

## 边界与下一步

本轮没有已知阻塞问题。颜色/尺寸等多规格商品及各规格独立价格、库存属于下一步，本轮以单 SKU 商品验证详情页；保留已有父商品的真实子商品链接，但没有新增或验收变体示例。支付、配送、筛选和运营后台改造也没有在本轮扩展。大图支持放大展示，不包含像素级缩放、拖动或手势轮播。
