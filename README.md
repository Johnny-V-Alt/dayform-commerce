# DAYFORM · 电商订单与售后多 Agent

当前开发分支：`feature/order-aftercare-agent`。本轮改动、独立运行证据与仍存在的问题见 [12/08 优化验收](outputs/local-oscar-shop/AFTERCARE_OPTIMIZATION.md)；[架构、启动、简历及面试材料](outputs/local-oscar-shop/AFTERCARE_PORTFOLIO.md)。下面的 12/07 数字是历史基线，不是本轮新结果。

12/08 本轮：原30题 **29/30**、新增时序20题 **20/20** 通过业务状态检查；人工语义审阅 pending。`return-two`、`multiturn-en` 已生成预览；`ask-only` 的虚构流程被拦截，但仍未给出合格答复。249项回归中245通过、4项PG专用跳过，后者在实际PG另行4/4通过。模型调用、实际token、P50/P95及四策略检索对照均在本轮逐题报告中。

[本轮4分13秒演示](outputs/local-oscar-shop/eval/evidence/aftercare-optimization-demo.webm)：展示真实 Qwen 结果的隔离数据库副本、必要追问、Web进程重启恢复、确认与相同 POST 重放，并展示历史真实失败。录像期间复用已生成的真实任务，不伪装成重新调用模型；复制环境禁用了新模型请求。

基于 Django / django-oscar 的商城业务，集成 PraisonAI 订单查询、政策检索与售后协调三个 Agent，打通只读工具、人工确认退货、持久任务与幂等业务执行。

本分支包含订单与售后 Agent 和原商城源码；Agent 与原商城启动入口分开列出。

[当前 Agent 源码](https://github.com/Johnny-V-Alt/dayform-commerce/tree/feature/order-aftercare-agent) · [使用与演示](https://github.com/Johnny-V-Alt/dayform-commerce/blob/feature/order-aftercare-agent/outputs/local-oscar-shop/AFTERCARE_GUIDE.md) · [三 Agent 契约](https://github.com/Johnny-V-Alt/dayform-commerce/blob/feature/order-aftercare-agent/outputs/local-oscar-shop/AFTERCARE_MULTIAGENT.md) · [真实评测与架构](https://github.com/Johnny-V-Alt/dayform-commerce/blob/feature/order-aftercare-agent/outputs/local-oscar-shop/AFTERCARE_EVALUATION.md) · [3分29秒流程录像](https://github.com/Johnny-V-Alt/dayform-commerce/blob/feature/order-aftercare-agent/outputs/local-oscar-shop/eval/evidence/aftercare-live-demo.webm)

## 可以演示什么

- 查询授权订单与已保存的包裹状态，检索适用政策并展示来源。
- 三个独立 PraisonAI Agent 使用受校验的 JSON 决策，由 Django 编排与执行受限工具；未使用 SDK 原生 function-calling。
- 生成退货预览，等待页面明确确认，再复用原有事务、幂等键及通知服务；模型不能直接提交退货或退款。
- 保存角色交接和任务状态，处理重启、重试、过期 worker、政策变化与重复确认。
- 比较关键词、pgvector、RRF 混合与 CrossEncoder 重排，记录逐题结果、token、调用量与耗时。

## 历史实测证据（12/07基线；本轮结果见上方）

| 范围 | 结果与口径 |
| --- | --- |
| 本地 Qwen2.5:7B | 固定30任务中28项业务状态检查通过；不是回答准确率 |
| 真实检索对照 | 24题，关键词 Recall@3 62.50%，混合＋重排97.92%；查询P95约15.5ms与732.8ms |
| 检索模型 | pgvector、384维 multilingual-e5-small、多语言 CrossEncoder；同一自建开发集 |
| 发布回归 | 241通过、4项PG专用检查跳过；这4项另在真实PostgreSQL通过 |
| 业务录像 | 真实模型生成预览、刷新保留状态、人工确认；使用隔离虚构订单 |

以上为已提交版本的运行记录，不是本文档更新重新产生的成绩。开发集参与了调试；独立人工语义审核、未见任务验证和生产部署尚未完成。`return-two`、`multiturn-en` 的预览失败，以及回答中未获支持的流程描述均保留在报告中。公开代码未包含本机尚未提交的后续优化。

## 运行当前 Agent

Windows、Python 3.11；在独立目录取得功能分支：

```powershell
git clone --branch feature/order-aftercare-agent https://github.com/Johnny-V-Alt/dayform-commerce.git dayform-agent
cd dayform-agent
.\aftercare.ps1 -Action Setup
.\aftercare.ps1 -Action Web
```

另开终端，在同一目录运行 `.\aftercare.ps1 -Action Worker`。Agent 页面使用端口8006；模型与检索服务配置见[评测指南](https://github.com/Johnny-V-Alt/dayform-commerce/blob/feature/order-aftercare-agent/outputs/local-oscar-shop/AFTERCARE_EVALUATION.md)。安装与启动不等于已经配置真实模型，离线依赖包也不包含全部可选 Agent 依赖。

## 业务与复用范围

Oscar 提供商城基础；本项目新增售后 Agent、工具适配、审批与恢复、检索和评测。国际支付、真实承运商调用、生产邮件与公网部署需另行配置和验收。包裹工具读取已保存状态，不能表述为实时承运商查询。

---

## 原商城交付版：安装与使用

以下步骤运行原商城，端口8001；展示 Agent 请使用上方功能分支入口。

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


为保持现有安装及校验脚本可用，本仓库保留 Windows 离线依赖与 Mailpit 工具。此分支的 `SHA256SUMS.txt` 覆盖当前源码和交付文件；可选 Agent 依赖需要额外联网安装。

第三方许可与复用说明：`outputs/local-oscar-shop/licenses/`、[THIRD_PARTY_NOTICES.md](outputs/local-oscar-shop/THIRD_PARTY_NOTICES.md) 及各阶段 REUSE 文档。本说明不变更第三方许可证。
