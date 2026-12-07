# DAYFORM Commerce

## 电商订单与售后 Agent

[真实模型与检索评测指南](outputs/local-oscar-shop/AFTERCARE_EVALUATION.md)：30个任务、24题四种检索策略对照、架构与3—5分钟演示。真实服务配置和运行状态以报告为准，不把协议fixture测试当作模型准确率。

`feature/order-aftercare-agent` 在本地商品内容试点 `58d8987` 上增加三个独立 PraisonAI Agent 的订单/包裹查询、政策检索、人工确认退货、持久恢复和只读 MCP。使用现有 Oscar 订单与退货服务。

2026-12-07 实测：本地 Qwen2.5:7B 在固定30题上通过 **28项业务状态检查**，这不是语义准确率；两例操作意图失败及回答问题均保留。真实 PostgreSQL/pgvector、E5-small、多语言 CrossEncoder 的24题检索对照，Recall@3 从关键词 **62.50%** 到混合＋重排 **97.92%**，P95从15.5ms增加到732.8ms。自建开发集参与了调试，不是独立盲测。12/08发布复测完整回归241通过、4项PG专用测试跳过，这4项在实际PG另行全部通过。逐题数据、失败基线及AI辅助复核见[评测指南](outputs/local-oscar-shop/AFTERCARE_EVALUATION.md)。云模型、生产数据和供应商账单未验证。

[观看3分29秒真实流程演示](outputs/local-oscar-shop/eval/evidence/aftercare-live-demo.webm)：真实Qwen生成预览、刷新保留状态、页面明确确认与检索对照。全部为隔离虚构订单，录像不含登录凭据。

Windows 隔离安装：`./aftercare.ps1 -Action Setup`，Web：`./aftercare.ps1 -Action Web`，worker：`./aftercare.ps1 -Action Worker`。端口 8006。说明与实际证据：[使用及演示](outputs/local-oscar-shop/AFTERCARE_GUIDE.md)、[多 Agent 契约](outputs/local-oscar-shop/AFTERCARE_MULTIAGENT.md)、[ask-matt 设计比较](outputs/local-oscar-shop/AFTERCARE_DESIGN.md)、[验收边界](outputs/local-oscar-shop/AFTERCARE_ACCEPTANCE.md)。本分支包含商品内容试点及订单售后功能源码；下方原 Windows 交付说明仍保留，D 盘旧交付 ZIP 未更新。

基于 Django / django-oscar 的本地网页商城，Windows 完整源码与演示交付版（2026-11-26）。

## 快速开始

1. 下载仓库 ZIP 并完整解压到短路径，例如 `C:/DAYFORM`；不要只复制商城子文件夹。
2. 安装 Python 3.11 x64。
3. 双击 `01-setup.cmd`，安装包内离线依赖并初始化示例商品。
4. 双击 `02-start.cmd`，再打开 http://127.0.0.1:8001/ 。
5. 后台：http://127.0.0.1:8001/dashboard/ 。管理员用户名 `localadmin`，密码在安装后生成的 `outputs/local-oscar-shop/data/local-admin.json`。
6. 停止：双击 `03-stop.cmd`。

完整安装说明：[00-READ-FIRST.md](00-READ-FIRST.md)；[原交付包历史验收](HANDOVER_VALIDATION.md)与[商城专题文档索引](outputs/local-oscar-shop/README.md)。使用手册位于 `outputs/local-oscar-shop/docs/`。

## 源码与功能

应用源码：`outputs/local-oscar-shop/`。包含商品、规格和库存、购物车、测试结算、订单、履约和售后、邮件，以及支付和部署相关源码。

默认演示使用真实本地 SQLite 数据库，不收取真实款项。仓库不含原开发机的账户、订单、密钥或运行数据库；安装时生成独立本机数据。生产支付、邮件、物流和公网部署仍需配置和验收。

`feature/praisonai-product-pilot` 分支加入可选的商品内容三 Agent 试点，安装及验收边界见 [AGENT_PILOT.md](outputs/local-oscar-shop/AGENT_PILOT.md)。真实 New API 账户联调尚待本机配置；默认安装不会调用模型。

为保持现有安装及校验脚本可用，本仓库保留 Windows 离线依赖与 Mailpit 工具。此分支的 `SHA256SUMS.txt` 覆盖当前源码和交付文件；可选 Agent 依赖需要额外联网安装。

第三方许可与复用说明：`outputs/local-oscar-shop/licenses/`、[THIRD_PARTY_NOTICES.md](outputs/local-oscar-shop/THIRD_PARTY_NOTICES.md) 及各阶段 REUSE 文档。本说明不变更第三方许可证。
