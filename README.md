# DAYFORM Commerce

## 电商订单与售后 Agent（功能分支）

`feature/order-aftercare-agent` 在本地商品内容试点 `58d8987` 上增加三个独立 PraisonAI Agent 的订单/包裹查询、政策检索、人工确认退货、持久恢复和只读 MCP。使用现有 Oscar 订单与退货服务；真实模型与 pgvector 联调仍需外部配置，不把模拟协议测试当成真实模型评测。

Windows 隔离安装：`./aftercare.ps1 -Action Setup`，Web：`./aftercare.ps1 -Action Web`，worker：`./aftercare.ps1 -Action Worker`。端口 8006。说明与实际证据：[使用及演示](outputs/local-oscar-shop/AFTERCARE_GUIDE.md)、[多 Agent 契约](outputs/local-oscar-shop/AFTERCARE_MULTIAGENT.md)、[ask-matt 设计比较](outputs/local-oscar-shop/AFTERCARE_DESIGN.md)、[验收边界](outputs/local-oscar-shop/AFTERCARE_ACCEPTANCE.md)。本分支包含商品内容试点及订单售后功能源码；下方原 Windows 交付说明仍保留，D 盘旧交付 ZIP 未更新。

基于 Django / django-oscar 的本地网页商城，Windows 完整源码与演示交付版（2026-11-26）。

## 快速开始

1. 下载仓库 ZIP 并完整解压到短路径，例如 `C:/DAYFORM`；不要只复制商城子文件夹。
2. 安装 Python 3.11 x64。
3. 双击 `01-setup.cmd`，安装包内离线依赖并初始化示例商品。
4. 双击 `02-start.cmd`，再打开 http://127.0.0.1:8001/ 。
5. 后台：http://127.0.0.1:8001/dashboard/ 。管理员用户名 `localadmin`，密码在安装后生成的 `outputs/local-oscar-shop/data/local-admin.json`。
6. 停止：双击 `03-stop.cmd`。

完整安装说明：[00-READ-FIRST.md](00-READ-FIRST.md)。使用手册位于 `outputs/local-oscar-shop/docs/`。

## 源码与功能

应用源码：`outputs/local-oscar-shop/`。包含商品、规格和库存、购物车、测试结算、订单、履约和售后、邮件，以及支付和部署相关源码。

默认演示使用真实本地 SQLite 数据库，不收取真实款项。仓库不含原开发机的账户、订单、密钥或运行数据库；安装时生成独立本机数据。生产支付、邮件、物流和公网部署仍需配置和验收。

`feature/praisonai-product-pilot` 分支加入可选的商品内容三 Agent 试点，安装及验收边界见 [AGENT_PILOT.md](outputs/local-oscar-shop/AGENT_PILOT.md)。真实 New API 账户联调尚待本机配置；默认安装不会调用模型。

为保持现有安装及校验脚本可用，本仓库保留 Windows 离线依赖与 Mailpit 工具。此分支的 `SHA256SUMS.txt` 覆盖当前源码和交付文件；可选 Agent 依赖需要额外联网安装。

第三方许可与复用说明：`outputs/local-oscar-shop/licenses/`、`THIRD_PARTY_NOTICES.md` 及各阶段 REUSE 文档。本说明不变更第三方许可证。
