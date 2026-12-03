# 颜色规格、独立 SKU 与库存：交付验收

日期：2026-11-23。新增一组多规格示例，原商品及历史订单保持原记录；没有接入真实支付或发货。

## 入口与当前数据

- 商品集合：<http://127.0.0.1:8001/catalogue/everyday-ceramic-mug_5/>
- Forest：<http://127.0.0.1:8001/catalogue/everyday-ceramic-mug-forest_6/>
- Cream：<http://127.0.0.1:8001/catalogue/everyday-ceramic-mug-cream_7/>
- Terracotta：<http://127.0.0.1:8001/catalogue/everyday-ceramic-mug-terracotta_8/>
- 管理集合与子商品：<http://127.0.0.1:8001/dashboard/catalogue/products/5/>
- 本轮测试订单：<http://127.0.0.1:8001/dashboard/orders/100004/>

| 颜色 | 实际 SKU | 单价 | 库存数量 | 已分配 | 可售 |
|---|---|---:|---:|---:|---:|
| Forest | DEMO-MUG-FOREST | CNY 59 | 8 | 1 | 7 |
| Cream | DEMO-MUG-CREAM | CNY 69 | 3 | 2 | 1 |
| Terracotta | DEMO-MUG-TERRACOTTA | CNY 79 | 0 | 0 | 0 |

这是测试订单 100004 创建后的数据。已分配库存由 Oscar 的下单流程产生；当前没有执行真实发货扣减。

旧的 Ceramic Coffee Mug（`DEMO-MUG`，商品 2）仍是原来的单 SKU 商品，保留用于之前验收和历史订单。新的商品集合被放到首页精选区，目录中展示集合，子规格从集合页面选择，不把每个颜色重复列成独立集合。

## 界面与业务实现

- 参考固定版本 `awesome-design-md-ecommerce@e4dc419594fae8b1f5f678e0dc5e335e71b8e3bb` 中 Bellroy 的 color-swatch、选中边框和颜色溢出描述，以及 Our Place 的颜色选择思路。这些历史资料用作设计灵感，不声称完整复刻或实测确认其整站交互。
- 自己的实现采用有文字标签的色块选项：颜色、价格、选中标记和不可用状态同时展示，不靠颜色本身区分。
- 集合是 Oscar parent 商品，3 个颜色分别为 child 商品；每个 child 都有独立 StockRecord。没有把颜色仅作为前端文案或同一 SKU 的备注。
- 未选规格时集合显示 From 起价，不能直接加购；同币种起价取实际可购规格中的最低价格。没有可购规格时可展示已定价规格的最低价及不可购买状态。不同货币不做隐式换算。
- 点击颜色进入该子商品的稳定地址，图片、价格、SKU、库存、属性和当前选项由服务器一起渲染，刷新或复制地址仍保留选择。没有依赖浏览器缓存中的报价。
- 购买表单通过集合的 Oscar 端点提交 `child_id`，由原生表单验证子商品归属、选择有效性、真实价格和累计库存。客户端提供的价格与货币不能覆盖服务器计算。
- 未发布商品的直接加购请求也会被拒绝；原购物车路由及 POST/CSRF 行为保持不变。当前路由数量仍为 173。
- 售罄颜色可以查看图片和参数，购买按钮禁用；这是查看状态，不表示该颜色可以下单。
- 子商品继承集合的公共属性、描述和无自有图片时的图库；颜色等子级属性覆盖同代码的父级属性。颜色图片分别上传后按所选规格显示。

## 已完成的实际验证

1. 浏览器切换三个颜色，核对对应图片、价格、SKU、选中状态和售罄按钮；键盘 Enter 也能选择规格。
2. 初始空购物车中加入 Forest 1 件、Cream 2 件，分别形成两行，合计 CNY 197；重复加 2 件 Cream 时，后端按累计 4 件超过库存 3 件拒绝，购物车仍为原来的两行和数量。
3. 使用本地管理员和之前保存的虚构 Demo Buyer 地址，通过手机结账完成订单 **100004**。订单包含 Forest × 1（CNY 59）与 Cream × 2（CNY 138），合计 CNY 197；无真实支付来源、付款事件或发货，确认邮件仅本地保存。
4. 后台订单页面及 SQLite 中，两个订单行的商品 ID、SKU、StockRecord、数量和下单金额一致。Cream 分配 2 件、Forest 分配 1 件，库存互不串用。
5. 实际通过后台把 Cream 价格临时改成 CNY 70、库存数量改成 4，前台显示 CNY 70、可售 2；再恢复 CNY 69、库存 3，前台可售 1。历史订单依旧保留下单时的 CNY 69 单价与 CNY 138 行金额。
6. 1440、768、390、320px 下无横向溢出，规格目标实测高度至少 92px；商品图加载成功，有两个规格的手机购物车也无横向溢出。
7. **17 项自动化测试通过**，覆盖之前回归、父商品必选/最低价、选中 SKU/表单、父级描述继承、不同 SKU 的真实购物车与订单、独立库存分配、无效/非公开选择、售罄及累计超库存拒绝。测试使用独立数据库、搜索索引和媒体目录。
8. **实际停止并重启服务**后，通过 **150 项只读复核断言**；全部商品、规格关系、描述/属性、图片文件/说明/顺序、库存分配和订单与停机前快照一致。
9. 与改动前 SQLite 备份逐行比较，原有 4 个商品、4 条库存记录、3 个订单及其订单行、原有图片记录与属性值均完全一致。

最终浏览器检查发现 Oscar 4.2.1 的订单详情模板仍调用已不存在的 `orders.initTable()`。已在项目的同名覆盖模板中保留后台及页签初始化、移除过时调用，未修改第三方包。另以新浏览器标签页检查控制台和配送页签。

测试数和复核数包含页面/图片 HTTP 状态与多层数据比对，不代表新增了 167 个不同业务功能。

证据：`evidence/variants/` 中的测试日志、售罄截图、累计库存错误、双 SKU 购物车、手机订单确认、后台订单/库存、两种尺寸选中状态、响应式 JSON、原数据对比和重启前后快照。

## 后台如何维护

登录仍用 `localadmin`，密码在本机 `data/local-admin.json`。

- 编辑集合（商品 5）的「规格」页签查看并编辑子商品；公共说明、材料、尺寸可在集合的「属性」维护。
- 编辑某个子商品，在「属性」填写 `Colour` 和 `Colour swatch (#RRGGBB)`。颜色代码仅用于后台和色块绘制，不作为技术字段展示给顾客。
- 在该子商品「库存和定价」维护自己的 SKU、货币、价格和库存数量；已分配数量由订单流程维护，勿当作手工可售库存填写。
- 在子商品「图片」上传对应颜色的图片。
- 新增颜色通过集合的「规格」入口创建 child，再补齐属性和库存；不要给 parent 创建库存记录。
- 保存并刷新对应前台地址即可检查。前台以“库存数量减去已分配数量”判断当前可售数量。

复核命令（服务启动后，在工作目录运行）：

```powershell
& work/.venv/Scripts/python.exe outputs/local-oscar-shop/verify_variants.py --snapshot outputs/local-oscar-shop/evidence/variants/recheck.json
```

此脚本针对当前保留的演示数据和订单编写；主动修改数据后，应同步更新预期断言。

## 代码、备份与图片

新增/改动主要位于 `store/templatetags/store_product_tags.py`、`store/basket_config.py`、`store/basket_views.py`、`templates/store/partials/product_variants.html`、购买表单及商品详情 CSS。示例初始化命令为 `manage.py prepare_variant_demo`，不会重置已存在 SKU 的价格、库存、分配和订单。

本轮无数据库结构迁移，复用 Oscar 现有模型。数据库仍在 `data/db.sqlite3`，改动前备份为 `data/backups/before-variants.sqlite3`。启动和停止方法见 `README.md`。

图片使用内置 imagegen 编辑模式，以之前的 Forest 示例图为目标，分别改变釉色，原图保留不变。两张新增项目素材为：

- `static/store/images/ceramic-mug-cream.png`
- `static/store/images/ceramic-mug-terracotta.png`

图库副本保存在 `data/media/images/products/2026/11/variant-mug-cream.png` 和 `variant-mug-terracotta.png`；Forest 和集合图片也各有独立媒体文件，避免删除一个图库记录时影响其他商品。图片及参数均为明确披露的示例内容，不是实物认证。

Cream 最终提示词：

> Use case: precise-object-edit. Image 1 is the edit target: the existing illustrative DAYFORM ceramic mug product photo. Preserve the exact mug silhouette, handle geometry, camera angle, composition, resolution, background, lighting and soft shadow. Change only the ceramic glaze colour on the entire mug, including its handle, rim and inside surface, to a warm ivory cream (#e5d8be), with the same subtle speckling and satin ceramic finish. This is an illustrative demo colour variant. No text, no logo, no watermark, no extra objects, no collage. Do not change the background or mug shape.

Terracotta 最终提示词：

> Use case: precise-object-edit. Image 1 is the edit target: the existing illustrative DAYFORM ceramic mug product photo. Preserve the exact mug silhouette, handle geometry, camera angle, composition, resolution, background, lighting and soft shadow. Change only the ceramic glaze colour on the entire mug, including its handle, rim and inside surface, to a muted warm terracotta orange (#bd7153), with the same subtle speckling and satin ceramic finish. This is an illustrative demo colour variant. No text, no logo, no watermark, no extra objects, no collage. Do not change the background or mug shape.

## 范围与限制

本轮完成颜色这一维的规格示例，没有新增颜色×尺寸组合矩阵、批量 SKU 导入、分面筛选或推荐算法。现有原生页面导航会随规格切换重新加载，以保证选择、价格和图片来自同一服务器状态。大规模目录的查询性能、库存高并发争抢以及生产部署仍需后续专项验证；当前 SQLite 本地测试不能视为生产并发验收。

真实支付、国际税费、配送和正式营业条款仍未接入。库存/价格排序和筛选的统一查询方案属于下一阶段目录改进；本轮验证了实际规格价格、起价、交易金额和独立库存。
